"""YouTube metadata: title/description/tags, translations and the upload guide.

``write_metadata`` writes ``metadata_<lang>.txt`` (by default only
``metadata_en.txt``) with TITLE, DESCRIPTION and TAGS sections;
``write_translations`` writes ``translations_<lang>.txt`` (TITLE and
DESCRIPTION only) for every language the episode has a translated title and
description for, to paste into YouTube Studio as translations. The description is the episode's own text plus, appended
automatically:

* chapter timestamps computed from the narration durations (YouTube rules:
  first chapter at 0:00, at least 3 chapters, each at least 10 seconds); the
  cold-open ``hook`` is merged into the first chapter ("0:00 Intro"),
* a numbered "Sources" list (skipped when every source URL is already in the
  episode description),
* an "Image credits" list (title, author, licence, URL) when ``credits`` are
  given (see ``assets.fetch_images``). If the description would exceed 5000
  characters the list is shortened step by step (author/licence/URL, same
  author+licence merged, public-domain links dropped, public-domain lines
  dropped, CC links dropped) - CC BY / CC BY-SA authors and licences are always
  kept. ``write_metadata`` also writes the complete list to
  ``credits_<lang>.txt`` (to paste as a pinned comment),
* hashtags (taken from the end of the episode description if present,
  otherwise generated from the tags) on the last line.

``write_upload_guide`` writes ``UPLOAD.md``, a Turkish step-by-step guide for
the manual upload in YouTube Studio: by default the English-only flow with
YouTube auto-dubbing, or the legacy flow with extra audio tracks when the
build produced more than one audio language.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from omnifacts.assets import ImageAsset
from omnifacts.episode import DESCRIPTION_MAX, LANGS, Episode, Localized

DEFAULT_LANGS: tuple[str, ...] = ("en",)
AUTO_DUB_LANGS: tuple[str, ...] = ("es", "pt")  # supported from English (Expressive Speech)

CHAPTER_MIN_SECONDS = 10
CHAPTER_MIN_COUNT = 3
HASHTAG_MAX = 15  # YouTube ignores all hashtags when there are more than 15
GENERATED_HASHTAGS = 3

LANG_NAMES: dict[str, str] = {
    "en": "English",
    "es": "Español",
    "pt": "Português",
    "tr": "Türkçe",
}
LANG_NAMES_TR: dict[str, str] = {
    "en": "İngilizce",
    "es": "İspanyolca",
    "pt": "Portekizce",
    "tr": "Türkçe",
}

_LABELS: dict[str, dict[str, str]] = {
    "en": {
        "intro": "Intro",
        "outro": "Outro",
        "chapters": "Chapters",
        "sources": "Sources",
        "credits": "Image credits",
        "public_domain": "Public domain",
        "credits_note": "Full image credits with links: see the pinned comment.",
    },
    "es": {
        "intro": "Introducción",
        "outro": "Cierre",
        "chapters": "Capítulos",
        "sources": "Fuentes",
        "credits": "Créditos de las imágenes",
        "public_domain": "Dominio público",
        "credits_note": "Créditos completos de las imágenes con enlaces: ver el comentario fijado.",
    },
    "pt": {
        "intro": "Introdução",
        "outro": "Encerramento",
        "chapters": "Capítulos",
        "sources": "Fontes",
        "credits": "Créditos das imagens",
        "public_domain": "Domínio público",
        "credits_note": "Créditos completos das imagens com links: veja o comentário fixado.",
    },
    "tr": {
        "intro": "Giriş",
        "outro": "Kapanış",
        "chapters": "Bölümler",
        "sources": "Kaynaklar",
        "credits": "Görsel kaynakları",
        "public_domain": "Kamu malı",
        "credits_note": "Bağlantılarıyla tüm görsel kaynakları: sabitlenmiş yoruma bakın.",
    },
}

_HASHTAG_LINE = re.compile(r"^\s*(#[^\s#]+\s*)+$")
_HASHTAG = re.compile(r"#[^\s#]+")


class MetadataError(ValueError):
    """Raised when YouTube metadata cannot be produced within YouTube's rules."""


@dataclass(frozen=True)
class Chapter:
    start: int  # whole seconds from the start of the video
    label: str


# --- chapters --------------------------------------------------------------


def format_timestamp(seconds: int) -> str:
    """``75`` -> ``1:15``; ``3725`` -> ``1:02:05`` (YouTube chapter format)."""
    if seconds < 0:
        raise ValueError(f"negative timestamp: {seconds}")
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def compute_chapters(
    episode: Episode, durations: Mapping[str, float], lang: str = "en"
) -> list[Chapter]:
    """Chapters for the narration order, merged until they satisfy YouTube's rules.

    A chapter shorter than ``CHAPTER_MIN_SECONDS`` is merged into the next one
    (which then starts earlier); a too-short last chapter is merged into the
    previous one. Raises ``MetadataError`` if fewer than ``CHAPTER_MIN_COUNT``
    chapters remain or a segment duration is missing.
    """
    labels = _LABELS[lang]
    segments = episode.segments()
    missing = [s.key for s in segments if s.key not in durations]
    if missing:
        raise MetadataError(f"durations missing for segment(s): {', '.join(missing)}")

    # (start, label) with exact float starts; the end is the next start / total.
    raw: list[tuple[float, str]] = []
    t = 0.0
    for i, seg in enumerate(segments):
        if seg.kind == "item":
            assert seg.headline is not None and seg.rank is not None
            label = f"#{seg.rank} {_pick(seg.headline, lang)}"
        elif seg.kind == "hook":
            label = labels["intro"]  # the cold open starts the "Intro" chapter
        else:
            label = labels[seg.kind]
        if not (seg.kind == "intro" and i > 0 and segments[i - 1].kind == "hook"):
            raw.append((t, label))
        dur = float(durations[seg.key])
        if dur < 0:
            raise MetadataError(f"negative duration for segment {seg.key}: {dur}")
        t += dur
    total = t

    # Work on whole seconds, as they will appear in the description.
    starts = [int(start) for start, _ in raw]
    names = [label for _, label in raw]
    end = int(total)

    def length(i: int) -> int:
        return (starts[i + 1] if i + 1 < len(starts) else end) - starts[i]

    i = 0
    while i < len(starts) - 1:
        if length(i) < CHAPTER_MIN_SECONDS:
            starts[i + 1] = starts[i]  # next chapter absorbs this one
            del starts[i], names[i]
        else:
            i += 1
    if len(starts) > 1 and length(len(starts) - 1) < CHAPTER_MIN_SECONDS:
        del starts[-1], names[-1]  # previous chapter absorbs the last one

    if len(starts) < CHAPTER_MIN_COUNT or length(len(starts) - 1) < CHAPTER_MIN_SECONDS:
        raise MetadataError(
            f"video too short for YouTube chapters ({total:.1f} s): need at least "
            f"{CHAPTER_MIN_COUNT} chapters of {CHAPTER_MIN_SECONDS} s or more"
        )
    starts[0] = 0
    return [Chapter(s, n) for s, n in zip(starts, names, strict=True)]


def _pick(loc: Localized, lang: str) -> str:
    """``loc[lang]``, falling back to English for optional translations."""
    return loc.get(lang, loc["en"])


# --- description -----------------------------------------------------------


def _split_trailing_hashtags(text: str) -> tuple[str, list[str]]:
    lines = text.rstrip().splitlines()
    tags: list[str] = []
    while lines and (not lines[-1].strip() or _HASHTAG_LINE.match(lines[-1])):
        tags = _HASHTAG.findall(lines.pop()) + tags
    return "\n".join(lines).rstrip(), tags


def _hashtag(tag: str) -> str:
    words = re.findall(r"\w+", tag)
    return "#" + "".join(w[:1].upper() + w[1:] for w in words) if words else ""


def make_hashtags(episode: Episode, lang: str) -> list[str]:
    """Hashtags from the end of the description, else generated from the tags."""
    _, existing = _split_trailing_hashtags(episode.description[lang])
    if existing:
        return existing[:HASHTAG_MAX]
    result: list[str] = []
    for tag in episode.tags.get(lang, episode.tags["en"]):
        h = _hashtag(tag)
        if h and h.lower() not in {x.lower() for x in result}:
            result.append(h)
        if len(result) == GENERATED_HASHTAGS:
            break
    if "#omnifacts" not in {x.lower() for x in result}:
        result.append("#OmniFacts")
    return result


def _yt_safe(text: str) -> str:
    """YouTube rejects '<' and '>' in descriptions."""
    return text.replace("<", "(").replace(">", ")").strip()


def _unique_credits(credits: Sequence[ImageAsset]) -> list[ImageAsset]:
    seen: set[str] = set()
    out: list[ImageAsset] = []
    for c in credits:
        if c.source_url not in seen:
            seen.add(c.source_url)
            out.append(c)
    return out


def _is_public_domain(lic: str) -> bool:
    return lic.strip().lower() in {"public domain", "cc0", "cc0 1.0", "pd"}


# Shortening levels of the credits block, tried in order until the description fits.
CREDIT_LEVELS: tuple[str, ...] = ("full", "compact", "grouped", "pd-authors", "attribution",
                                  "attribution-short")


def _grouped(credits: Sequence[ImageAsset]) -> list[tuple[str, str, list[str]]]:
    """(author, licence, [urls]) with lines of the same author and licence merged,
    in first-use order."""
    groups: dict[tuple[str, str], list[str]] = {}
    for c in credits:
        groups.setdefault((c.author.strip(), c.license.strip()), []).append(c.source_url)
    return [(a, lic, urls) for (a, lic), urls in groups.items()]


def credits_section(credits: Sequence[ImageAsset], lang: str = "en", *,
                    compact: bool = False, level: str | None = None) -> str:
    """``Image credits:`` block (duplicates removed), shortened by ``level``:

    * ``full`` - one line per image: title, author, licence, URL;
    * ``compact`` - one line per image: author (licence): URL;
    * ``grouped`` - same author + licence merged into one line with all URLs;
    * ``pd-authors`` - CC lines grouped with URLs, public-domain authors on one
      line without URLs;
    * ``attribution`` - only the CC BY / CC BY-SA lines (author, licence, URLs);
    * ``attribution-short`` - only CC author + licence, no URLs.

    From ``pd-authors`` on, a note points to the full list (``credits_<lang>.txt``,
    to paste as a pinned comment). CC authors and licences are kept at every level.
    """
    if level is None:
        level = "compact" if compact else "full"
    if level not in CREDIT_LEVELS:
        raise ValueError(f"unknown credits level: {level!r}")
    unique = _unique_credits(credits)
    labels = _LABELS[lang]
    lines: list[str] = []
    if level == "full":
        lines = [f"• {c.title} — {c.author} — {c.license} — {c.source_url}" for c in unique]
    elif level == "compact":
        lines = [f"• {c.author} ({c.license}): {c.source_url}" for c in unique]
    else:
        groups = _grouped(unique)
        cc = [g for g in groups if not _is_public_domain(g[1])]
        pd = [g for g in groups if _is_public_domain(g[1])]
        if level == "grouped":
            lines = [f"• {a} ({lic}): {', '.join(urls)}" for a, lic, urls in groups]
        elif level == "attribution-short":
            lines = [f"• {a} ({lic})" for a, lic, _ in cc]
        else:
            lines = [f"• {a} ({lic}): {', '.join(urls)}" for a, lic, urls in cc]
        if level == "pd-authors" and pd:
            names = ", ".join(dict.fromkeys(a for a, _, _ in pd))
            lines.append(f"• {labels['public_domain']}: {names}")
        if level != "grouped":  # something was left out
            lines.append(labels["credits_note"])
    return f"{labels['credits']}:\n" + "\n".join(_yt_safe(line) for line in lines)


def full_credits_text(credits: Sequence[ImageAsset], lang: str = "en") -> str:
    """The complete credits list (one line per image), for ``credits_<lang>.txt``."""
    return credits_section(credits, lang, level="full") + "\n"


def build_description(
    episode: Episode,
    lang: str,
    durations: Mapping[str, float] | None = None,
    credits: Sequence[ImageAsset] | None = None,
) -> str:
    """Full YouTube description for ``lang``.

    The image credits are shortened step by step (see ``credits_section``) until
    the description fits in 5000 characters and 5000 UTF-8 bytes; chapters, sources
    and hashtags are never shortened. Raises ``MetadataError`` if even the shortest form is too long.
    """
    if credits:
        text = ""
        for level in CREDIT_LEVELS:
            block = credits_section(credits, lang, level=level)
            text = _build_description(episode, lang, durations, block)
            if _size(text) <= DESCRIPTION_MAX:
                break
        return _check_description(text, lang)
    return _check_description(_build_description(episode, lang, durations, None), lang)


def _size(text: str) -> int:
    """UTF-8 bytes (never below the character count): upload.check_text limits both."""
    return len(text.encode("utf-8"))


def _check_description(text: str, lang: str) -> str:
    if "<" in text or ">" in text:
        raise MetadataError(f"description.{lang}: '<' and '>' are not allowed by YouTube")
    if _size(text) > DESCRIPTION_MAX:
        raise MetadataError(
            f"description.{lang}: too long after adding chapters/sources/credits/hashtags "
            f"({len(text)} characters / {_size(text)} bytes > {DESCRIPTION_MAX})"
        )
    return text


def _build_description(
    episode: Episode,
    lang: str,
    durations: Mapping[str, float] | None,
    credits_block: str | None,
) -> str:
    labels = _LABELS[lang]
    body, _ = _split_trailing_hashtags(episode.description[lang])
    parts = [body]

    if durations is not None:
        chapters = compute_chapters(episode, durations, lang)
        lines = [f"{format_timestamp(c.start)} {c.label}" for c in chapters]
        parts.append(f"⏱️ {labels['chapters']}:\n" + "\n".join(lines))

    if not all(item.source in body for item in episode.items):
        lines = [f"{item.rank}. {item.source}" for item in episode.items]
        parts.append(f"{labels['sources']}:\n" + "\n".join(lines))

    if credits_block:
        parts.append(credits_block)

    parts.append(" ".join(make_hashtags(episode, lang)))
    return "\n\n".join(parts)


def render_metadata(
    episode: Episode,
    lang: str,
    durations: Mapping[str, float] | None = None,
    credits: Sequence[ImageAsset] | None = None,
) -> str:
    description = build_description(episode, lang, durations, credits)
    tags = ", ".join(episode.tags.get(lang, episode.tags["en"]))
    return (
        f"=== TITLE ===\n{episode.title[lang]}\n\n"
        f"=== DESCRIPTION ===\n{description}\n\n"
        f"=== TAGS ===\n{tags}\n"
    )


def render_translation(
    episode: Episode,
    lang: str,
    durations: Mapping[str, float] | None = None,
    credits: Sequence[ImageAsset] | None = None,
) -> str:
    """TITLE + DESCRIPTION for a YouTube Studio translation (no tags: YouTube
    does not translate them)."""
    description = build_description(episode, lang, durations, credits)
    return (
        f"=== TITLE ===\n{episode.title[lang]}\n\n"
        f"=== DESCRIPTION ===\n{description}\n"
    )


def write_translations(
    episode: Episode,
    out_dir: Path,
    *,
    durations: Mapping[str, float] | None = None,
    credits: Sequence[ImageAsset] | None = None,
) -> dict[str, Path]:
    """Write ``translations_<lang>.txt`` for each of ``episode.translation_langs``.

    Chapter labels use the item headline in that language when present,
    otherwise the English one. Everything is validated before any file is written.
    """
    texts = {
        lang: render_translation(episode, lang, durations, credits)
        for lang in episode.translation_langs
    }
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    for lang, text in texts.items():
        path = out_dir / f"translations_{lang}.txt"
        path.write_text(text, encoding="utf-8")
        paths[lang] = path
    return paths


def write_metadata(
    episode: Episode,
    out_dir: Path,
    *,
    durations: Mapping[str, float] | None = None,
    langs: Sequence[str] = DEFAULT_LANGS,
    credits: Sequence[ImageAsset] | None = None,
) -> dict[str, Path]:
    """Write ``metadata_<lang>.txt`` per language (default: English only); chapters
    only when ``durations`` given, an image credits list only when ``credits`` given.
    Every language needs a title and description; tags fall back to English.

    Everything is validated before any file is written.
    """
    missing = [lang for lang in langs
               if lang not in episode.title or lang not in episode.description]
    if missing:
        raise MetadataError(f"no title/description for language(s): {', '.join(missing)}")
    texts = {lang: render_metadata(episode, lang, durations, credits) for lang in langs}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    for lang, text in texts.items():
        path = out_dir / f"metadata_{lang}.txt"
        path.write_text(text, encoding="utf-8")
        paths[lang] = path
        if credits:  # the complete list, for the pinned comment
            (out_dir / f"credits_{lang}.txt").write_text(
                full_credits_text(credits, lang), encoding="utf-8")
    return paths


# --- upload guide ----------------------------------------------------------


@dataclass(frozen=True)
class UploadFiles:
    """File names (relative to the output folder) referenced by ``UPLOAD.md``."""

    main_video: str
    thumbnail: str
    metadata: Mapping[str, str]  # lang -> metadata_<lang>.txt
    audio: Mapping[str, str]  # lang -> audio_<lang>.m4a
    srt: Mapping[str, str]  # lang -> subs_<lang>.srt
    per_lang_video: Mapping[str, str]  # lang -> omnifacts_<id>_<lang>.mp4 (may be empty)
    translations: Mapping[str, str] = field(default_factory=dict)  # lang -> translations_<lang>.txt
    burned_captions: bool = False  # English captions are burned into the video


def render_upload_guide(episode: Episode, files: UploadFiles) -> str:
    """English-only guide (auto-dubbing) unless several audio languages were built."""
    if len(files.audio) <= 1:
        return _render_en_guide(episode, files)
    return _render_multi_audio_guide(episode, files)


def _render_en_guide(episode: Episode, files: UploadFiles) -> str:
    ln = LANG_NAMES_TR
    meta = files.metadata.get("en", "metadata_en.txt")
    # Turkish is not targeted on this channel (Turkish content lives on another channel)
    trans = [lang for lang in AUTO_DUB_LANGS if lang in files.translations]
    out: list[str] = []
    w = out.append

    w(f"# YouTube yükleme rehberi — {episode.id}")
    w("")
    w(f"Konu: {episode.topic}  ")
    w("Video yalnızca İngilizce seslendirmeli (tek ses izi). İspanyolca ve Portekizce "
      "sesi YouTube'un **otomatik dublaj** (auto-dubbing) özelliği üretir. Aşağıdaki "
      "adımlar Studio'da elle yükleme içindir; video, metinler, küçük resim ve altyazı "
      "API ile de gönderilebilir (en alttaki *API ile yükleme* bölümü).")
    w("")
    n = 0

    def step(text: str) -> None:
        nonlocal n
        n += 1
        w(f"{n}. {text}")

    step("**Videoyu yükle.** YouTube Studio → *Oluştur* → *Video yükle* → "
         f"`{files.main_video}`. Yükleme bitene kadar **Gizli** bırak.")
    step(f"**Başlık, açıklama, etiketler.** `{meta}` dosyasındaki *TITLE* metnini *Başlık*, "
         "*DESCRIPTION* metnini *Açıklama* alanına yapıştır (bölüm zaman damgaları içinde "
         "hazır). *Daha fazla göster* → *Etiketler* alanına *TAGS* satırını yapıştır.")
    step("**Videonun dili.** *Daha fazla göster* → *Dil ve altyazılar* → *Video dili*: "
         "**İngilizce**. Otomatik dublaj bu ayara göre çalışır.")
    step("**Otomatik dublajı aç/kontrol et.** Studio → sol menü *Diller* (Languages) → "
         "videoyu seç. *Otomatik dublaj* açık olmalı (kanal varsayılanı Studio *Ayarlar* "
         "altında, ör. *Yükleme varsayılanları* → *Gelişmiş ayarlar*; menü adları "
         "değişebilir). "
         f"Beklenen diller: **{', '.join(ln[lang] for lang in AUTO_DUB_LANGS)}**.")
    w("   - **Türkçe kapalı kalsın:** Türkçe içerik ayrı kanalda; bu kanalda Türkçe dublaj "
      "ve Türkçe başlık/açıklama çevirisi eklenmez (`translations_tr.txt` kullanılmaz). "
      "Listede Türkçe dublaj görünürse kaldır.")
    step("**Dublajları yayınlamadan önce dinle.** *Diller* sayfasında her otomatik dublajın "
         "satırında *Önizle*'ye tıkla; sayılar, isimler (NASA, Dimorphos, Sagittarius A*) ve "
         "ton doğru mu kontrol et. Sorunlu olanı *Yayından kaldır* / *Sil* ile çıkar, "
         "uygunsa *Yayınla*.")
    if trans:
        step("**Başlık ve açıklama çevirileri.** *Diller* → *Dil ekle* (yoksa) → ilgili "
             "satırda *Başlık ve açıklama* → *Ekle* → dosyadaki TITLE ve DESCRIPTION'ı "
             "yapıştır:")
        for lang in trans:
            w(f"   - {ln[lang]}: `{files.translations[lang]}`")
    if "en" in files.srt:
        note = (" Not: bu videoda altyazı ayrıca gömülü (`--captions`); dublajlı dillerde "
                "İngilizce yazı ekranda kalır."
                if files.burned_captions else
                " Videonun üstünde yazılı altyazı yok: bu dosya yüklenince izleyici altyazıyı "
                "*CC* düğmesiyle açıp kapatabilir ve *Otomatik çevir* ile kendi diline "
                "çevirebilir; dublajlı dillerde ekranda İngilizce yazı kalmaz.")
        step("**İngilizce altyazıyı yükle.** YouTube Studio → sol menü *Altyazılar* "
             "(Subtitles) → videoyu seç → *İngilizce* satırında *Altyazılar* sütunu → "
             "*Ekle* → *Dosya yükle* → *Zamanlamalı* (With timing) → "
             f"`{files.srt['en']}` → *Devam* → *Yayınla*.{note}")
    step(f"**Küçük resim.** *Ayrıntılar* → *Küçük resim* → *Dosya yükle* → `{files.thumbnail}`.")
    step("**Bitiş ekranı (end screen).** *Düzenleyici* → *Bitiş ekranı* → son **20 saniyeye** "
         "*Abone ol* öğesi + *Video: En son yüklenen* veya *İzleyici için en uygun* ekle "
         "(senaryo \"watch this next\" diyor). Video son 20 saniyede sade bırakıldı.")
    step("Her şeyi kontrol et (*Ayarlar* → *Ses parçası* menüsünde dublaj dilleri görünüyor "
         "mu?) ve videoyu **Herkese açık** yap.")
    w("")
    out += _api_upload_section(episode, files)
    return "\n".join(out)


def _api_upload_section(episode: Episode, files: UploadFiles) -> list[str]:
    """``UPLOAD.md``: uploading this folder with ``python -m omnifacts upload``."""
    folder = f"out/{episode.id}"
    langs = ", ".join(LANG_NAMES_TR[lang] for lang in AUTO_DUB_LANGS)
    return [
        "## API ile yükleme",
        "",
        "Studio yerine YouTube Data API v3 ile (bir kez: `.venv/bin/pip install -e "
        "'.[upload]'` ve Google Cloud'da *Desktop app* OAuth istemcisi → "
        "`~/.config/omnifacts/client_secret.json`). Klasör yolunu kendi `--out` "
        "değerinle değiştir:",
        "",
        "```bash",
        f".venv/bin/python -m omnifacts upload {folder} --dry-run",
        f".venv/bin/python -m omnifacts upload {folder}",
        "```",
        "",
        f"- Gönderilenler: `{files.main_video}` (gizli; `--privacy`, `--publish-at`), "
        f"`{files.metadata.get('en', 'metadata_en.txt')}` başlık/açıklama/etiketleri, "
        "İspanyolca ve Portekizce başlık/açıklama (başka dil yok), "
        f"`{files.thumbnail}`"
        + (f", `{files.srt['en']}` (İngilizce altyazı)" if "en" in files.srt else "")
        + ". Kategori Science & Technology, dil İngilizce, çocuklara özel değil, "
        "yapay (AI) seslendirme beyanı açık.",
        "- İlk çalıştırmada tarayıcı açılır: hesap seçiminde **OmniFacts** kanalını seç. "
        "Bağlanılan kanal @OmniFacts_1907 değilse yükleme durur.",
        "- Sonuç `upload_result.json` dosyasına yazılır; aynı klasör `--force` olmadan "
        "tekrar yüklenmez. Bir yükleme ~2050 kota birimi (günlük 10000).",
        "- Küçük resim ya da altyazı başarısız olursa `--resume` yalnızca o adımları "
        "yeniden dener (video yeniden yüklenmez). Küçük resim HTTP 403 ile reddedilirse "
        "kanalı https://www.youtube.com/verify adresinden telefonla doğrula.",
        f"- **Elle kalan:** otomatik dublajı Studio'da aç ve dinle ({langs}; yukarıdaki "
        "*Otomatik dublaj* adımları), **Türkçe kapalı kalsın**; bitiş ekranı.",
        "- Google denetiminden geçmemiş Cloud projeleriyle yüklenen videolar YouTube "
        "tarafından **gizli (private) kilitlenir**; herkese açık yayın için proje "
        "denetimi gerekir.",
        "",
    ]


def _render_multi_audio_guide(episode: Episode, files: UploadFiles) -> str:
    langs = [lang for lang in LANGS if lang in files.metadata]
    extra = [lang for lang in langs if lang != "en"]
    ln = LANG_NAMES_TR
    out: list[str] = []
    w = out.append

    w(f"# YouTube yükleme rehberi — {episode.id}")
    w("")
    w(f"Konu: {episode.topic}  ")
    w("Bu klasördeki tüm dosya adları aşağıda olduğu gibi kullanılır. Yükleme elle yapılır.")
    w("")
    w("## Yöntem A — Tek video + ek ses parçaları (önerilen)")
    w("")
    w("1. **Videoyu yükle.** YouTube Studio → *Oluştur* → *Video yükle* → "
      f"`{files.main_video}` dosyasını seç.")
    w("2. **İngilizce başlık ve açıklama.** "
      f"`{files.metadata.get('en', 'metadata_en.txt')}` dosyasındaki *TITLE* metnini "
      "*Başlık*, *DESCRIPTION* metnini *Açıklama* alanına yapıştır. *Daha fazla göster* "
      "altında *Etiketler* alanına *TAGS* satırını yapıştır.")
    w("3. **Videonun dili.** *Daha fazla göster* → *Dil ve altyazılar* → *Video dili*: "
      "**İngilizce**.")
    w(f"4. **Küçük resmi yükle.** *Küçük resim* → *Dosya yükle* → `{files.thumbnail}`.")
    w("5. Videoyu şimdilik **Gizli** ya da **Liste dışı** kaydet; ek diller eklendikten "
      "sonra herkese açık yap.")
    if extra:
        w("6. **Çevirili başlık ve açıklama.** Studio → *Altyazılar* (Subtitles) → videoyu seç "
          "→ *Dil ekle*. Her dil için *Başlık ve açıklama* sütununda *Ekle*'ye tıkla ve "
          "ilgili dosyadaki TITLE ve DESCRIPTION metnini yapıştır:")
        for lang in extra:
            w(f"   - {ln[lang]}: `{files.metadata[lang]}`")
        w("7. **Ses parçalarını ekle.** Aynı *Altyazılar/Diller* sayfasında her dil satırında "
          "*Ses* sütunu → *Ekle* (\"Ses parçası ekle\") → dosyayı yükle → *Yayınla*:")
        for lang in extra:
            w(f"   - {ln[lang]}: `{files.audio[lang]}`")
        w("   Ses dosyaları videoyla aynı uzunluktadır; YouTube farklı uzunluktaki parçayı "
          "reddeder.")
    w(f"{8 if extra else 6}. **Altyazıları yükle.** *Altyazılar* → her dil satırında "
      "*Altyazılar* sütunu → *Ekle* → *Dosya yükle* → *Zamanlamalı* → dosyayı seç:")
    for lang in langs:
        if lang in files.srt:
            w(f"   - {ln[lang]}: `{files.srt[lang]}`")
    w(f"{9 if extra else 7}. Her şeyi kontrol et (Ayarlar → *Ses parçası* menüsünde "
      "diller görünüyor mu?) ve videoyu **Herkese açık** yap.")
    w("")
    w("> Not: `" + files.main_video + "` dosyasının içinde de tüm diller ek ses akışı "
      "olarak bulunur, ama YouTube yalnızca ilk (İngilizce) akışı kullanır. Diğer diller "
      "için ses parçalarını Studio'dan ayrıca eklemek gerekir.")
    w("")
    w("## Yöntem B — Ses parçası özelliği hesapta yoksa: her dil için ayrı video")
    w("")
    w("*Ses parçası ekle* seçeneği her kanalda açık değildir. Görünmüyorsa her dili ayrı "
      "bir video olarak yükle:")
    w("")
    if files.per_lang_video:
        for i, lang in enumerate(langs, start=1):
            if lang not in files.per_lang_video:
                continue
            w(f"{i}. **{ln[lang]}:** `{files.per_lang_video[lang]}` dosyasını yükle; "
              f"başlık/açıklama/etiketler için `{files.metadata[lang]}`, küçük resim için "
              f"`{files.thumbnail}`, altyazı için `{files.srt.get(lang, '-')}` kullan. "
              f"*Video dili*: **{ln[lang]}**.")
        w("")
        w("Videoların açıklamalarına birbirlerinin bağlantılarını eklemek izleyicinin "
          "kendi dilini bulmasını kolaylaştırır. Açıklamadaki \"🎧 ... audio track\" "
          "cümlesini bu yöntemde silmeyi unutma.")
    else:
        w("Dil başına video dosyaları üretilmedi (`--no-per-lang`). Üretmek için komutu "
          "`--no-per-lang` olmadan tekrar çalıştır:")
        w("")
        w("```bash")
        w(f".venv/bin/python -m omnifacts build episodes/{episode.id}")
        w("```")
    w("")
    return "\n".join(out)


def write_upload_guide(episode: Episode, out_dir: Path, files: UploadFiles) -> Path:
    path = Path(out_dir) / "UPLOAD.md"
    path.write_text(render_upload_guide(episode, files), encoding="utf-8")
    return path
