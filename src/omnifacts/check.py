"""Editorial checks for an episode (retention, length, sources, duplicates).

Usage::

    python -m omnifacts.check EP_DIR [EP_DIR ...]

``load_episode`` validates the schema; on top of that this module checks the
channel's editorial rules (hook, intro/outro length, item length, teasers,
midroll, total length, source domains, image hints, titles and translations,
no repeats of earlier episodes). The report is Turkish, one line per rule:
``✓`` passed, ``⚠`` advisory, ``✗`` failed plus a fix. Any ``✗`` -> exit 1.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

from omnifacts.episode import EPISODE_FILENAME, ITEM_COUNT, Episode, EpisodeError, load_episode

WORDS_PER_MINUTE = 150

HOOK_IDEAL_WORDS = 25  # ~10 s; above this only a warning
HOOK_MAX_WORDS = 30  # ~12 s; hard limit (same as the schema)
INTRO_MAX_WORDS = 28  # ~10 s
OUTRO_MAX_WORDS = 50  # ~20 s (end screen)
HEADLINE_MAX_CHARS = 45
ITEM_MIN_WORDS = 60
ITEM_MAX_WORDS = 137  # 110 × 10/8 since the 10-min cap (Dec 2026)
TOTAL_MIN_MINUTES = 5.0
TOTAL_MAX_MINUTES = 10.0  # hard cap; target 5–10 min
TITLE_MAX_CHARS = 70
MAX_ITEM_CLIPS = 4  # items with an own 3D clip ("clip": "local:<name>")
MIDROLL_AFTER_RANK = 5
TRANSLATION_LANGS: tuple[str, ...] = ("es", "pt")

# Authoritative sources. A host matches an entry if it equals it or ends with
# "." + entry; public-sector suffixes match any host ending in them.
ALLOWED_DOMAINS: tuple[str, ...] = (
    "nasa.gov", "noaa.gov", "usgs.gov", "nih.gov", "cdc.gov", "nps.gov", "loc.gov",
    "si.edu", "smithsonianmag.com", "britannica.com", "nature.com", "science.org",
    "nationalgeographic.com", "esa.int", "who.int", "eso.org", "mbari.org",
    "nhm.ac.uk", "pnas.org", "royalsocietypublishing.org", "cell.com",
    "scientificamerican.com", "amnh.org", "metmuseum.org", "britishmuseum.org",
    "un.org", "unesco.org", "iucnredlist.org", "worldwildlife.org", "nhs.uk",
    "clevelandclinic.org", "mayoclinic.org", "ocean.si.edu",
)
ALLOWED_SUFFIXES: tuple[str, ...] = (".gov", ".edu", ".gov.uk", ".ac.uk", ".mil")
REJECTED_DOMAINS: tuple[str, ...] = ("wikipedia.org", "wikimedia.org", "fandom.com")
# Shorts also accept the standard phrase/etymology references and record keepers.
SHORT_EXTRA_DOMAINS: tuple[str, ...] = (
    "phrases.org.uk", "wordorigins.org", "oup.com", "oed.com", "merriam-webster.com",
    "etymonline.com",
    # Record/ranking Shorts: the body that keeps or publishes the figure.
    "riaa.com", "boxofficemojo.com", "grammy.com", "guinnessworldrecords.com",
    "skyscrapercenter.com", "aci.aero", "formula1.com", "24h-lemans.com",
    "jb-honshi.co.jp", "ford.com", "global.toyota", "rmsothebys.com",
)
# A year in review reports news: large news agencies/broadcasters and the bodies that keep a record.
ALMANAC_EXTRA_DOMAINS: tuple[str, ...] = (
    "apnews.com", "reuters.com", "npr.org", "pbs.org", "bbc.com", "bbc.co.uk", "cbsnews.com",
    "cbssports.com", "abcnews.com", "aljazeera.com", "euronews.com", "worldathletics.org",
    "olympics.com", "fifa.com", "mlb.com", "wmo.int", "nobelprize.org", "sagradafamilia.org",
)
ALMANAC_ITEM_MIN_WORDS = 20
ALMANAC_ITEM_MAX_WORDS = 160
SHORT_MIN_WORDS = 60  # ~20 s of narration
SHORT_MAX_WORDS = 110  # ~45 s
SHORT_TAG = "#Shorts"
STORY_ITEM_MIN_WORDS = 30  # coda fact parts of a "story" episode
STORY_ITEM_MAX_WORDS = 137  # 110 × 10/8 since the 10-min cap (Dec 2026)
STORY_CREDIT_WORDS: tuple[str, ...] = ("story by", "written by", "based on")

IMAGE_HINT_MIN_WORDS = 3
IMAGE_URL_HOSTS: tuple[str, ...] = (
    "images.nasa.gov", "images-assets.nasa.gov", "wikimedia.org", "wikipedia.org", "noaa.gov",
)
LIVING_TOPIC_WORDS: tuple[str, ...] = (
    "animal", "creature", "species", "wildlife", "fish", "bird", "insect", "reptile",
    "mammal", "marine life", "sea life", "ocean life", "dinosaur", "plant", "fungi",
)
# "Genus species" (capitalised genus, lower-case epithet)
_BINOMIAL = re.compile(r"\b[A-Z][a-z]{2,} [a-z]{3,}\b")

Status = Literal["ok", "warn", "fail"]
_MARK: dict[Status, str] = {"ok": "✓", "warn": "⚠", "fail": "✗"}


@dataclass(frozen=True)
class Result:
    status: Status
    message: str
    fix: str = ""

    def line(self) -> str:
        text = f"{_MARK[self.status]} {self.message}"
        if self.fix and self.status != "ok":
            text += f" → {self.fix}"
        return text


def words(text: str) -> int:
    return len(text.split())


def minutes(n_words: int) -> float:
    return n_words / WORDS_PER_MINUTE


def domain_allowed(url: str, extra: tuple[str, ...] = ()) -> bool:
    host = (urlparse(url).hostname or "").lower()
    if not host or any(host == d or host.endswith("." + d) for d in REJECTED_DOMAINS):
        return False
    if any(host == d or host.endswith("." + d) for d in ALLOWED_DOMAINS + extra):
        return True
    return any(host.endswith(s) for s in ALLOWED_SUFFIXES)


def _normalize(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", text.lower()).split())


def total_words(episode: Episode) -> int:
    return sum(words(seg.text["en"]) for seg in episode.segments())


# --- individual rules ----------------------------------------------------------


def check_hook(ep: Episode) -> Result:
    if ep.hook is None:
        return Result("fail", "Hook yok",
                      "ilk 8 sn için en çok ~25 kelimelik bir 'hook' ekle (en şaşırtıcı 2 bilgi + #1 merakı)")
    n = words(ep.hook["en"])
    if n > HOOK_MAX_WORDS:
        return Result("fail", f"Hook çok uzun ({n} kelime)",
                      f"en çok {HOOK_IDEAL_WORDS} kelimeye kısalt")
    if n > HOOK_IDEAL_WORDS:
        return Result("warn", f"Hook {n} kelime (ideal ≤{HOOK_IDEAL_WORDS})",
                      "bir cümleyi kısaltmayı düşün")
    return Result("ok", f"Hook var ({n} kelime)")


def check_intro(ep: Episode) -> Result:
    n = words(ep.intro["en"])
    secs = n / WORDS_PER_MINUTE * 60
    if n > INTRO_MAX_WORDS:
        return Result("fail", f"Intro çok uzun ({n} kelime ≈ {secs:.0f} sn)",
                      f"en çok {INTRO_MAX_WORDS} kelime (≈10 sn) olsun")
    if ep.intro["en"].lower().lstrip().startswith("welcome"):
        return Result("fail", "Intro 'Welcome' ile başlıyor",
                      "selamlamayı kaldır, doğrudan konuya gir")
    return Result("ok", f"Intro {n} kelime (≈{secs:.0f} sn)")


def check_rank_order(raw_items: Any) -> Result:
    ranks = [it.get("rank") for it in raw_items if isinstance(it, dict)] \
        if isinstance(raw_items, list) else []
    expected = list(range(ITEM_COUNT, 0, -1))
    if ranks != expected:
        return Result("fail", f"Item sırası 10→1 değil: {ranks}",
                      "items listesini rank 10'dan 1'e sırala")
    return Result("ok", f"{ITEM_COUNT} item, sıra 10→1")


def check_headlines(ep: Episode) -> Result:
    long = [f"#{it.rank} ({len(it.headline['en'])})" for it in ep.items
            if len(it.headline["en"]) > HEADLINE_MAX_CHARS]
    if long:
        return Result("fail", f"Uzun başlık(lar): {', '.join(long)}",
                      f"her headline en çok {HEADLINE_MAX_CHARS} karakter olsun")
    return Result("ok", f"Tüm headline'lar ≤{HEADLINE_MAX_CHARS} karakter")


def check_teasers(ep: Episode) -> Result:
    missing = [f"#{it.rank}" for it in ep.items if it.rank != 1 and it.teaser is None]
    if missing:
        return Result("fail", f"Teaser eksik: {', '.join(missing)}",
                      "her item'a (#1 hariç) bir sonraki bilgiye merak köprüsü kuran tek cümle ekle")
    return Result("ok", "Teaser'lar tamam (#10–#2)")


def check_midroll(ep: Episode) -> Result:
    if ep.midroll_prompt is None:
        return Result("fail", "Midroll yorum çağrısı yok",
                      f"midroll_prompt ekle (after_rank: {MIDROLL_AFTER_RANK})")
    if ep.midroll_prompt.after_rank != MIDROLL_AFTER_RANK:
        return Result("fail", f"Midroll #{ep.midroll_prompt.after_rank} sonrasında",
                      f"after_rank değerini {MIDROLL_AFTER_RANK} yap")
    return Result("ok", f"Midroll #{MIDROLL_AFTER_RANK} sonrasında")


def check_outro(ep: Episode) -> Result:
    n = words(ep.outro["en"])
    secs = n / WORDS_PER_MINUTE * 60
    if n > OUTRO_MAX_WORDS:
        return Result("fail", f"Outro çok uzun ({n} kelime ≈ {secs:.0f} sn)",
                      f"en çok {OUTRO_MAX_WORDS} kelime (≈20 sn, bitiş ekranı) olsun")
    return Result("ok", f"Outro {n} kelime (≈{secs:.0f} sn)")


def check_item_lengths(ep: Episode) -> Result:
    bad = []
    for it in ep.items:
        n = words(it.text["en"])
        if not ITEM_MIN_WORDS <= n <= ITEM_MAX_WORDS:
            bad.append(f"#{it.rank} ({n})")
    if bad:
        return Result("fail", f"Item metni aralık dışı: {', '.join(bad)}",
                      f"her item metni {ITEM_MIN_WORDS}–{ITEM_MAX_WORDS} kelime olsun")
    return Result("ok", f"Item metinleri {ITEM_MIN_WORDS}–{ITEM_MAX_WORDS} kelime")


def check_total(ep: Episode) -> Result:
    n = total_words(ep)
    mins = minutes(n)
    if not TOTAL_MIN_MINUTES <= mins <= TOTAL_MAX_MINUTES:
        hint = "item'ları uzat" if mins < TOTAL_MIN_MINUTES else "item'ları kısalt"
        return Result("fail", f"Toplam süre ≈{mins:.1f} dk ({n} kelime)",
                      f"{TOTAL_MIN_MINUTES:.0f}–{TOTAL_MAX_MINUTES:.0f} dk hedefle, {hint}")
    return Result("ok", f"Toplam ≈{mins:.1f} dk ({n} kelime, {WORDS_PER_MINUTE} kelime/dk)")


def check_sources(ep: Episode) -> list[Result]:
    extra = (SHORT_EXTRA_DOMAINS if ep.is_short
             else SHORT_EXTRA_DOMAINS + ALMANAC_EXTRA_DOMAINS if ep.is_almanac else ())
    not_https = [f"#{it.rank}" for it in ep.items if urlparse(it.source).scheme != "https"]
    bad_domain = [f"#{it.rank} ({urlparse(it.source).hostname})" for it in ep.items
                  if not domain_allowed(it.source, extra)]
    out = [
        Result("fail", f"https olmayan kaynak: {', '.join(not_https)}",
               "kaynağın https adresini kullan")
        if not_https else Result("ok", "Tüm kaynaklar https"),
        Result("fail", f"İzin listesi dışında kaynak: {', '.join(bad_domain)}",
               "NASA, NOAA, .gov, .edu, Smithsonian, Britannica, nature.com, science.org, "
               "NatGeo gibi birincil bir kaynakla değiştir (Wikipedia tek başına olmaz)")
        if bad_domain else Result("ok", "Tüm kaynaklar izin listesinde"),
    ]
    return out


def image_hint_problem(hint: str | None) -> str:
    """Why an ``image`` hint is too weak for the fetcher ("" = fine).

    A URL must point at NASA images, Wikimedia Commons or NOAA (the only
    hosts the fetcher accepts); a text hint needs at least
    ``IMAGE_HINT_MIN_WORDS`` words, because one- or two-word hints match
    unrelated pictures ("anglerfish" -> a monkfish dish, "vampire squid" -> a
    painting called "Vampire").
    """
    if not hint or not hint.strip():
        return "yok"
    parsed = urlparse(hint.strip())
    if parsed.scheme in ("http", "https") and parsed.netloc:
        host = (parsed.hostname or "").lower()
        if not any(host == h or host.endswith("." + h) for h in IMAGE_URL_HOSTS):
            return f"desteklenmeyen URL ({host})"
        return ""
    if words(hint) < IMAGE_HINT_MIN_WORDS:
        return f"çok kısa ({words(hint)} kelime)"
    return ""


def is_living_topic(topic: str) -> bool:
    text = f" {topic.lower()} "
    return any(k in text for k in LIVING_TOPIC_WORDS)


def check_images(ep: Episode) -> list[Result]:
    hints = [("intro", ep.intro_image)] + [(f"#{it.rank}", it.image) for it in ep.items]
    item_hints = hints[1:]
    missing = [k for k, h in item_hints if not h]
    weak = [f"{k} ({p})" for k, h in hints if h and (p := image_hint_problem(h))]
    out: list[Result] = []
    if missing:
        out.append(Result("fail", f"Görsel ipucu eksik: {', '.join(missing)}",
                          "'image' alanına NASA/Commons/NOAA URL'si ya da bilimsel ad + "
                          "ortak ad + bağlam yaz"))
    elif weak:
        out.append(Result("fail", f"Zayıf görsel ipucu: {', '.join(weak)}",
                          "NASA images / Commons / NOAA URL'si ver ya da en az "
                          f"{IMAGE_HINT_MIN_WORDS} kelime yaz (bilimsel ad + ortak ad + bağlam)"))
    else:
        out.append(Result("ok", "Görsel ipuçları URL ya da en az "
                                f"{IMAGE_HINT_MIN_WORDS} kelime"))
    if is_living_topic(ep.topic):
        no_name = [k for k, h in item_hints
                   if h and not urlparse(h).netloc and not _BINOMIAL.search(h)]
        if no_name:
            out.append(Result("warn", f"Bilimsel ad yok: {', '.join(no_name)}",
                              "canlılar için 'Vampyroteuthis infernalis vampire squid' gibi "
                              "bilimsel ad + ortak ad yaz"))
    return out


def check_clips(ep: Episode, root: Path | None = None) -> list[Result]:
    """Items' own 3D clips (``"clip": "local:<name>"``): the mp4 + credit json exist, and
    only a few key scenes use one (the rest are licence-checked pictures)."""
    clips = [(it.rank, it.clip) for it in ep.items if it.clip]
    if not clips:
        return []
    from omnifacts.shorts import LOCAL_CLIPS, ShortsError, local_clip  # noqa: PLC0415

    if root is None:  # run from the project root (CI pip-installs the package), else the source tree
        root = LOCAL_CLIPS if LOCAL_CLIPS.is_dir() else Path(__file__).resolve().parents[2] / LOCAL_CLIPS
    bad = []
    for rank, clip in clips:
        try:
            local_clip(clip.removeprefix("local:"), root)
        except ShortsError as exc:
            bad.append(f"#{rank} {exc}")
    out = [Result("fail", f"Klip eksik/bozuk: {'; '.join(bad)}",
                  "tools/three3d ile assets/clips/<ad>.mp4 + .json (author/license/source_url) "
                  "üret") if bad else Result("ok", f"{len(clips)} 3D klip (assets/clips) hazır")]
    if len(clips) > MAX_ITEM_CLIPS:
        out.append(Result("warn", f"{len(clips)} item'da klip var",
                          f"3D yalnız {MAX_ITEM_CLIPS} kilit sahnede; gerisi lisanslı görsel"))
    return out


def check_titles(ep: Episode) -> list[Result]:
    out = []
    n = len(ep.title["en"])
    out.append(
        Result("fail", f"YouTube başlığı {n} karakter",
               f"en çok {TITLE_MAX_CHARS} karakter; ana kelimeyi başa al")
        if n > TITLE_MAX_CHARS else Result("ok", f"YouTube başlığı {n} karakter")
    )
    missing = [f"{field}.{lang}" for lang in TRANSLATION_LANGS
               for field, loc in (("title", ep.title), ("description", ep.description))
               if lang not in loc]
    long = [f"title.{lang} ({len(ep.title[lang])})" for lang in TRANSLATION_LANGS
            if lang in ep.title and len(ep.title[lang]) > TITLE_MAX_CHARS + 10]
    if missing:
        out.append(Result("fail", f"Çeviri eksik: {', '.join(missing)}",
                          "ES ve PT başlık ve açıklama çevirilerini ekle"))
    elif long:
        out.append(Result("fail", f"Çevrilmiş başlık çok uzun: {', '.join(long)}",
                          f"en çok {TITLE_MAX_CHARS + 10} karakter"))
    else:
        out.append(Result("ok", "ES/PT başlık ve açıklama çevirileri var"))
    return out


def check_short(ep: Episode) -> list[Result]:
    """Rules for a vertical Short: title ends with #Shorts, 60-110 narrated words, es/pt."""
    title = ep.title["en"]
    n = total_words(ep)
    secs = n / WORDS_PER_MINUTE * 60
    missing = [f"{field}.{lang}" for lang in TRANSLATION_LANGS
               for field, loc in (("title", ep.title), ("description", ep.description))
               if lang not in loc]
    return [
        Result("fail", f"Short başlığı '{SHORT_TAG}' ile bitmiyor",
               f"başlığın sonuna ' {SHORT_TAG}' ekle")
        if not title.rstrip().endswith(SHORT_TAG)
        else Result("ok", f"Short başlığı {len(title)} karakter, {SHORT_TAG} ile bitiyor"),
        Result("fail", f"Short anlatımı {n} kelime (≈{secs:.0f} sn)",
               f"{SHORT_MIN_WORDS}–{SHORT_MAX_WORDS} kelime (≈20–45 sn) hedefle")
        if not SHORT_MIN_WORDS <= n <= SHORT_MAX_WORDS
        else Result("ok", f"Short anlatımı {n} kelime (≈{secs:.0f} sn)"),
        Result("fail", f"Çeviri eksik: {', '.join(missing)}",
               "ES ve PT başlık ve açıklama çevirilerini ekle")
        if missing else Result("ok", "ES/PT başlık ve açıklama çevirileri var"),
    ]


def check_story(ep: Episode) -> list[Result]:
    """Rules for a narrated story + sourced coda: fact parts 30-110 words, author credited."""
    bad = [f"#{it.rank} ({words(it.text['en'])})" for it in ep.items
           if not STORY_ITEM_MIN_WORDS <= words(it.text["en"]) <= STORY_ITEM_MAX_WORDS]
    desc = ep.description["en"].lower()
    return [
        Result("fail", f"Kapanış bilgi metni aralık dışı: {', '.join(bad)}",
               f"her item {STORY_ITEM_MIN_WORDS}–{STORY_ITEM_MAX_WORDS} kelime olsun")
        if bad else Result("ok", f"Kapanış bilgileri {STORY_ITEM_MIN_WORDS}–"
                                 f"{STORY_ITEM_MAX_WORDS} kelime ({len(ep.items)} item)"),
        Result("ok", "Açıklamada yazar atfı var")
        if any(w in desc for w in STORY_CREDIT_WORDS)
        else Result("fail", "Açıklamada yazar atfı yok",
                    "açıklamaya 'A short story by <yazar>' ya da 'Based on ...' ekle"),
    ]


def check_almanac(ep: Episode) -> list[Result]:
    """Rules for a year in review: every month 20-160 words."""
    out = []
    for item in ep.items:
        n = words(item.text["en"])
        if not ALMANAC_ITEM_MIN_WORDS <= n <= ALMANAC_ITEM_MAX_WORDS:
            out.append(Result("fail", f"#{item.rank} metni {n} kelime",
                              f"{ALMANAC_ITEM_MIN_WORDS}-{ALMANAC_ITEM_MAX_WORDS} kelime olmalı"))
    return out or [Result("ok", f"{len(ep.items)} sayfa {ALMANAC_ITEM_MIN_WORDS}-"
                                f"{ALMANAC_ITEM_MAX_WORDS} kelime")]


def _other_episodes(ep_dir: Path) -> list[tuple[str, dict[str, Any]]]:
    parent = ep_dir.parent
    others = []
    for path in sorted(parent.glob(f"*/{EPISODE_FILENAME}")):
        if path.parent.resolve() == ep_dir.resolve():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict):
            others.append((path.parent.name, data))
    return others


def _en(value: Any) -> str:
    if isinstance(value, dict) and isinstance(value.get("en"), str):
        return str(value["en"])
    return ""


def check_repeats(ep: Episode) -> list[Result]:
    others = _other_episodes(ep.root)
    topic, title = _normalize(ep.topic), _normalize(ep.title["en"])
    clash = []
    headline_hits = []
    source_hits = []
    my_headlines = {_normalize(it.headline["en"]): it.rank for it in ep.items}
    my_sources = {it.source.rstrip("/"): it.rank for it in ep.items}
    for name, data in others:
        if _normalize(str(data.get("topic", ""))) == topic:
            clash.append(f"{name} (konu)")
        if _normalize(_en(data.get("title"))) == title:
            clash.append(f"{name} (başlık)")
        for raw in data.get("items", []) if isinstance(data.get("items"), list) else []:
            if not isinstance(raw, dict):
                continue
            h = _normalize(_en(raw.get("headline")))
            if h in my_headlines:
                headline_hits.append(f"#{my_headlines[h]} = {name}")
            src = str(raw.get("source", "")).rstrip("/")
            if src in my_sources:
                source_hits.append(f"#{my_sources[src]} = {name}")
    out = [
        Result("fail", f"Konu/başlık daha önce kullanılmış: {', '.join(clash)}",
               "farklı bir konu ya da açı seç")
        if clash else Result("ok", f"Konu ve başlık yeni ({len(others)} bölümle karşılaştırıldı)"),
        Result("fail", f"Aynı bilgi başlığı önceki bölümde: {', '.join(headline_hits)}",
               "bu bilgiyi farklı bir bilgiyle değiştir")
        if headline_hits else Result("ok", "Item başlıkları önceki bölümlerde geçmiyor"),
    ]
    if source_hits:
        out.append(Result("warn", f"Aynı kaynak önceki bölümde de var: {', '.join(source_hits)}",
                          "aynı bilgiyi tekrar anlatmadığından emin ol"))
    return out


def check_episode(ep_dir: Path) -> tuple[str, list[Result]]:
    """Run every rule on one episode folder. Returns (label, results)."""
    try:
        ep = load_episode(ep_dir)
    except EpisodeError as exc:
        return str(ep_dir), [Result("fail", f"Şema hatası: {exc}", "episode.json'u düzelt")]
    raw = json.loads((ep.root / EPISODE_FILENAME).read_text(encoding="utf-8"))
    if ep.is_short:
        results = [Result("ok", "Şema geçerli (load_episode, short)"), check_hook(ep),
                   *check_short(ep), *check_sources(ep), *check_repeats(ep)]
        return f"{ep.id} — {ep.title['en']}", results
    if ep.is_almanac:
        results = [Result("ok", "Şema geçerli (load_episode, almanac)"), check_hook(ep),
                   check_intro(ep), check_headlines(ep), check_outro(ep), *check_almanac(ep),
                   *check_sources(ep), *check_titles(ep), *check_repeats(ep)]
        return f"{ep.id} — {ep.title['en']}", results
    if ep.is_story:
        results = [Result("ok", "Şema geçerli (load_episode, story)"), check_hook(ep),
                   check_intro(ep), check_headlines(ep), check_outro(ep), *check_story(ep),
                   *check_sources(ep), *check_titles(ep), *check_repeats(ep)]
        return f"{ep.id} — {ep.title['en']}", results
    results = [Result("ok", "Şema geçerli (load_episode)"),
               check_hook(ep), check_intro(ep), check_rank_order(raw.get("items")),
               check_headlines(ep), check_teasers(ep), check_midroll(ep), check_outro(ep),
               check_item_lengths(ep), check_total(ep), *check_sources(ep),
               *check_images(ep), *check_clips(ep), *check_titles(ep), *check_repeats(ep)]
    return f"{ep.id} — {ep.title['en']}", results


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m omnifacts.check",
        description="Bölüm denetleyicisi: şema + editoryal kurallar (✗ varsa çıkış kodu 1)",
    )
    parser.add_argument("episodes", nargs="+", type=Path, metavar="EP_DIR")
    args = parser.parse_args(list(argv) if argv is not None else None)
    failed = 0
    for ep_dir in args.episodes:
        label, results = check_episode(ep_dir)
        fails = sum(r.status == "fail" for r in results)
        print(f"\n{label}")
        for r in results:
            print(f"  {r.line()}")
        print(f"  ⇒ {'GEÇTİ' if not fails else f'KALDI ({fails} hata)'}")
        failed += bool(fails)
    print(f"\nSonuç: {len(args.episodes) - failed}/{len(args.episodes)} bölüm geçti.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
