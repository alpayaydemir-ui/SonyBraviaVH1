from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from omnifacts.assets import ImageAsset
from omnifacts.episode import DESCRIPTION_MAX, LANGS, Episode, load_episode
from omnifacts.metadata import (
    Chapter,
    MetadataError,
    UploadFiles,
    build_description,
    compute_chapters,
    credits_section,
    format_timestamp,
    make_hashtags,
    render_translation,
    render_upload_guide,
    write_metadata,
    write_translations,
)

from conftest import EP001_DIR

KEYS = ["intro", *(f"item{r:02d}" for r in range(10, 0, -1)), "outro"]


@pytest.fixture
def episode(episode_dict: dict[str, Any], write_episode: Callable[[Any], Path]) -> Episode:
    return load_episode(write_episode(episode_dict))


def durs(*values: float) -> dict[str, float]:
    assert len(values) == len(KEYS)
    return dict(zip(KEYS, values, strict=True))


# --- timestamps ------------------------------------------------------------


@pytest.mark.parametrize(
    ("seconds", "text"),
    [(0, "0:00"), (9, "0:09"), (75, "1:15"), (600, "10:00"), (3725, "1:02:05")],
)
def test_format_timestamp(seconds: int, text: str) -> None:
    assert format_timestamp(seconds) == text


def test_chapters_simple(episode: Episode) -> None:
    chapters = compute_chapters(episode, durs(25.4, *[30.0] * 10, 12.0))
    assert chapters[0] == Chapter(0, "Intro")
    assert chapters[1] == Chapter(25, "#10 Headline 10 (en)")
    assert chapters[2] == Chapter(55, "#9 Headline 9 (en)")
    assert chapters[-2] == Chapter(int(25.4 + 9 * 30), "#1 Headline 1 (en)")
    assert chapters[-1].label == "Outro"
    assert len(chapters) == 12


def test_chapters_localized(episode: Episode) -> None:
    chapters = compute_chapters(episode, durs(15, *[30.0] * 10, 12.0), "tr")
    assert chapters[0].label == "Giriş"
    assert chapters[1].label == "#10 Headline 10 (tr)"
    assert chapters[-1].label == "Kapanış"


def test_chapters_obey_youtube_rules(episode: Episode) -> None:
    # short intro, a short item and a short outro must be merged away
    chapters = compute_chapters(episode, durs(4.0, 30, 5.5, *[20.0] * 8, 3.0))
    assert chapters[0].start == 0
    assert chapters[0].label == "#10 Headline 10 (en)"  # intro merged into the next
    assert "#9 Headline 9 (en)" not in [c.label for c in chapters]
    assert chapters[-1].label == "#1 Headline 1 (en)"  # outro merged into the previous
    total = int(4 + 30 + 5.5 + 160 + 3)
    ends = [c.start for c in chapters[1:]] + [total]
    assert all(end - c.start >= 10 for c, end in zip(chapters, ends, strict=True))
    assert len(chapters) >= 3


def test_chapters_rounding_uses_whole_seconds(episode: Episode) -> None:
    # 9.6 s rounds the next start down to 0:09 -> chapter too short, merged
    chapters = compute_chapters(episode, durs(9.6, *[30.0] * 10, 30.0))
    assert chapters[0].label == "#10 Headline 10 (en)"
    # 10.0 exactly is allowed
    chapters = compute_chapters(episode, durs(10.0, *[30.0] * 10, 30.0))
    assert chapters[0] == Chapter(0, "Intro")
    assert chapters[1].start == 10


def test_chapters_too_short_video(episode: Episode) -> None:
    with pytest.raises(MetadataError, match="too short"):
        compute_chapters(episode, durs(*[2.0] * 12))


def test_chapters_missing_duration(episode: Episode) -> None:
    d = durs(*[20.0] * 12)
    del d["item05"]
    with pytest.raises(MetadataError, match="item05"):
        compute_chapters(episode, d)


# --- description -----------------------------------------------------------


def test_description_appends_chapters_sources_hashtags(episode: Episode) -> None:
    text = build_description(episode, "en", durs(25, *[30.0] * 10, 12))
    assert text.startswith("Description (en)")
    assert "0:00 Intro\n0:25 #10 Headline 10 (en)\n0:55 #9" in text
    assert "Sources:\n10. https://example.org/fact/10\n9. https://example.org/fact/9" in text
    assert "1. https://example.org/fact/1" in text
    last = text.splitlines()[-1]
    assert last == "#Facts #TagEn #OmniFacts"
    assert text.index("0:00 Intro") < text.index("Sources:") < text.index("#Facts")


def test_description_localized_headings(episode: Episode) -> None:
    text = build_description(episode, "es", durs(25, *[30.0] * 10, 12))
    assert "Fuentes:" in text and "Capítulos:" in text and "0:00 Introducción" in text


def test_description_without_durations_has_no_chapters(episode: Episode) -> None:
    text = build_description(episode, "en")
    assert "0:00" not in text
    assert "Sources:" in text


def test_ep001_keeps_existing_sources_and_hashtags() -> None:
    ep = load_episode(EP001_DIR)
    text = build_description(ep, "en", durs(20, *[40.0] * 10, 15))
    assert text.count("https://oceanservice.noaa.gov/facts/oceanwater.html") == 1
    assert "\nSources:" not in text
    assert text.splitlines()[-1] == "#OceanFacts #DidYouKnow #OmniFacts"
    assert text.count("#OmniFacts") == 1
    # chapters sit before the hashtags
    assert text.index("0:00 Intro") < text.index("#OceanFacts")
    assert make_hashtags(ep, "tr") == ["#OkyanusBilgileri", "#BiliyorMuydunuz", "#OmniFacts"]


def test_description_limit_exact_and_over(
    episode_dict: dict[str, Any], write_episode: Callable[[Any], Path]
) -> None:
    ep = load_episode(write_episode(episode_dict))
    d = durs(25, *[30.0] * 10, 12)
    extra = len(build_description(ep, "en", d).encode()) - len(ep.description["en"])

    episode_dict["description"]["en"] = "x" * (DESCRIPTION_MAX - extra)
    ep = load_episode(write_episode(episode_dict))
    assert len(build_description(ep, "en", d).encode()) == DESCRIPTION_MAX

    episode_dict["description"]["en"] = "x" * (DESCRIPTION_MAX - extra + 1)
    ep = load_episode(write_episode(episode_dict))
    with pytest.raises(MetadataError, match=r"too long .*/ 5001 bytes > 5000"):
        build_description(ep, "en", d)


def test_description_limit_counts_utf8_bytes(
    episode_dict: dict[str, Any], write_episode: Callable[[Any], Path]
) -> None:
    """ep067: under 5000 characters but over 5000 bytes must still shorten the credits."""
    ep = load_episode(write_episode(episode_dict))
    base = len(build_description(ep, "en").encode())
    full = len(credits_section(CREDITS[:2]).encode()) + 2
    pad = (DESCRIPTION_MAX - base - full) // 2 + 1  # "é" = 1 character, 2 bytes
    episode_dict["description"]["en"] += "é" * pad
    ep = load_episode(write_episode(episode_dict))
    text = build_description(ep, "en", credits=CREDITS)
    assert len(text.encode()) <= DESCRIPTION_MAX
    assert "Photo 1 —" not in text and "Author 1 (CC BY 4.0)" in text  # compact level

    episode_dict["description"]["en"] = "é" * (DESCRIPTION_MAX // 2)
    ep = load_episode(write_episode(episode_dict))
    with pytest.raises(MetadataError, match="too long"):
        build_description(ep, "en")


def test_description_rejects_angle_brackets(
    episode_dict: dict[str, Any], write_episode: Callable[[Any], Path]
) -> None:
    episode_dict["items"][0]["headline"]["en"] = "a <b> c"
    ep = load_episode(write_episode(episode_dict))
    with pytest.raises(MetadataError, match="not allowed"):
        build_description(ep, "en", durs(*[20.0] * 12))


# --- image credits -----------------------------------------------------------


def _credit(n: int, provider: str = "wikimedia", lic: str = "CC BY 4.0") -> ImageAsset:
    return ImageAsset(Path(f"/x/{n}.jpg"), f"Photo {n}", f"Author {n}", lic,
                      f"https://commons.wikimedia.org/wiki/File:Photo_{n}.jpg",
                      provider)  # type: ignore[arg-type]


CREDITS = [
    _credit(1),
    ImageAsset(Path("/x/n.jpg"), "Blue whale", "NASA JSC", "Public Domain",
               "https://images.nasa.gov/details/ok1", "nasa"),
    _credit(1),  # same image used twice -> listed once
]


def test_description_image_credits(episode: Episode) -> None:
    text = build_description(episode, "en", durs(25, *[30.0] * 10, 12), CREDITS)
    block = ("Image credits:\n"
             "• Photo 1 — Author 1 — CC BY 4.0 — "
             "https://commons.wikimedia.org/wiki/File:Photo_1.jpg\n"
             "• Blue whale — NASA JSC — Public Domain — https://images.nasa.gov/details/ok1")
    assert block in text
    assert text.index("Sources:") < text.index("Image credits:") < text.index("#Facts")
    assert text.splitlines()[-1] == "#Facts #TagEn #OmniFacts"
    assert "Image credits" not in build_description(episode, "en")
    assert "Görsel kaynakları:" in build_description(episode, "tr", credits=CREDITS)


def test_credits_strip_angle_brackets() -> None:
    bad = ImageAsset(Path("/x"), "a <b>", "<i>Me</i>", "CC0", "https://x.org/a", "wikimedia")
    section = credits_section([bad])
    assert "<" not in section and ">" not in section


def test_credits_compact_when_too_long(
    episode_dict: dict[str, Any], write_episode: Callable[[Any], Path]
) -> None:
    ep = load_episode(write_episode(episode_dict))
    credits = [_credit(i) for i in range(11)]
    base = len(build_description(ep, "en").encode())
    full = len(credits_section(credits).encode()) + 2
    compact = len(credits_section(credits, compact=True).encode()) + 2
    # Room for the compact list only -> compact list is used.
    episode_dict["description"]["en"] += "x" * (DESCRIPTION_MAX - base - compact)
    ep = load_episode(write_episode(episode_dict))
    text = build_description(ep, "en", credits=credits)
    assert len(text.encode()) == DESCRIPTION_MAX
    assert "• Author 3 (CC BY 4.0): https://commons" in text and full > compact
    # One more character -> the list is shortened further, authors stay.
    episode_dict["description"]["en"] += "x"
    ep = load_episode(write_episode(episode_dict))
    text = build_description(ep, "en", credits=credits)
    assert len(text) <= DESCRIPTION_MAX
    assert all(f"Author {i} (CC BY 4.0)" in text for i in range(11))
    # No room even for the shortest form -> MetadataError.
    episode_dict["description"]["en"] = "x" * (DESCRIPTION_MAX - 10)
    ep = load_episode(write_episode(episode_dict))
    with pytest.raises(MetadataError, match="too long"):
        build_description(ep, "en", credits=credits)


def _many_credits() -> list[ImageAsset]:
    """~40 images like a real episode: mostly NASA public domain, a few CC."""
    out: list[ImageAsset] = []
    for i in range(34):
        out.append(ImageAsset(Path(f"/x/pd{i}.jpg"), f"A long NASA image title number {i}",
                              ["NASA GSFC", "NASA/JPL-Caltech", "NASA JSC"][i % 3],
                              "Public Domain",
                              f"https://images.nasa.gov/details/PIA{25000 + i}", "nasa"))
    out += [
        ImageAsset(Path("/x/c1.jpg"), "Ultra Deep Field", "NASA, ESA, S. Beckwith (STScI)",
                   "CC BY 4.0", "https://images.nasa.gov/details/hudf", "nasa"),
        ImageAsset(Path("/x/c2.jpg"), "Galaxies", "NASA GSFC, ESA", "CC BY 4.0",
                   "https://images.nasa.gov/details/gal1", "nasa"),
        ImageAsset(Path("/x/c3.jpg"), "More galaxies", "NASA GSFC, ESA", "CC BY 4.0",
                   "https://images.nasa.gov/details/gal2", "nasa"),
        ImageAsset(Path("/x/c4.jpg"), "Coronal Mass Ejection", "Burkhard Mücke",
                   "CC BY-SA 4.0",
                   "https://commons.wikimedia.org/wiki/File:Coronal_mass_ejection.jpg",
                   "wikimedia"),
    ]
    return out


def test_long_description_shortens_credits(
    episode_dict: dict[str, Any], write_episode: Callable[[Any], Path], tmp_path: Path
) -> None:
    credits = _many_credits()
    d = durs(25, *[30.0] * 10, 12)
    base = len(build_description(load_episode(write_episode(episode_dict)), "en", d))
    # Body long enough that the full and the compact list do not fit (> 5000).
    episode_dict["description"]["en"] += "\n" + "Lorem ipsum dolor sit amet. " * (
        (DESCRIPTION_MAX - base - 1200) // 28)
    ep = load_episode(write_episode(episode_dict))
    assert len(ep.description["en"]) + len(credits_section(credits, level="compact")) \
        > DESCRIPTION_MAX

    text = build_description(ep, "en", d, credits)
    assert len(text) <= DESCRIPTION_MAX
    for c in compute_chapters(ep, d):  # every chapter line is there
        assert f"{format_timestamp(c.start)} {c.label}" in text
    assert text.splitlines()[-1] == "#Facts #TagEn #OmniFacts"
    for author, lic in [("NASA, ESA, S. Beckwith (STScI)", "CC BY 4.0"),
                        ("NASA GSFC, ESA", "CC BY 4.0"), ("Burkhard Mücke", "CC BY-SA 4.0")]:
        assert f"{author} ({lic})" in text
    assert text.count("NASA GSFC, ESA (CC BY 4.0)") == 1  # same author + licence merged
    assert "PIA25000" not in text  # public-domain links go first
    assert "see the pinned comment" in text

    paths = write_metadata(ep, tmp_path, durations=d, credits=credits)
    meta = paths["en"].read_text(encoding="utf-8")
    desc = meta.split("=== DESCRIPTION ===\n")[1].split("\n\n=== TAGS ===")[0]
    assert desc == text
    full_list = (tmp_path / "credits_en.txt").read_text(encoding="utf-8")
    for c in credits:
        assert c.source_url in full_list and c.author in full_list
    assert full_list.count("\n• ") == len(credits)


def test_credits_levels_keep_cc_attribution() -> None:
    credits = _many_credits()
    sizes = [len(credits_section(credits, level=lv)) for lv in
             ("full", "compact", "grouped", "pd-authors", "attribution", "attribution-short")]
    assert sizes == sorted(sizes, reverse=True)
    short = credits_section(credits, level="attribution-short")
    assert "Burkhard Mücke (CC BY-SA 4.0)" in short and "NASA JSC" not in short
    pd = credits_section(credits, level="pd-authors")
    assert "• Public domain: NASA GSFC, NASA/JPL-Caltech, NASA JSC" in pd
    with pytest.raises(ValueError):
        credits_section(credits, level="nope")


def test_write_metadata_with_credits(episode: Episode, tmp_path: Path) -> None:
    paths = write_metadata(episode, tmp_path, credits=CREDITS, langs=["en", "pt"])
    assert "Créditos das imagens:" in paths["pt"].read_text(encoding="utf-8")
    assert "Image credits:" in paths["en"].read_text(encoding="utf-8")


# --- files -----------------------------------------------------------------


def test_write_metadata_default_is_english(episode: Episode, tmp_path: Path) -> None:
    paths = write_metadata(episode, tmp_path / "out", durations=durs(*[20.0] * 12))
    assert list(paths) == ["en"]
    assert [p.name for p in (tmp_path / "out").iterdir()] == ["metadata_en.txt"]


def test_write_metadata(episode: Episode, tmp_path: Path) -> None:
    paths = write_metadata(episode, tmp_path / "out", durations=durs(*[20.0] * 12),
                           langs=LANGS)
    assert sorted(paths) == sorted(LANGS)
    for lang, path in paths.items():
        assert path.name == f"metadata_{lang}.txt"
        text = path.read_text(encoding="utf-8")
        assert re.search(
            r"^=== TITLE ===\n.+\n\n=== DESCRIPTION ===\n.+=== TAGS ===\n.+\n$", text, re.S
        )
        assert f"Title ({lang})" in text
        assert f"facts, tag {lang}" in text


def test_write_metadata_writes_nothing_on_error(
    episode_dict: dict[str, Any], write_episode: Callable[[Any], Path], tmp_path: Path
) -> None:
    episode_dict["description"]["tr"] = "x" * DESCRIPTION_MAX
    ep = load_episode(write_episode(episode_dict))
    out = tmp_path / "out"
    with pytest.raises(MetadataError):
        write_metadata(ep, out, durations=durs(*[20.0] * 12), langs=LANGS)
    assert not out.exists()


def test_upload_guide_names_real_files(episode: Episode) -> None:
    files = UploadFiles(
        main_video="omnifacts_test001_main.mp4",
        thumbnail="thumbnail_en.png",
        metadata={lang: f"metadata_{lang}.txt" for lang in LANGS},
        audio={lang: f"audio_{lang}.m4a" for lang in LANGS},
        srt={lang: f"subs_{lang}.srt" for lang in LANGS},
        per_lang_video={lang: f"omnifacts_test001_{lang}.mp4" for lang in LANGS},
    )
    text = render_upload_guide(episode, files)
    for name in (
        "omnifacts_test001_main.mp4",
        "thumbnail_en.png",
        "metadata_en.txt",
        "metadata_tr.txt",
        "audio_es.m4a",
        "audio_pt.m4a",
        "audio_tr.m4a",
        "subs_en.srt",
        "subs_tr.srt",
        "omnifacts_test001_pt.mp4",
    ):
        assert f"`{name}`" in text, name
    assert "`audio_en.m4a`" not in text  # EN audio is already in the main video
    assert "Yöntem B" in text


def test_upload_guide_without_per_lang(episode: Episode) -> None:
    files = UploadFiles(
        main_video="m.mp4",
        thumbnail="t.png",
        metadata={lang: f"metadata_{lang}.txt" for lang in LANGS},
        audio={lang: f"audio_{lang}.m4a" for lang in LANGS},
        srt={lang: f"subs_{lang}.srt" for lang in LANGS},
        per_lang_video={},
    )
    text = render_upload_guide(episode, files)
    assert "--no-per-lang" in text


# --- English-only episodes: hook chapter, translations, auto-dubbing guide -------


def _en_only(data: dict[str, Any], *, translations: tuple[str, ...] = ()) -> dict[str, Any]:
    def en(loc: dict[str, Any]) -> dict[str, Any]:
        return {"en": loc["en"]}

    out = dict(data)
    for key in ("intro", "outro"):
        out[key] = en(data[key])
    out["title"] = {lang: v for lang, v in data["title"].items()
                    if lang == "en" or lang in translations}
    out["description"] = {lang: v for lang, v in data["description"].items()
                          if lang == "en" or lang in translations}
    out["tags"] = {"en": data["tags"]["en"]}
    out["items"] = [{**raw, "text": en(raw["text"]), "headline": en(raw["headline"])}
                    for raw in data["items"]]
    out["hook"] = {"en": "Cold open."}
    return out


@pytest.fixture
def en_episode(episode_dict: dict[str, Any], write_episode: Callable[[Any], Path]) -> Episode:
    return load_episode(write_episode(_en_only(episode_dict, translations=("es", "tr"))))


HOOK_KEYS = ["hook", *KEYS]


def test_hook_merged_into_intro_chapter(en_episode: Episode) -> None:
    durations = dict(zip(HOOK_KEYS, [8.0, 9.0, *[30.0] * 10, 18.0], strict=True))
    chapters = compute_chapters(en_episode, durations)
    assert chapters[0] == Chapter(0, "Intro")
    assert chapters[1] == Chapter(17, "#10 Headline 10 (en)")  # hook 8 s + intro 9 s
    assert sum(1 for c in chapters if c.label == "Intro") == 1
    assert chapters[-1] == Chapter(317, "Outro")


def test_hook_alone_long_enough_still_one_intro_chapter(en_episode: Episode) -> None:
    durations = dict(zip(HOOK_KEYS, [12.0, 12.0, *[30.0] * 10, 20.0], strict=True))
    labels = [c.label for c in compute_chapters(en_episode, durations)]
    assert labels[:2] == ["Intro", "#10 Headline 10 (en)"]


def test_translations_title_and_description_only(en_episode: Episode, tmp_path: Path) -> None:
    durations = dict(zip(HOOK_KEYS, [8.0, 9.0, *[30.0] * 10, 18.0], strict=True))
    paths = write_translations(en_episode, tmp_path, durations=durations, credits=CREDITS)
    assert sorted(paths) == ["es", "tr"]
    text = paths["tr"].read_text(encoding="utf-8")
    assert paths["tr"].name == "translations_tr.txt"
    assert text.startswith("=== TITLE ===\nTitle (tr)\n\n=== DESCRIPTION ===\nDescription (tr)")
    assert "=== TAGS ===" not in text
    assert "⏱️ Bölümler:\n0:00 Giriş\n0:17 #10 Headline 10 (en)" in text  # EN headline fallback
    assert "Görsel kaynakları:" in text
    assert "#Facts" in text  # hashtags from the English tags
    assert render_translation(en_episode, "es").startswith("=== TITLE ===\nTitle (es)")


def test_translations_use_translated_headlines(
    episode: Episode, tmp_path: Path
) -> None:
    paths = write_translations(episode, tmp_path, durations=durs(*[20.0] * 12))
    assert sorted(paths) == ["es", "pt", "tr"]
    assert "#10 Headline 10 (pt)" in paths["pt"].read_text(encoding="utf-8")


def test_write_metadata_rejects_language_without_title(
    en_episode: Episode, tmp_path: Path
) -> None:
    with pytest.raises(MetadataError, match="pt"):
        write_metadata(en_episode, tmp_path / "out", langs=["en", "pt"])
    assert not (tmp_path / "out").exists()


def _en_files(**extra: Any) -> UploadFiles:
    base: dict[str, Any] = dict(
        main_video="omnifacts_test001_main.mp4",
        thumbnail="thumbnail_en.png",
        metadata={"en": "metadata_en.txt"},
        audio={"en": "audio_en.m4a"},
        srt={"en": "subs_en.srt"},
        per_lang_video={},
        translations={"es": "translations_es.txt", "tr": "translations_tr.txt"},
        burned_captions=True,
    )
    base.update(extra)
    return UploadFiles(**base)


def test_upload_guide_english_only_auto_dubbing(en_episode: Episode) -> None:
    text = render_upload_guide(en_episode, _en_files())
    for name in ("omnifacts_test001_main.mp4", "metadata_en.txt", "translations_es.txt",
                 "subs_en.srt", "thumbnail_en.png"):
        assert f"`{name}`" in text, name
    order = ["Videoyu yükle", "Otomatik dublajı", "Dublajları yayınlamadan önce dinle",
             "Başlık ve açıklama çevirileri", "İngilizce altyazıyı yükle", "Küçük resim",
             "Bitiş ekranı", "Herkese açık"]
    positions = [text.index(step) for step in order]
    assert positions == sorted(positions)
    assert "İspanyolca, Portekizce" in text
    # Turkish is not targeted on this channel: no TR translation step, TR dubbing off
    assert "`translations_tr.txt` kullanılmaz" in text
    assert "   - Türkçe: `translations_tr.txt`" not in text
    assert "Türkçe kapalı kalsın" in text
    assert "20 saniye" in text
    assert "gömülü" in text  # burned-in captions mentioned
    assert "audio_en.m4a" not in text and "Yöntem B" not in text
    steps = re.findall(r"^(\d+)\. ", text, re.M)
    assert steps == [str(i) for i in range(1, len(steps) + 1)]


def test_upload_guide_subtitle_step_default(en_episode: Episode) -> None:
    """Default build (nothing burned in): UPLOAD.md says how to add subs_en.srt as the
    English subtitle track in YouTube Studio > Subtitles, and why."""
    text = render_upload_guide(en_episode, _en_files(burned_captions=False))
    step = next(line for line in text.splitlines() if "İngilizce altyazıyı yükle" in line)
    for fragment in ("YouTube Studio", "*Altyazılar*", "*İngilizce*", "*Dosya yükle*",
                     "*Zamanlamalı*", "`subs_en.srt`", "*Yayınla*", "*CC*",
                     "*Otomatik çevir*"):
        assert fragment in step, fragment
    assert "gömülü" not in text and "--captions" not in text


def test_upload_guide_english_only_without_translations(en_episode: Episode) -> None:
    text = render_upload_guide(en_episode, _en_files(translations={}, burned_captions=False))
    assert "çevirileri" not in text
    assert "gömülü" not in text


def test_upload_guide_api_section(en_episode: Episode) -> None:
    """UPLOAD.md explains ``python -m omnifacts upload`` and what stays manual."""
    text = render_upload_guide(en_episode, _en_files(burned_captions=False))
    api = text[text.index("## API ile yükleme"):]
    assert text.index("Herkese açık") < text.index("## API ile yükleme")
    for fragment in ("python -m omnifacts upload out/test001 --dry-run",
                     "client_secret.json", "`omnifacts_test001_main.mp4`", "`subs_en.srt`",
                     "`thumbnail_en.png`", "upload_result.json", "--force",
                     "@OmniFacts_1907", "İspanyolca, Portekizce", "Türkçe kapalı kalsın",
                     "gizli (private) kilitlenir", "--resume", "youtube.com/verify"):
        assert fragment in api, fragment
