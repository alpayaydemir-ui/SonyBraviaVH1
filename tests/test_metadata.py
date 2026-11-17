from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from omnifacts.episode import DESCRIPTION_MAX, LANGS, Episode, load_episode
from omnifacts.metadata import (
    Chapter,
    MetadataError,
    UploadFiles,
    build_description,
    compute_chapters,
    format_timestamp,
    make_hashtags,
    render_upload_guide,
    write_metadata,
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
    extra = len(build_description(ep, "en", d)) - len(ep.description["en"])

    episode_dict["description"]["en"] = "x" * (DESCRIPTION_MAX - extra)
    ep = load_episode(write_episode(episode_dict))
    assert len(build_description(ep, "en", d)) == DESCRIPTION_MAX

    episode_dict["description"]["en"] = "x" * (DESCRIPTION_MAX - extra + 1)
    ep = load_episode(write_episode(episode_dict))
    with pytest.raises(MetadataError, match=r"too long .*5001 > 5000"):
        build_description(ep, "en", d)


def test_description_rejects_angle_brackets(
    episode_dict: dict[str, Any], write_episode: Callable[[Any], Path]
) -> None:
    episode_dict["items"][0]["headline"]["en"] = "a <b> c"
    ep = load_episode(write_episode(episode_dict))
    with pytest.raises(MetadataError, match="not allowed"):
        build_description(ep, "en", durs(*[20.0] * 12))


# --- files -----------------------------------------------------------------


def test_write_metadata(episode: Episode, tmp_path: Path) -> None:
    paths = write_metadata(episode, tmp_path / "out", durations=durs(*[20.0] * 12))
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
        write_metadata(ep, out, durations=durs(*[20.0] * 12))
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
