"""Styles, overlays, vivid backgrounds and the styled thumbnail (no network)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageStat

from omnifacts.assets import ImageAsset
from omnifacts.episode import Episode, Segment, load_episode
from omnifacts.styles import DEFAULT_STYLE, FONTS_DIR, STYLES, Style, get_style, style_for_topic
from omnifacts.visuals import (
    HEIGHT,
    INTRO_TITLE_MAX,
    LOWER_THIRD,
    LOWER_THIRD_W,
    TITLE_MAX_LINES,
    TITLE_MAX_SIZE,
    WIDTH,
    backdrop,
    contrast_ratio,
    grade_photo,
    hook_images,
    load_photo,
    lower_third_fit,
    make_thumbnail,
    overlay_image,
    overlay_parts,
    photo_background,
    render_backgrounds,
    render_overlays,
    style_text_pairs,
    thumbnail_words,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
EP001_DIR = REPO_ROOT / "tests" / "fixtures" / "ep001"  # legacy multi-language fixture
EP002_DIR = REPO_ROOT / "episodes" / "ep002"  # has a cold-open hook
PHOTO = REPO_ROOT / "tests" / "fixtures" / "assets" / "photo.jpg"


def _asset(provider: str = "nasa", author: str = "NASA", license: str = "Public Domain",
           path: Path = PHOTO) -> ImageAsset:
    return ImageAsset(path, "Test photo", author, license,
                      "https://images.nasa.gov/details/test", provider)  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def ep001() -> Episode:
    return load_episode(EP001_DIR)


def _seg(ep: Episode, kind: str) -> Segment:
    return next(s for s in ep.segments() if s.kind == kind)


_M = 80  # overlay margin (visuals._M)
_EFFECT = 60  # glow / shadow / HUD brackets reach this far past a box


def _covered(img: Image.Image) -> float:
    """Share of the frame the layer covers at all (alpha > 0)."""
    return float((np.asarray(img.getchannel("A")) > 0).mean())


def _mean_luma(img: Image.Image) -> float:
    return float(ImageStat.Stat(img.convert("L")).mean[0])


# --- styles ---------------------------------------------------------------------------


def test_at_least_four_styles_and_default() -> None:
    assert len(STYLES) >= 4
    assert DEFAULT_STYLE in STYLES
    for name, st in STYLES.items():
        assert st.name == name
        assert st.heading.path.is_file(), st.heading
        assert st.body.path.is_file(), st.body
        # every bundled font ships with its licence
        assert (st.heading.path.parent / "OFL.txt").is_file()
        assert (st.body.path.parent / "OFL.txt").is_file()


def test_bundled_fonts_are_ofl() -> None:
    fonts = list(FONTS_DIR.glob("*/*.ttf"))
    assert fonts
    for font in fonts:
        licence = (font.parent / "OFL.txt").read_text(encoding="utf-8")
        assert "SIL Open Font License" in licence, font


def test_get_style_unknown() -> None:
    with pytest.raises(ValueError, match="unknown style"):
        get_style("comic-sans")


@pytest.mark.parametrize("topic, style", [
    ("10 Terrifying Facts About Space", "hud-scifi"),
    ("Deep Ocean Mysteries", "aurora"),
    ("Weird Animal Facts", "neubrutal"),
    ("Strange History Facts", "kinetic-type"),
    ("Quirky Facts", DEFAULT_STYLE),
])
def test_style_for_topic(topic: str, style: str) -> None:
    assert style_for_topic(topic) == style


@pytest.mark.parametrize("name", sorted(STYLES))
def test_text_contrast_at_least_4_5(name: str) -> None:
    st = STYLES[name]
    for role, text, fill, alpha in style_text_pairs(st):
        # semi-transparent backings: worst case over a white and a black photo
        for under in ((255, 255, 255), (0, 0, 0)):
            t = alpha / 255
            eff = tuple(round(f * t + u * (1 - t)) for f, u in zip(fill, under))
            ratio = contrast_ratio(text, eff)  # type: ignore[arg-type]
            assert ratio >= 4.5, (name, role, under, round(ratio, 2))


def test_contrast_ratio_reference_values() -> None:
    assert contrast_ratio((0, 0, 0), (255, 255, 255)) == pytest.approx(21.0)
    assert contrast_ratio((10, 20, 30), (10, 20, 30)) == pytest.approx(1.0)


# --- overlays --------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(STYLES))
def test_overlay_smoke_photo_stays_visible(ep001: Episode, name: str) -> None:
    st = STYLES[name]
    for kind in ("intro", "item", "outro"):
        img = overlay_image(ep001, _seg(ep001, kind), st)
        assert img.size == (WIDTH, HEIGHT) and img.mode == "RGBA"
        alpha = np.asarray(img.getchannel("A"))
        assert alpha.min() == 0  # transparent: no full-frame layer
        assert (alpha > 0).mean() < 0.45, (name, kind)  # photo stays visible
        assert (alpha == 255).any()  # but there is something opaque on it


def _long_item(ep: Episode) -> Segment:
    seg = _seg(ep, "item")
    return Segment(seg.key, "item", seg.rank, {"en": "W" * 20 + " word" * 30}, seg.text)


@pytest.mark.parametrize("name", sorted(STYLES))
def test_item_title_is_a_small_lower_third(ep001: Episode, name: str) -> None:
    """Item headline <= 64 px, <= 2 lines, bottom left in the lower third, <= ~55 %
    of the width; photo >= 75 % uncovered even while the title is on screen."""
    st = STYLES[name]
    ep002 = load_episode(EP002_DIR)
    segs = [s for ep in (ep001, ep002) for s in ep.segments() if s.kind == "item"]
    for seg in [*segs, _long_item(ep001)]:
        assert seg.headline is not None
        size, lines = lower_third_fit(st, seg.headline["en"])
        assert size <= TITLE_MAX_SIZE == 64 and len(lines) <= TITLE_MAX_LINES == 2
        ep = ep002 if seg in ep002.segments() else ep001
        parts = overlay_parts(ep, seg, st)
        assert _covered(parts["full"]) < 0.25, (name, seg.key)
        for part in ("badge", "title"):  # visible pixels (soft glows ignored)
            box = parts[part].getchannel("A").point(lambda v: 255 if v > 60 else 0).getbbox()
            assert box is not None
            x0, y0, x1, y1 = box
            assert y0 >= HEIGHT * LOWER_THIRD[0] - _EFFECT, (name, seg.key, part, box)
            assert y1 <= HEIGHT - 20, (name, seg.key, part, box)  # above the progress bar
            assert _M - _EFFECT <= x0 < WIDTH * 0.2, (name, seg.key, part, box)  # left
            assert x1 <= _M + LOWER_THIRD_W + _EFFECT, (name, seg.key, part, box)


def test_hud_lower_third_is_small(ep001: Episode) -> None:
    """The hud-scifi headline that used to fill ~70 % of the upper middle."""
    st = STYLES["hud-scifi"]
    seg = _seg(ep001, "item")
    parts = overlay_parts(ep001, seg, st)
    tb = parts["title"].getchannel("A").getbbox()
    bb = parts["badge"].getchannel("A").getbbox()
    assert tb is not None and bb is not None
    assert tb[1] > HEIGHT * 0.6 and bb[1] > HEIGHT * 0.6  # nothing in the middle
    assert tb[2] < WIDTH * 0.62  # (box <= 55 % + glow and brackets)
    assert _covered(parts["full"]) < 0.16


@pytest.mark.parametrize("name", sorted(STYLES))
def test_item_corner_tag(ep001: Episode, name: str) -> None:
    """Small #N tag top left, under the brand, clear of brand and progress pips;
    not part of the full layer (it replaces badge and title later)."""
    st = STYLES[name]
    seg = _seg(ep001, "item")
    parts = overlay_parts(ep001, seg, st)
    corner = parts["corner"]
    cb = corner.getchannel("A").getbbox()
    assert cb is not None
    assert cb[0] < WIDTH * 0.15 and cb[3] < HEIGHT * 0.3  # a corner, small
    assert _covered(corner) < 0.02
    base = np.asarray(parts["full"].getchannel("A"), np.int16)
    ca = np.asarray(corner.getchannel("A"), np.int16)
    # brand chip and progress pips (in the full layer) never sit under the tag's core
    assert base[ca == 255].max(initial=0) < 200, name
    for kind in ("intro", "outro", "hook"):
        other = next((s for s in ep001.segments() if s.kind == kind), None)
        if other is not None:
            assert "corner" not in overlay_parts(ep001, other, st)


def test_intro_title_smaller(ep001: Episode) -> None:
    st = STYLES["hud-scifi"]
    parts = overlay_parts(ep001, _seg(ep001, "intro"), st)
    assert INTRO_TITLE_MAX <= 84
    # tag, title and tagline are all transient (badge / title layers): nothing but
    # the brand stays once the card leaves
    rest = parts["full"].copy()
    alpha = np.asarray(rest.getchannel("A"), np.int16)
    trans = np.maximum(np.asarray(parts["badge"].getchannel("A"), np.int16),
                       np.asarray(parts["title"].getchannel("A"), np.int16))
    leftover = (alpha > 0) & (trans == 0)
    ys, xs = np.nonzero(leftover)
    assert ys.max() < 200  # only the brand chip (top left)


def test_render_overlays_writes_every_segment(ep001: Episode, tmp_path: Path) -> None:
    paths = render_overlays(ep001, tmp_path, style="hud-scifi")
    assert list(paths) == [s.key for s in ep001.segments()]
    for key, path in paths.items():
        assert path == tmp_path / "overlays" / f"{key}.png"
        with Image.open(path) as img:
            assert img.mode == "RGBA" and img.size == (WIDTH, HEIGHT)
        is_item = key.startswith("item")
        assert (tmp_path / "overlays" / f"{key}.corner.png").is_file() == is_item


# --- backgrounds ------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(STYLES))
def test_graded_photo_not_darker(name: str) -> None:
    src = load_photo(PHOTO, (WIDTH, HEIGHT))
    graded = grade_photo(src, STYLES[name])
    assert _mean_luma(graded) >= _mean_luma(src) * 0.95
    # and more colourful
    sat_src = ImageStat.Stat(src.convert("HSV").getchannel("S")).mean[0]
    sat_out = ImageStat.Stat(graded.convert("HSV").getchannel("S")).mean[0]
    assert sat_out >= sat_src


def test_photo_background_brightness_and_credit() -> None:
    st = STYLES[DEFAULT_STYLE]
    src = load_photo(PHOTO, (WIDTH, HEIGHT))
    bg = photo_background(_asset("wikimedia", "Jane Doe", "CC BY 4.0"), st)
    assert bg.size == (WIDTH, HEIGHT) and bg.mode == "RGB"
    assert _mean_luma(bg) >= _mean_luma(src) * 0.95
    # the credit chip changes a small strip bottom right only
    x0, y0, x1, y1 = _credit_bbox(bg, src, st)
    assert x0 > WIDTH * 0.5 and y0 > HEIGHT * 0.7


@pytest.mark.parametrize("name", sorted(STYLES))
def test_generated_backdrop_is_vivid_and_deterministic(name: str) -> None:
    st = STYLES[name]
    a = backdrop(st, (480, 270), seed="item05")
    b = backdrop(st, (480, 270), seed="item05")
    assert a.tobytes() == b.tobytes()
    assert a.mode == "RGB" and a.size == (480, 270)
    assert ImageStat.Stat(a.convert("HSV").getchannel("S")).mean[0] > 90, name
    assert _mean_luma(a) > 60, name  # not a dark, boring frame


def test_render_backgrounds_one_per_image(ep001: Episode, tmp_path: Path) -> None:
    keys = [s.key for s in ep001.segments()]
    images = {keys[1]: [_asset(), _asset("wikimedia", "Jane Doe", "CC BY 4.0")]}
    result = render_backgrounds(images, ep001, tmp_path, style="aurora")
    assert list(result) == keys
    assert len(result[keys[1]]) == 2
    for key, paths in result.items():
        if key != keys[1]:
            assert len(paths) == 1  # generated backdrop
        for path in paths:
            assert path.parent == tmp_path / "backgrounds"
            with Image.open(path) as img:
                assert img.mode == "RGB" and img.size == (WIDTH, HEIGHT)


def _src(asset: ImageAsset, url: str) -> ImageAsset:
    return ImageAsset(asset.path, asset.title, asset.author, asset.license, url,
                      asset.provider)


def test_hook_gets_photo_backgrounds(tmp_path: Path) -> None:
    ep = load_episode(EP002_DIR)
    assert ep.segments()[0].kind == "hook"
    one, two, intro = (_src(_asset(), f"https://images.nasa.gov/details/{n}")
                       for n in ("one", "two", "intro"))
    images = {"item01": [one, two], "item02": [one], "item03": [two], "intro": [intro]}
    # Lead photos of #1, #2 ... then the intro, without repeating a picture.
    assert hook_images(images, ep) == [one, two, intro]
    assert hook_images({"hook": [intro], **images}, ep) == [intro]  # own images win
    assert hook_images({}, ep) == []

    result = render_backgrounds({"item01": [one], "intro": [intro]}, ep, tmp_path,
                                style="hud-scifi")
    assert len(result["hook"]) == 2  # photos, not the generated HUD backdrop
    hook_bg = Image.open(result["hook"][0]).convert("RGB")
    item_bg = Image.open(result["item01"][0]).convert("RGB")
    plain = backdrop(get_style("hud-scifi"), (WIDTH, HEIGHT), seed="hook")
    assert hook_bg.tobytes() == item_bg.tobytes()  # same graded photo + credit
    assert hook_bg.tobytes() != plain.tobytes()


# --- thumbnail ---------------------------------------------------------------------------


@pytest.mark.parametrize("title, lang, words", [
    ("10 Terrifying Facts About Space (Backed by NASA)", "en", "TERRIFYING SPACE FACTS"),
    ("10 Terrifying Space Facts That Will Keep You Up at Night", "en",
     "TERRIFYING SPACE FACTS"),
    ("Weird Ocean Facts You Never Knew", "en", "WEIRD OCEAN FACTS"),
    ("10 datos aterradores del espacio que no conocías", "es", "DATOS ATERRADORES ESPACIO"),
])
def test_thumbnail_words(title: str, lang: str, words: str) -> None:
    assert thumbnail_words(title, lang) == words
    assert len(thumbnail_words(title, lang).split()) <= 4


@pytest.mark.parametrize("name", sorted(STYLES))
def test_thumbnail_per_style(ep001: Episode, tmp_path: Path, name: str) -> None:
    path = make_thumbnail(ep001, tmp_path, images={"item01": [_asset()]}, style=name)
    with Image.open(path) as img:
        assert img.size == (1280, 720)
        # vivid: well saturated on average
        assert ImageStat.Stat(img.convert("HSV").getchannel("S")).mean[0] > 60


def test_overlay_part_files(ep001: Episode, tmp_path: Path) -> None:
    paths = render_overlays(ep001, tmp_path, style="kinetic-type")
    odir = tmp_path / "overlays"
    item = _seg(ep001, "item").key
    assert (odir / f"{item}.badge.png").is_file() and (odir / f"{item}.title.png").is_file()
    assert (odir / "intro.badge.png").is_file() and (odir / "intro.title.png").is_file()
    assert not (odir / "outro.badge.png").exists() and (odir / "outro.title.png").is_file()
    with Image.open(paths[item]) as full, Image.open(odir / f"{item}.badge.png") as badge, \
            Image.open(odir / f"{item}.title.png") as title:
        for part in (badge, title):
            assert part.mode == "RGBA" and part.size == (WIDTH, HEIGHT)
        b = badge.getchannel("A").getbbox()
        t = title.getchannel("A").getbbox()
        assert b is not None and t is not None
        assert b[2] <= t[0] + 40  # badge left of the title
        # each part sits exactly where it is in the full layer
        fa = np.asarray(full.getchannel("A"), np.int16)
        for part in (badge, title):
            pa = np.asarray(part.getchannel("A"), np.int16)
            assert (fa[pa == 255] >= 250).all()


def _credit_bbox(bg: Image.Image, src: Image.Image, st: Style) -> tuple[int, int, int, int]:
    """Bounding box (x0, y0, x1, y1 inclusive) of what the credit chip changed."""
    diff = np.abs(np.asarray(bg, np.int16) - np.asarray(grade_photo(src, st), np.int16)).sum(2)
    ys, xs = np.nonzero(diff > 30)
    assert len(xs) > 0
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def test_credit_inside_motion_safe_area() -> None:
    st = STYLES[DEFAULT_STYLE]
    src = load_photo(PHOTO, (WIDTH, HEIGHT))
    bg = photo_background(_asset("wikimedia", "A Very Long Author Name Here", "CC BY-SA 4.0"), st)
    x0, y0, x1, y1 = _credit_bbox(bg, src, st)
    assert x0 > WIDTH * 0.12 and x1 < WIDTH * 0.88
    assert y0 > HEIGHT * 0.12 and y1 < HEIGHT * 0.88


@pytest.mark.parametrize("name", sorted(STYLES))
def test_credit_clear_of_overlay(ep001: Episode, name: str) -> None:
    st = STYLES[name]
    src = load_photo(PHOTO, (WIDTH, HEIGHT))
    bg = photo_background(_asset("wikimedia", "A Very Long Author Name Here", "CC BY-SA 4.0"), st)
    x0, y0, x1, y1 = _credit_bbox(bg, src, st)
    assert x0 > _M + LOWER_THIRD_W and y0 > HEIGHT * 0.8  # bottom right, beside the lower third
    for seg in [*ep001.segments(), _long_item(ep001)]:
        for img in overlay_parts(ep001, seg, st).values():
            alpha = np.asarray(img.getchannel("A"))
            under = alpha[y0:y1 + 1, x0:x1 + 1]
            assert under.max() == 0, (name, seg.key, int(under.max()))