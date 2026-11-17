"""YouTube metadata: per-language title/description/tags and the upload guide.

``write_metadata`` writes ``metadata_<lang>.txt`` with TITLE, DESCRIPTION and
TAGS sections. The description is the episode's own text plus, appended
automatically:

* chapter timestamps computed from the narration durations (YouTube rules:
  first chapter at 0:00, at least 3 chapters, each at least 10 seconds),
* a numbered "Sources" list (skipped when every source URL is already in the
  episode description),
* hashtags (taken from the end of the episode description if present,
  otherwise generated from the tags) on the last line.

``write_upload_guide`` writes ``UPLOAD.md``, a Turkish step-by-step guide for
the manual upload in YouTube Studio.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from omnifacts.episode import DESCRIPTION_MAX, LANGS, Episode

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
    "en": {"intro": "Intro", "outro": "Outro", "chapters": "Chapters", "sources": "Sources"},
    "es": {
        "intro": "Introducción",
        "outro": "Cierre",
        "chapters": "Capítulos",
        "sources": "Fuentes",
    },
    "pt": {
        "intro": "Introdução",
        "outro": "Encerramento",
        "chapters": "Capítulos",
        "sources": "Fontes",
    },
    "tr": {"intro": "Giriş", "outro": "Kapanış", "chapters": "Bölümler", "sources": "Kaynaklar"},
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
    for seg in segments:
        if seg.kind == "item":
            assert seg.headline is not None and seg.rank is not None
            label = f"#{seg.rank} {seg.headline[lang]}"
        else:
            label = labels[seg.kind]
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
    for tag in episode.tags[lang]:
        h = _hashtag(tag)
        if h and h.lower() not in {x.lower() for x in result}:
            result.append(h)
        if len(result) == GENERATED_HASHTAGS:
            break
    if "#omnifacts" not in {x.lower() for x in result}:
        result.append("#OmniFacts")
    return result


def build_description(
    episode: Episode, lang: str, durations: Mapping[str, float] | None = None
) -> str:
    """Full YouTube description for ``lang``; raises ``MetadataError`` if > 5000 chars."""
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

    parts.append(" ".join(make_hashtags(episode, lang)))
    text = "\n\n".join(parts)

    if "<" in text or ">" in text:
        raise MetadataError(f"description.{lang}: '<' and '>' are not allowed by YouTube")
    if len(text) > DESCRIPTION_MAX:
        raise MetadataError(
            f"description.{lang}: too long after adding chapters/sources/hashtags "
            f"({len(text)} > {DESCRIPTION_MAX} characters)"
        )
    return text


def render_metadata(
    episode: Episode, lang: str, durations: Mapping[str, float] | None = None
) -> str:
    description = build_description(episode, lang, durations)
    tags = ", ".join(episode.tags[lang])
    return (
        f"=== TITLE ===\n{episode.title[lang]}\n\n"
        f"=== DESCRIPTION ===\n{description}\n\n"
        f"=== TAGS ===\n{tags}\n"
    )


def write_metadata(
    episode: Episode,
    out_dir: Path,
    *,
    durations: Mapping[str, float] | None = None,
    langs: Sequence[str] = LANGS,
) -> dict[str, Path]:
    """Write ``metadata_<lang>.txt`` per language; chapters only when ``durations`` given.

    Everything is validated before any file is written.
    """
    texts = {lang: render_metadata(episode, lang, durations) for lang in langs}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    for lang, text in texts.items():
        path = out_dir / f"metadata_{lang}.txt"
        path.write_text(text, encoding="utf-8")
        paths[lang] = path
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


def render_upload_guide(episode: Episode, files: UploadFiles) -> str:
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
