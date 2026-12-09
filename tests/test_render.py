"""Cards, thumbnail and (real ffmpeg) video render."""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest
from PIL import Image, ImageChops, ImageStat

from omnifacts.assets import ImageAsset
from omnifacts.captions import build_ass
from omnifacts.episode import Episode, load_episode
from omnifacts.render import (
    FPS,
    INTRO_HOLD,
    SHOT_MAX,
    TITLE_FADE,
    TITLE_HOLD,
    OverlayFrames,
    RenderError,
    chunk_job,
    overlay_animation,
    plan_frames,
    plan_shots,
    pop_scale,
    render_video,
    run_ffmpeg,
    shot_count,
    title_hold_for,
)
from omnifacts.styles import get_style
from omnifacts.visuals import (
    DEFAULT_STYLE,
    HEIGHT,
    THUMB_MAX_BYTES,
    WIDTH,
    fit_text,
    grade_photo,
    make_thumbnail,
    load_photo,
    render_cards,
    source_domain,
    thumbnail_asset,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
EP001_DIR = REPO_ROOT / "tests" / "fixtures" / "ep001"  # legacy multi-language fixture
PHOTO = REPO_ROOT / "tests" / "fixtures" / "assets" / "photo.jpg"  # 1600x1000, not 16:9


def _asset(provider: str = "wikimedia", author: str = "Jane Doe",
           license: str = "CC BY 4.0") -> ImageAsset:
    return ImageAsset(PHOTO, "Test photo", author, license,
                      "https://commons.wikimedia.org/wiki/File:Test.jpg", provider)  # type: ignore[arg-type]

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


def test_render_cards_with_images(ep001: Episode, tmp_path: Path) -> None:
    images = {"intro": _asset("nasa", "NASA", "Public Domain"), "item10": _asset()}
    plain = render_cards(ep001, tmp_path / "plain")
    photo = render_cards(ep001, tmp_path / "photo", images=images)
    assert list(photo) == list(plain)
    for key in photo:
        with Image.open(photo[key]) as a, Image.open(plain[key]) as b:
            assert a.size == (WIDTH, HEIGHT) and a.mode == "RGB"
            same = a.tobytes() == b.tobytes()
        assert same == (key not in images), key  # only segments with an image change
    with Image.open(photo["item10"]) as card:
        # the photo shows through in the middle (no headline there any more) ...
        mid = card.crop((200, 280, 1700, 760)).convert("L").getextrema()
        assert mid[1] - mid[0] > 20
        # ... untouched: the middle band is exactly the graded photo (no box, no veil)
        graded = grade_photo(load_photo(PHOTO, (WIDTH, HEIGHT)), get_style(DEFAULT_STYLE))
        diff = ImageChops.difference(card.crop((0, 280, WIDTH, 760)),
                                     graded.crop((0, 280, WIDTH, 760)))
        assert max(hi for _lo, hi in diff.getextrema()) <= 2


def test_load_photo_crops_to_16_9() -> None:
    img = load_photo(PHOTO, (WIDTH, HEIGHT))
    assert img.size == (WIDTH, HEIGHT)


def test_credit_line_formats() -> None:
    assert _asset("nasa", "NASA JSC", "Public Domain").credit_line == "Image: NASA"
    assert _asset().credit_line == "Image: Jane Doe / CC BY 4.0"


def test_thumbnail_asset_priority() -> None:
    a, b, c = _asset(author="A"), _asset(author="B"), _asset(author="C")
    assert thumbnail_asset({"item05": c, "intro": b, "item01": a}) is a
    assert thumbnail_asset({"item05": c, "intro": b}) is b
    assert thumbnail_asset({"item05": c}) is c
    assert thumbnail_asset({}) is None


def test_thumbnail_with_image(ep001: Episode, tmp_path: Path) -> None:
    plain = make_thumbnail(ep001, tmp_path / "plain")
    path = make_thumbnail(ep001, tmp_path, images={"item01": _asset()})
    assert path.stat().st_size < THUMB_MAX_BYTES
    with Image.open(path) as img, Image.open(plain) as ref:
        assert img.size == (1280, 720)
        assert img.tobytes() != ref.tobytes()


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
    assert [s.fade_out for s in plan] == [12, 12, 3, 0]  # 0.4 s, capped by next segment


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
    # Photo cards on both sides of the checked transition: images must not shift timing.
    images = {"intro": _asset(), "item10": _asset("nasa", "NASA", "Public Domain")}
    return render_video(ep001, durations, out_dir, images=images), durations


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


def _luma(path: Path, first: int, last: int, crop: str = "") -> list[float]:
    """Mean luma of frames ``first..last`` (optionally of a ``crop=w:h:x:y`` region)."""
    region = f",crop={crop}" if crop else ""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-f", "lavfi",
         f"movie={path},select='between(n\\,{first}\\,{last})'{region},signalstats",
         "-show_entries", "frame_tags=lavfi.signalstats.YAVG", "-of", "csv=p=0"],
        check=True, capture_output=True, text=True,
    ).stdout.split()
    return [float(v.strip(",")) for v in out]


def _first_change(luma: Sequence[float], first: int) -> int:
    """First frame that differs from frame ``first`` (solid backgrounds: no motion noise)."""
    before, after = luma[0], luma[-1]
    assert abs(after - before) > 20  # dark and bright backgrounds
    return next(first + i for i, v in enumerate(luma) if abs(v - before) > 0.3)


# --- new API: moving backgrounds, overlays, captions ---------------------------------------


def _solid(path: Path, color: tuple[int, int, int]) -> Path:
    Image.new("RGB", (WIDTH, HEIGHT), color).save(path)
    return path


@pytest.fixture(scope="module")
def layered(ep001: Episode, tmp_path_factory: pytest.TempPathFactory
            ) -> tuple[Path, dict[str, float], list[str]]:
    """Real render with solid dark/bright backgrounds alternating per segment,
    an overlay on item10 and captions."""
    tmp = tmp_path_factory.mktemp("layered")
    keys = [s.key for s in ep001.segments()]
    durations = {k: 0.5 for k in keys}
    durations.update({"intro": 0.77, "item10": 1.13, "item09": 0.61})
    dark, bright = _solid(tmp / "dark.png", (20, 20, 30)), _solid(tmp / "bright.png",
                                                                   (230, 230, 220))
    backgrounds = {k: [dark if i % 2 == 0 else bright] for i, k in enumerate(keys)}
    ov = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    ov.paste((255, 140, 26, 255), (100, 100, 500, 300))
    ov.save(tmp / "item10.png")
    srt = tmp / "subs.srt"
    srt.write_text("1\n00:00:00,200 --> 00:00:01,500\nHello there, space fans!\n",
                   encoding="utf-8")
    ass = build_ass(srt, tmp / "subs.ass")
    out = render_video(ep001, durations, tmp / "out", backgrounds=backgrounds,
                       overlays={"item10": tmp / "item10.png"}, captions=ass)
    return out, durations, keys


@needs_ffmpeg
def test_layered_render_length_and_format(
        layered: tuple[Path, dict[str, float], list[str]]) -> None:
    path, durations, _ = layered
    info = _probe(path)
    stream = info["streams"][0]
    assert (stream["width"], stream["height"], stream["pix_fmt"]) == (1920, 1080, "yuv420p")
    assert int(stream["nb_read_frames"]) == round(sum(durations.values()) * FPS)
    assert not list(path.parent.glob(".render-*"))


@needs_ffmpeg
@pytest.mark.parametrize("boundary", [1, 2, 3])
def test_layered_segment_starts_in_sync(
        layered: tuple[Path, dict[str, float], list[str]], boundary: int) -> None:
    """The transition into segment ``boundary`` starts within one frame of its start
    (measured on the middle band: no overlay, captions or progress bar there)."""
    path, durations, keys = layered
    start = round(sum(durations[k] for k in keys[:boundary]) * FPS)
    first, last = start - 3, start + 12
    luma = _luma(path, first, last, crop="1920:400:0:340")
    assert len(luma) == last - first + 1
    assert abs(_first_change(luma, first) - start) <= 1


@needs_ffmpeg
def test_layered_overlay_and_progress_bar(
        layered: tuple[Path, dict[str, float], list[str]]) -> None:
    path, durations, _ = layered
    start = round(durations["intro"] * FPS)
    end = start + round(durations["item10"] * FPS)
    # overlay box (orange) is in place after its entrance and gone after the fade-out
    box = _luma(path, start + 15, start + 15, crop="200:100:200:150")[0]
    gone = _luma(path, end + 2, end + 2, crop="200:100:200:150")[0]
    assert abs(box - gone) > 30
    # the progress bar grows: its left part is lit early, its right part only at the end
    # (both frames on a bright background: item10 and the outro)
    total = round(sum(durations.values()) * FPS)
    bar_right_early = _luma(path, start + 20, start + 20, crop="200:6:1700:1073")[0]
    bar_right_late = _luma(path, total - 1, total - 1, crop="200:6:1700:1073")[0]
    assert abs(bar_right_late - bar_right_early) > 20


def test_run_ffmpeg_reports_stderr(tmp_path: Path) -> None:
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed")
    with pytest.raises(RenderError, match=r"(?s)exit code \d+\):\n.*does-not-exist"):
        run_ffmpeg(["-i", str(tmp_path / "does-not-exist.png"), "-f", "null", "-"])


# --- shot planning (pure) ---------------------------------------------------------------


def test_shot_count() -> None:
    assert shot_count(45 * FPS, 4) == 5  # 4 images, but no shot may exceed 10 s
    assert shot_count(30 * FPS, 4) == 4
    assert shot_count(8 * FPS, 4) == 2  # shots stay >= 3 s
    assert shot_count(45 * FPS, 1) == 5  # one image: repeated with other motions
    assert shot_count(2 * FPS, 4) == 1
    assert shot_count(10 * FPS, 1) == 1


def test_plan_shots_spreads_images_and_motions() -> None:
    keys = ["intro", "item10", "item09"]
    durations = {"intro": 12.0, "item10": 45.0, "item09": 31.0}
    plan = plan_frames(keys, durations)
    backgrounds = {"intro": [Path("i0.jpg"), Path("i1.jpg")],
                   "item10": [Path(f"a{i}.jpg") for i in range(4)],
                   "item09": [Path("b0.jpg")]}
    shots = plan_shots(plan, backgrounds)
    flat = [s for row in shots for s in row]
    for seg, row in zip(plan, shots):
        # shots tile the segment exactly; the first starts on the segment start
        assert row[0].start == seg.start
        assert sum(s.frames for s in row) == seg.frames
        for a, b in zip(row, row[1:]):
            assert a.start + a.frames == b.start
        assert all(s.frames <= SHOT_MAX * FPS for s in row)
    # >= 3 visual changes per long segment with enough images, every image used
    item10 = shots[1]
    assert len(item10) == 5 and len({s.image for s in item10}) == 4
    assert [s.image.name for s in item10] == ["a0.jpg", "a1.jpg", "a2.jpg", "a3.jpg", "a0.jpg"]
    assert len(shots[2]) == 4 and {s.image for s in shots[2]} == {Path("b0.jpg")}
    # neighbouring shots never share a motion; tails = transition, capped by the next shot
    for a, b in zip(flat, flat[1:]):
        assert a.motion != b.motion
        assert a.tail == min(round(0.4 * FPS), b.frames)
    assert flat[-1].tail == 0
    # transitions: none at the very start, a whip into each new segment, fades inside
    assert flat[0].transition == ""
    assert [row[0].transition for row in shots[1:]] == ["smoothleft", "smoothleft"]
    assert {s.transition for row in shots for s in row[1:]} == {"fade"}


@pytest.mark.parametrize("seconds", [10.5, 17.6, 25.0, 45.0, 90.0])
def test_lone_image_gets_several_framings(seconds: float) -> None:
    """An item with a single photo (the cloud image gate allows it with a warning)
    still changes picture every <= 10 s: the photo is repeated with other Ken Burns
    motions (zoom / pan), so a segment longer than SHOT_MAX shows >= 2 framings."""
    plan = plan_frames(["intro", "item07", "item06"],
                       {"intro": 8.0, "item07": seconds, "item06": 20.0})
    shots = plan_shots(plan, {"intro": [Path("i.jpg")], "item07": [Path("osedax.jpg")],
                              "item06": [Path("x.jpg")]})
    row = shots[1]
    assert len(row) >= 2 and {s.image for s in row} == {Path("osedax.jpg")}
    assert len({s.motion for s in row}) >= 2
    assert all(a.motion != b.motion for a, b in zip(row, row[1:]))
    assert all(s.frames <= SHOT_MAX * FPS for s in row)
    assert {s.transition for s in row[1:]} == {"fade"}


def test_plan_shots_needs_a_background() -> None:
    plan = plan_frames(["a"], {"a": 1.0})
    with pytest.raises(ValueError, match="no background"):
        plan_shots(plan, {"a": []})


def test_chunk_job_layers_in_order() -> None:
    plan = plan_frames(["a", "b"], {"a": 2.0, "b": 25.0})
    shots = plan_shots(plan, {"a": [Path("a.jpg")], "b": [Path("b0.jpg"), Path("b1.jpg")]})
    ov = OverlayFrames("ov/ov_%03d.png", 22, 12, 728)
    job = chunk_job(plan, shots, 1, overlay_frames=ov, captions="captions.ass",
                    fonts_dir="fonts")
    g = job.graph
    # previous segment's tail + this segment's 3 shots + the overlay frames
    assert job.inputs.count("-i") == 5 and job.inputs[-1] == "ov/ov_%03d.png"
    assert g.count("perspective=") == 4
    assert "xfade=transition=smoothleft:duration=0.400000:offset=0.000000" in g
    assert g.count("xfade=transition=fade") == 2
    assert "loop=loop=728:size=1:start=13" in g  # repeats file 12
    # overlay, then progress bar, then captions (top layer)
    assert g.index("overlay=0:0") < g.index("n+1+60") < g.index("subtitles=filename=captions.ass")
    assert ":fontsdir=fonts" in g
    assert g.count("drawbox=x=") == 2  # track + one tick (segment b's start)


# --- overlay animation ---------------------------------------------------------------------


def test_pop_scale() -> None:
    assert pop_scale(0.0) == pytest.approx(0.6)
    assert max(pop_scale(n / FPS) for n in range(13)) == pytest.approx(1.05, abs=0.01)
    assert pop_scale(0.4) == 1.0


def _overlay_layers(tmp_path: Path, parts: bool) -> Path:
    full = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    badge, title = full.copy(), full.copy()
    badge.paste((255, 140, 26, 255), (100, 100, 300, 300))
    title.paste((255, 255, 255, 255), (400, 150, 1200, 250))
    full.alpha_composite(badge)
    full.alpha_composite(title)
    full.paste((200, 200, 200, 255), (100, 900, 400, 950))  # e.g. a source line
    path = tmp_path / "item10.png"
    full.save(path)
    if parts:
        badge.save(tmp_path / "item10.badge.png")
        title.save(tmp_path / "item10.title.png")
    return path


@pytest.mark.parametrize("parts", [False, True])
def test_overlay_animation(tmp_path: Path, parts: bool) -> None:
    path = _overlay_layers(tmp_path, parts)
    frames = 90
    anim = overlay_animation(path, tmp_path / "anim", frames)
    files = sorted((tmp_path / "anim").glob("ov_*.png"))
    assert len(files) == anim.count and anim.frames == frames
    n_in = round((0.4 if parts else 0.3) * FPS)
    assert anim.hold == n_in and anim.count == n_in + 1 + 9
    with Image.open(path) as im:
        full = im.convert("RGBA")
    with Image.open(files[anim.hold]) as im:
        assert im.convert("RGBA").tobytes() == full.tobytes()  # held frame = the layer
    with Image.open(files[0]) as first:
        first_a = first.convert("RGBA").getchannel("A")
    with Image.open(files[-1]) as last:
        assert last.convert("RGBA").getchannel("A").getbbox() is None  # faded out
    # title enters from the left: at frame 0 its final spot is still (mostly) empty
    assert first_a.crop((1100, 150, 1200, 250)).point(lambda v: 255 if v == 255 else 0
                                                       ).getbbox() is None
    if parts:
        # the badge pops: frame 0 invisible, then small (from 0.6) around its final centre
        assert first_a.crop((0, 0, 380, 400)).getbbox() is None
        with Image.open(files[1]) as second:
            rgba = second.convert("RGBA")
        # orange badge pixels only (the white title is sliding through the same area)
        orange = ImageChops.multiply(rgba.getchannel("A").point(lambda v: 255 if v else 0),
                                     rgba.getchannel("B").point(lambda v: 255 if v < 128 else 0))
        bbox = orange.getbbox()
        assert bbox is not None and 110 < bbox[0] < 150 and 110 < bbox[1] < 150
        assert (bbox[0] + bbox[2]) / 2 == pytest.approx(200, abs=2)


def test_overlay_animation_short_segment(tmp_path: Path) -> None:
    anim = overlay_animation(_overlay_layers(tmp_path, True), tmp_path / "a", 7)
    assert anim.frames == 7 and anim.count <= 7


# --- titles leave early: lower third -> #N corner tag ------------------------------------


def _lower_third_layers(tmp_path: Path, key: str = "item10") -> Path:
    """Full layer with a white badge + title (bottom left), and a white corner tag."""
    full = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    badge, title, corner = full.copy(), full.copy(), full.copy()
    badge.paste((255, 255, 255, 255), (80, 860, 210, 990))
    title.paste((255, 255, 255, 255), (240, 870, 1000, 980))
    corner.paste((255, 255, 255, 255), (80, 150, 200, 200))
    full.alpha_composite(badge)
    full.alpha_composite(title)
    full.paste((200, 200, 200, 255), (80, 56, 300, 110))  # brand chip: stays
    path = tmp_path / f"{key}.png"
    full.save(path)
    badge.save(tmp_path / f"{key}.badge.png")
    title.save(tmp_path / f"{key}.title.png")
    corner.save(tmp_path / f"{key}.corner.png")
    return path


def test_title_hold_constants() -> None:
    assert TITLE_HOLD == 3.5 and INTRO_HOLD == 4.0
    assert title_hold_for("item") == TITLE_HOLD and title_hold_for("intro") == INTRO_HOLD
    assert title_hold_for("outro") is None and title_hold_for("hook") is None


def test_overlay_animation_title_leaves_corner_stays(tmp_path: Path) -> None:
    frames = 8 * FPS
    anim = overlay_animation(_lower_third_layers(tmp_path), tmp_path / "anim", frames,
                             title_hold=TITLE_HOLD)
    seq = anim.sequence()
    assert len(seq) == anim.frames == frames
    files = sorted((tmp_path / "anim").glob("ov_*.png"))
    assert len(files) == anim.count

    def alpha_at(n: int, box: tuple[int, int, int, int]) -> int:
        with Image.open(files[seq[n]]) as im:
            return int(im.convert("RGBA").getchannel("A").crop(box).getextrema()[1])

    title, corner, brand = (300, 900, 900, 950), (90, 160, 190, 190), (100, 60, 280, 100)
    last_full = round(TITLE_HOLD * FPS) - 1
    gone = round((TITLE_HOLD + TITLE_FADE) * FPS)
    assert seq[last_full] == anim.hold  # full layer until 3.5 s
    assert alpha_at(round(1.0 * FPS), title) == 255 and alpha_at(round(1.0 * FPS), corner) == 0
    assert alpha_at(last_full, title) == 255 and alpha_at(last_full, corner) == 0
    for n in (gone, round(6 * FPS)):  # after 3.5 s + fade: title gone, #N tag on screen
        assert seq[n] == anim.hold2
        assert alpha_at(n, title) == 0 and alpha_at(n, (90, 870, 200, 980)) == 0
        assert alpha_at(n, corner) == 255 and alpha_at(n, brand) == 255
    mid = round((TITLE_HOLD + TITLE_FADE / 2) * FPS)  # cross-fade
    assert 0 < alpha_at(mid, title) < 255 and 0 < alpha_at(mid, corner) < 255
    assert alpha_at(frames - 1, corner) == 0  # whole layer fades out at the end


def test_overlay_animation_short_segment_keeps_title(tmp_path: Path) -> None:
    frames = round(3.0 * FPS)  # shorter than the hold: old behaviour
    anim = overlay_animation(_lower_third_layers(tmp_path), tmp_path / "a", frames,
                             title_hold=TITLE_HOLD)
    assert anim.hold2 == -1 and anim.repeats2 == 0 and anim.frames == frames


def test_overlay_loop_filters_and_chunk_graph() -> None:
    ov = OverlayFrames("ov/ov_%03d.png", 34, 12, 92, 25, 100)
    assert ov.frames == 226 and len(ov.sequence()) == 226
    seq = ov.sequence()
    assert seq[11] == 11 and seq[12:105] == [12] * 93 and seq[105] == 13 and seq[116] == 24
    assert seq[117:218] == [25] * 101 and seq[218] == 26 and seq[-1] == 33
    # ffmpeg's loop repeats frame start-1: files 12 and (stream frame 117 =) 25
    assert ov.loop_filters() == ("loop=loop=92:size=1:start=13,setpts=N,"
                                 "loop=loop=100:size=1:start=118,setpts=N,")
    plan = plan_frames(["a", "b"], {"a": 2.0, "b": 226 / FPS})
    shots = plan_shots(plan, {"a": [Path("a.jpg")], "b": [Path("b.jpg")]})
    g = chunk_job(plan, shots, 1, overlay_frames=ov).graph
    assert ov.loop_filters() + "trim=end_frame=226" in g
    assert "subtitles=" not in g  # no captions unless asked for


@needs_ffmpeg
def test_render_title_leaves_after_hold(ep001: Episode, tmp_path: Path) -> None:
    """Real render: the item's title is on screen at 1 s, gone at 4.5 s, where the
    #N corner tag is shown instead (luma of those regions over a black photo)."""
    keys = [s.key for s in ep001.segments()]
    durations = {k: 0.2 for k in keys}
    durations["item10"] = 6.0
    black = _solid(tmp_path / "black.png", (0, 0, 0))
    ov = _lower_third_layers(tmp_path)
    out = render_video(ep001, durations, tmp_path / "out",
                       backgrounds={k: [black] for k in keys}, overlays={"item10": ov})
    start = round(sum(durations[k] for k in keys[:keys.index("item10")]) * FPS)

    def luma(t: float, crop: str) -> float:
        n = start + round(t * FPS)
        return _luma(out, n, n, crop=crop)[0]

    title, corner = "600:60:300:900", "100:30:90:160"
    assert luma(1.0, title) > 150 and luma(1.0, corner) < 40
    assert luma(3.3, title) > 150
    assert luma(4.5, title) < 20 and luma(4.5, corner) > 150  # black (TV range): no ghost
    assert luma(5.5, title) < 20 and luma(5.5, corner) > 150


@needs_ffmpeg
def test_loop_filters_repeat_the_intended_files(tmp_path: Path) -> None:
    """Real ffmpeg: the expanded overlay stream equals ``OverlayFrames.sequence()``."""
    for i in range(30):
        Image.new("RGBA", (16, 16), (i * 8, 0, 0, 255)).save(tmp_path / f"f_{i:03d}.png")
    ov = OverlayFrames(str(tmp_path / "f_%03d.png"), 30, 3, 5, 12, 4)
    graph = (f"[0:v]format=rgba,settb=1/{FPS},setpts=N,{ov.loop_filters()}"
             f"trim=end_frame={ov.frames}[o]")
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-framerate", str(FPS), "-start_number", "0", "-i",
         ov.pattern, "-filter_complex", graph, "-map", "[o]", "-fps_mode", "passthrough",
         "-f", "rawvideo", "-pix_fmt", "rgba", "-"], check=True, capture_output=True).stdout
    shown = [raw[n * 1024] // 8 for n in range(len(raw) // 1024)]
    assert shown == ov.sequence()
