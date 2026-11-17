"""Cards, thumbnail and (real ffmpeg) video render."""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from omnifacts.episode import Episode, load_episode
from omnifacts.render import FPS, RenderError, plan_frames, render_video, run_ffmpeg
from omnifacts.visuals import (
    HEIGHT,
    THUMB_MAX_BYTES,
    WIDTH,
    fit_text,
    make_thumbnail,
    render_cards,
    source_domain,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
EP001_DIR = REPO_ROOT / "episodes" / "ep001"

needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg/ffprobe not installed",
)


@pytest.fixture(scope="module")
def ep001() -> Episode:
    return load_episode(EP001_DIR)


def _probe(path: Path) -> dict[str, Any]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
         "-show_entries",
         "stream=codec_name,width,height,pix_fmt,r_frame_rate,nb_read_frames"
         ":format=duration",
         "-of", "json", str(path)],
        check=True, capture_output=True, text=True,
    ).stdout
    data: dict[str, Any] = json.loads(out)
    return data


# --- cards ------------------------------------------------------------------------


def test_render_cards(ep001: Episode, tmp_path: Path) -> None:
    cards = render_cards(ep001, tmp_path)
    keys = [s.key for s in ep001.segments()]
    assert list(cards) == keys and len(cards) == 12
    for key, path in cards.items():
        assert path == tmp_path / "cards" / f"{key}.png"
        with Image.open(path) as img:
            assert img.size == (WIDTH, HEIGHT)
            assert img.mode == "RGB"


def test_long_headline_is_wrapped_and_fits(
    episode_dict: dict[str, Any], write_episode: Callable[[Any], Path], tmp_path: Path
) -> None:
    long = "W" * 60  # HEADLINE_MAX characters, no spaces: worst case
    episode_dict["items"][0]["headline"]["en"] = long
    episode_dict["title"]["en"] = "Supercalifragilistic " * 4 + "x" * 16
    episode = load_episode(write_episode(episode_dict))
    cards = render_cards(episode, tmp_path / "out")
    assert len(cards) == 12
    make_thumbnail(episode, tmp_path / "out")


def test_fit_text_shrinks_and_respects_box() -> None:
    short = fit_text("Hi", 1000, 400, max_size=120, min_size=40, max_lines=3)
    assert short.font.size == 120 and short.lines == ["Hi"]
    text = "Earth's Largest Waterfall Is Hidden Deep Underwater Near Iceland"
    block = fit_text(text, 900, 300, max_size=120, min_size=40, max_lines=3)
    assert block.font.size < 120
    assert len(block.lines) <= 3
    assert block.width <= 900 and block.height <= 300
    assert " ".join(block.lines) == text  # nothing lost or truncated


def test_fit_text_truncates_when_impossible() -> None:
    block = fit_text("word " * 200, 400, 120, max_size=60, min_size=40, max_lines=2)
    assert len(block.lines) <= 2
    assert block.lines[-1].endswith("…")
    assert block.width <= 400


def test_source_domain() -> None:
    assert source_domain("https://www.fisheries.noaa.gov/species/x") == "fisheries.noaa.gov"
    assert source_domain("https://oceanservice.noaa.gov/facts/a.html") == "oceanservice.noaa.gov"


@pytest.mark.parametrize("lang", ["en", "tr"])
def test_thumbnail(ep001: Episode, tmp_path: Path, lang: str) -> None:
    path = make_thumbnail(ep001, tmp_path, lang=lang)
    assert path == tmp_path / f"thumbnail_{lang}.png"
    assert path.stat().st_size < THUMB_MAX_BYTES
    with Image.open(path) as img:
        assert img.size == (1280, 720)


def test_thumbnail_unknown_lang(ep001: Episode, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unknown language"):
        make_thumbnail(ep001, tmp_path, lang="de")


# --- frame plan -----------------------------------------------------------------------


def test_plan_frames_keeps_segment_starts_on_grid() -> None:
    keys = ["a", "b", "c", "d"]
    durations = {"a": 1.234, "b": 0.5, "c": 2.017, "d": 0.11}
    plan = plan_frames(keys, durations)
    elapsed = 0.0
    for seg in plan:
        assert abs(seg.start - elapsed * FPS) <= 0.5 + 1e-9  # within half a frame
        elapsed += durations[seg.key]
    total = plan[-1].start + plan[-1].frames
    assert total == round(sum(durations.values()) * FPS)
    assert [s.fade_out for s in plan] == [9, 9, 3, 0]  # 0.3 s, capped by next segment


@pytest.mark.parametrize(
    ("durations", "message"),
    [
        ({"a": 1.0}, "missing"),
        ({"a": 1.0, "b": 1.0, "x": 1.0}, "extra"),
        ({"a": 1.0, "b": 0.0}, "positive"),
        ({"a": 1.0, "b": float("nan")}, "positive"),
        ({"a": 1.0, "b": 0.001}, "shorter than one frame"),
    ],
)
def test_plan_frames_rejects_bad_durations(durations: dict[str, float], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        plan_frames(["a", "b"], durations)


# --- real ffmpeg render -------------------------------------------------------------------


# One real render shared by the video tests (keeps the suite fast).
_DURATIONS_SPECIAL = {"intro": 0.77, "item05": 0.73}  # off-grid: item10 starts at frame 23


@pytest.fixture(scope="module")
def rendered(ep001: Episode, tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, float]]:
    out_dir = tmp_path_factory.mktemp("video")
    durations = {s.key: 0.5 for s in ep001.segments()}
    durations.update(_DURATIONS_SPECIAL)
    return render_video(ep001, durations, out_dir), durations


@needs_ffmpeg
def test_render_video(rendered: tuple[Path, dict[str, float]]) -> None:
    path, durations = rendered
    assert path.name == "video_silent.mp4"
    assert (path.parent / "cards" / "outro.png").exists()
    assert not list(path.parent.glob(".render-*"))  # temp files cleaned up

    info = _probe(path)
    stream = info["streams"][0]
    assert stream["codec_name"] == "h264"
    assert stream["pix_fmt"] == "yuv420p"
    assert (stream["width"], stream["height"]) == (1920, 1080)
    assert stream["r_frame_rate"] == "30/1"
    expected = sum(durations.values())
    assert int(stream["nb_read_frames"]) == round(expected * FPS)
    assert abs(float(info["format"]["duration"]) - expected) <= 0.1


@needs_ffmpeg
def test_transition_starts_at_segment_start(rendered: tuple[Path, dict[str, float]]) -> None:
    """The intro -> item10 cross-fade must begin within one frame of item10's start."""
    path, durations = rendered
    start = round(durations["intro"] * FPS)
    first, last = start - 3, start + 10  # the fade lasts 9 frames
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-f", "lavfi",
         f"movie={path},select='between(n\\,{first}\\,{last})',signalstats",
         "-show_entries", "frame_tags=lavfi.signalstats.YAVG", "-of", "csv=p=0"],
        check=True, capture_output=True, text=True,
    ).stdout.split()
    luma = [float(v.strip(",")) for v in out]  # mean luma per frame
    assert len(luma) == last - first + 1
    before, after = luma[0], luma[-1]
    assert abs(after - before) > 1.0  # the two cards differ visibly
    progress = [(v - before) / (after - before) for v in luma]
    changed = next(first + i for i, p in enumerate(progress) if p > 0.05)
    assert abs(changed - start) <= 1, (start, [round(p, 2) for p in progress])


def test_run_ffmpeg_reports_stderr(tmp_path: Path) -> None:
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed")
    with pytest.raises(RenderError, match=r"(?s)exit code \d+\):\n.*does-not-exist"):
        run_ffmpeg(["-i", str(tmp_path / "does-not-exist.png"), "-f", "null", "-"])
