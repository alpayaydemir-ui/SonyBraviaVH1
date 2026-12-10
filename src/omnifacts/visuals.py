"""Still visuals: overlays, photo backgrounds, segment cards and the thumbnail.

The video is built from two layers per segment (see ``render``):

* ``render_backgrounds`` - colour-graded 1920x1080 photos (one per image) with a
  small credit line (bottom right), or a vivid generated backdrop when a segment
  has no image. Photos are never darkened or desaturated: readability comes
  only from the local boxes and tags on the overlay.
* ``render_overlays`` - a transparent 1920x1080 layer per segment with the rank
  badge, headline, brand and countdown progress. The photo is the star: an
  item's badge + headline is a compact lower third (bottom left, <= 64 px type,
  <= 2 lines, <= ``LOWER_THIRD_W`` wide) that the renderer shows only for the
  first seconds of the segment; a small ``#N`` corner tag (``{key}.corner.png``)
  replaces it (see ``render.overlay_animation``). Overlays cover well under a
  quarter of the frame.

The look is chosen with a style name from ``omnifacts.styles``. ``render_cards``
and ``card_image`` (background + overlay flattened) remain for older callers.

All on-screen text is English (``"en"``); the thumbnail can be rendered per
language.
"""

from __future__ import annotations

import math
import re
import zlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal, TypedDict, Unpack
from urllib.parse import urlparse

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from omnifacts.assets import ImageAsset
from omnifacts.episode import Episode, Segment
from omnifacts.styles import DEFAULT_STYLE, STYLES, FontSpec, Style, get_style, style_for_topic

__all__ = [
    "CAPTION_BAND", "DEFAULT_STYLE", "HEIGHT", "INTRO_TITLE_MAX", "LOWER_THIRD",
    "LOWER_THIRD_W", "STYLES", "THUMB_HEIGHT", "THUMB_MAX_BYTES", "THUMB_WIDTH",
    "TITLE_MAX_LINES", "TITLE_MAX_SIZE", "WIDTH", "TextBlock", "card_image", "contrast_ratio",
    "fit_text", "grade_photo", "hook_images", "load_photo", "lower_third_fit", "make_thumbnail", "overlay_image", "overlay_parts", "render_backgrounds",
    "render_cards", "render_overlays", "segment_images", "source_domain", "style_for_topic", "style_text_pairs",
    "thumbnail_asset", "thumbnail_words",
]

WIDTH, HEIGHT = 1920, 1080
CLIPS_DIR = Path(__file__).resolve().parents[2] / "assets" / "clips"  # item "clip": local:<name>
THUMB_WIDTH, THUMB_HEIGHT = 1280, 720
THUMB_MAX_BYTES = 2 * 1024 * 1024

# Height fractions of the optional burned-in caption band (``build --captions``).
# Captions are off by default (YouTube auto-dubbing); overlays no longer reserve it.
CAPTION_BAND = (0.80, 0.95)

# Item headline: compact lower third, bottom left.
LOWER_THIRD = (0.70, 0.93)  # height fractions the badge + headline group stays inside
LOWER_THIRD_W = round(1920 * 0.55)  # max width of badge + headline group (1080p px)
TITLE_MAX_SIZE = 64  # headline font size limit (1080p px)
TITLE_MIN_SIZE = 44
TITLE_MAX_LINES = 2
INTRO_TITLE_MAX = 84  # intro / hook card title size limit

BRAND = "OmniFacts"
TAGLINE = "Fascinating facts you didn't know!"
SUBSCRIBE = "Subscribe to OmniFacts"
QUESTION = "Which fact surprised you most?"
COMMENTS = "Tell us in the comments!"

WHITE = (255, 255, 255)

RGB = tuple[int, int, int]
Font = ImageFont.FreeTypeFont
ImageMap = Mapping[str, ImageAsset] | Mapping[str, Sequence[ImageAsset]]

# Fallback fonts (used when a style font is missing, and by ``fit_text``).
ASSETS_DIR = Path(__file__).resolve().parents[2] / "assets"
_BOLD_CANDIDATES: tuple[str, ...] = (
    str(ASSETS_DIR / "fonts" / "bold.ttf"),
    str(ASSETS_DIR / "fonts" / "bold.otf"),
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "DejaVuSans-Bold.ttf",
)
_REGULAR_CANDIDATES: tuple[str, ...] = (
    str(ASSETS_DIR / "fonts" / "regular.ttf"),
    str(ASSETS_DIR / "fonts" / "regular.otf"),
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "DejaVuSans.ttf",
    *_BOLD_CANDIDATES,
)

_M = 80  # outer margin of overlay elements (1080p px)
_SS = 2  # overlays are drawn at 2x and reduced: anti-aliased shapes and type


# --- public API --------------------------------------------------------------


def render_overlays(episode: Episode, out_dir: Path, *,
                    style: str = DEFAULT_STYLE) -> dict[str, Path]:
    """Segment key -> ``out_dir/overlays/{key}.png`` (1920x1080 RGBA, transparent).

    Each overlay holds the rank badge, headline, brand and countdown progress
    (no photo). For animation, ``{key}.badge.png`` / ``{key}.title.png`` (same
    size and positions, only the badge / only the title) are written next to it
    when the segment has them, and ``{key}.corner.png`` (the small ``#N`` tag
    that stays once badge and title are gone; not part of ``{key}.png``).
    """
    st = get_style(style)
    odir = Path(out_dir) / "overlays"
    odir.mkdir(parents=True, exist_ok=True)
    result: dict[str, Path] = {}
    for seg in episode.segments():
        path = odir / f"{seg.key}.png"
        parts = overlay_parts(episode, seg, st)
        parts["full"].save(path, compress_level=3)
        for part in ("badge", "title", "corner"):
            part_path = odir / f"{seg.key}.{part}.png"
            if part in parts:
                parts[part].save(part_path, compress_level=3)
            else:
                part_path.unlink(missing_ok=True)  # stale part from an earlier run
        result[seg.key] = path
    return result


def render_backgrounds(images: ImageMap, episode: Episode, out_dir: Path, *,
                       style: str = DEFAULT_STYLE) -> dict[str, list[Path]]:
    """Segment key -> colour-graded 1920x1080 RGB backgrounds, one per image.

    Files go to ``out_dir/backgrounds/{key}_{n:02d}.png``. Each photo carries a
    small credit line (bottom right, inside the pan/zoom-safe area). The cold open
    (``hook``) borrows the countdown's lead photos (see ``hook_images``). A
    segment without images gets one generated backdrop in the style's colours.
    """
    st = get_style(style)
    bdir = Path(out_dir) / "backgrounds"
    bdir.mkdir(parents=True, exist_ok=True)
    result: dict[str, list[Path]] = {}
    for seg in episode.segments():
        assets = segment_images(images, episode, seg)
        paths: list[Path] = []
        if assets:
            for n, asset in enumerate(assets):
                path = bdir / f"{seg.key}_{n:02d}.png"
                photo_background(asset, st).save(path, compress_level=3)
                paths.append(path)
        else:
            path = bdir / f"{seg.key}_00.png"
            backdrop(st, (WIDTH, HEIGHT), seed=seg.key).save(path, compress_level=3)
            paths.append(path)
        clip = item_clip(episode, seg)
        if clip is not None:  # our own 3D clip as the second shot (after the headline)
            paths.insert(min(1, len(paths)), clip)
        result[seg.key] = paths
    return result


def item_clip(episode: Episode, seg: Segment, root: Path = CLIPS_DIR) -> Path | None:
    """The item's own clip (``"clip": "local:<name>"`` -> ``root/<name>.mp4``), if it exists."""
    item = next((it for it in episode.items if seg.kind == "item" and it.rank == seg.rank), None)
    if item is None or not item.clip:
        return None
    path = root / f"{item.clip.removeprefix('local:')}.mp4"
    if not path.is_file():
        print(f"  warning: {item.clip} not found ({path}); item #{item.rank} uses its pictures",
              flush=True)
        return None
    return path


def render_cards(
    episode: Episode, out_dir: Path, *, images: ImageMap | None = None,
    style: str = DEFAULT_STYLE,
) -> dict[str, Path]:
    """Flattened cards (first background + overlay) in ``out_dir/cards/{key}.png``.

    Kept for callers that show one still per segment. Returns segment key ->
    path, in ``episode.segments()`` order.
    """
    cards_dir = Path(out_dir) / "cards"
    cards_dir.mkdir(parents=True, exist_ok=True)
    images = images or {}
    result: dict[str, Path] = {}
    for seg in episode.segments():
        path = cards_dir / f"{seg.key}.png"
        assets = segment_images(images, episode, seg)
        card_image(episode, seg, assets[0] if assets else None, style=style).save(
            path, compress_level=3)
        result[seg.key] = path
    return result


def card_image(episode: Episode, seg: Segment, image: ImageAsset | None = None, *,
               style: str = DEFAULT_STYLE) -> Image.Image:
    """Background and overlay of ``seg`` flattened (RGB, 1920x1080)."""
    st = get_style(style)
    bg = photo_background(image, st) if image is not None else backdrop(
        st, (WIDTH, HEIGHT), seed=seg.key)
    out = bg.convert("RGBA")
    out.alpha_composite(overlay_image(episode, seg, st))
    return out.convert("RGB")


def make_thumbnail(
    episode: Episode,
    out_dir: Path,
    *,
    lang: str = "en",
    images: ImageMap | None = None,
    style: str = DEFAULT_STYLE,
) -> Path:
    """Render ``out_dir/thumbnail_{lang}.png`` (1280x720, < 2 MB).

    Big 3-4 word title (shortened from the episode title), one strong image
    (#1, else the intro, else any) and a bright ring + "TOP 10" badge.
    """
    if lang not in episode.title:
        raise ValueError(f"unknown language {lang!r}; expected one of {sorted(episode.title)}")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"thumbnail_{lang}.png"
    flat = {k: v[0] for k, v in ((k, _as_list(v)) for k, v in (images or {}).items()) if v}
    img = thumbnail_image(thumbnail_words(episode.title[lang], lang), thumbnail_asset(flat),
                          get_style(style), count=len(episode.items) or 10)
    img.save(path, optimize=True)
    if path.stat().st_size >= THUMB_MAX_BYTES:  # pragma: no cover - safety net
        img.quantize(colors=256, dither=Image.Dither.FLOYDSTEINBERG).save(path, optimize=True)
    return path


def thumbnail_asset(images: Mapping[str, ImageAsset]) -> ImageAsset | None:
    """The thumbnail background: #1, else the intro, else the first image."""
    for key in ("item01", "intro"):
        if key in images:
            return images[key]
    return next(iter(images.values()), None)


HOOK_IMAGES = 3  # photos borrowed for the cold open (each shot >= SHOT_MIN in render)


def hook_images(images: ImageMap, episode: Episode) -> list[ImageAsset]:
    """Photos for the cold open: its own images when there are any, otherwise the
    lead image of the #1 item, then of #2, #3 ... and the intro (distinct
    pictures, at most ``HOOK_IMAGES``). The hook is never searched separately:
    it teases the countdown, so the countdown's strongest pictures fit it, and
    their credits are already listed."""
    own = _as_list(images.get("hook"))
    if own:
        return own
    keys = [f"item{it.rank:02d}" for it in sorted(episode.items, key=lambda it: it.rank)]
    out: list[ImageAsset] = []
    for key in [*keys, "intro"]:
        lead = _as_list(images.get(key))[:1]
        if lead and all(lead[0].source_url != a.source_url for a in out):
            out.append(lead[0])
        if len(out) == HOOK_IMAGES:
            break
    return out


def segment_images(images: ImageMap, episode: Episode, seg: Segment) -> list[ImageAsset]:
    """The images shown behind ``seg`` (see ``hook_images`` for the cold open)."""
    if seg.kind == "hook":
        return hook_images(images, episode)
    return _as_list(images.get(seg.key))


def source_domain(url: str) -> str:
    """``https://www.example.org/x`` -> ``example.org``."""
    host = urlparse(url).hostname or ""
    return host[4:] if host.startswith("www.") else host


def _as_list(value: ImageAsset | Sequence[ImageAsset] | None) -> list[ImageAsset]:
    if value is None:
        return []
    if isinstance(value, ImageAsset):
        return [value]
    return list(value)


# --- colour helpers ---------------------------------------------------------------


def _luminance(c: RGB) -> float:
    def ch(v: int) -> float:
        s = v / 255
        return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(c[0]) + 0.7152 * ch(c[1]) + 0.0722 * ch(c[2])


def contrast_ratio(a: RGB, b: RGB) -> float:
    """WCAG contrast ratio of two colours (1..21)."""
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _mix(a: RGB, b: RGB, t: float) -> RGB:
    t = min(1.0, max(0.0, t))
    return (round(a[0] + (b[0] - a[0]) * t), round(a[1] + (b[1] - a[1]) * t),
            round(a[2] + (b[2] - a[2]) * t))


def style_text_pairs(st: Style) -> list[tuple[str, RGB, RGB, int]]:
    """(role, text colour, backing colour, backing alpha) of every text on a backing."""
    return [
        ("headline", st.box_text, st.box_fill, st.box_alpha),
        ("badge", st.badge_text, st.badge_fill, 255),
        ("tag", st.tag_text, st.tag_fill, 255),
        ("brand-omni", WHITE, st.ink, _CHIP_ALPHA),
        ("brand-facts", st.accent, st.ink, _CHIP_ALPHA),
        ("chip", WHITE, st.ink, _CHIP_ALPHA),
    ]


_CHIP_ALPHA = 225


# --- fonts and text layout ----------------------------------------------------


@lru_cache(maxsize=None)
def _font_path(bold: bool) -> str | None:
    for candidate in _BOLD_CANDIDATES if bold else _REGULAR_CANDIDATES:
        try:
            ImageFont.truetype(candidate, 12)
        except OSError:
            continue
        return candidate
    return None


@lru_cache(maxsize=256)
def _font(size: int, bold: bool = True) -> Font:
    path = _font_path(bold)
    if path is None:  # pragma: no cover - no TTF at all on this machine
        raise RuntimeError(
            "no usable font: put a TTF into assets/fonts/ or install DejaVu Sans "
            "(Debian/Ubuntu: apt install fonts-dejavu-core)"
        )
    return ImageFont.truetype(path, size)


@lru_cache(maxsize=512)
def _sfont(spec: FontSpec, size: int) -> Font:
    """A style font at ``size`` px (variable fonts set to the spec's weight)."""
    try:
        font = ImageFont.truetype(str(spec.path), size)
    except OSError:
        return _font(size)
    if spec.weight is not None:
        try:
            font.set_variation_by_axes([spec.weight])
        except (OSError, ValueError):  # pragma: no cover - FreeType without MM support
            pass
    return font


def _greedy_wrap(words: Sequence[str], font: Font, max_width: float) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in words:
        trial = f"{current} {word}" if current else word
        if not current or font.getlength(trial) <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _split_long_word(word: str, font: Font, max_width: float) -> list[str]:
    parts: list[str] = []
    current = ""
    for ch in word:
        if current and font.getlength(current + ch) > max_width:
            parts.append(current)
            current = ch
        else:
            current += ch
    if current:
        parts.append(current)
    return parts


def _wrap(text: str, font: Font, max_width: float) -> list[str]:
    """Word-wrap ``text`` and balance line lengths for the same line count."""
    words: list[str] = []
    for word in text.split():
        if font.getlength(word) > max_width:
            words.extend(_split_long_word(word, font, max_width))
        else:
            words.append(word)
    lines = _greedy_wrap(words, font, max_width)
    if len(lines) < 2:
        return lines
    # Shrink the width while the line count stays the same -> balanced lines.
    lo, hi = max_width * 0.4, max_width
    for _ in range(12):
        mid = (lo + hi) / 2
        if len(_greedy_wrap(words, font, mid)) == len(lines) and all(
            font.getlength(w) <= mid for w in words
        ):
            hi = mid
        else:
            lo = mid
    return _greedy_wrap(words, font, hi)


@dataclass(frozen=True)
class TextBlock:
    font: Font
    lines: list[str]
    line_height: int

    @property
    def height(self) -> int:
        ascent, descent = self.font.getmetrics()
        return (len(self.lines) - 1) * self.line_height + ascent + descent

    @property
    def width(self) -> int:
        return math.ceil(max((self.font.getlength(line) for line in self.lines), default=0))


def fit_text(
    text: str,
    max_width: int,
    max_height: int,
    *,
    max_size: int,
    min_size: int,
    max_lines: int,
    bold: bool = True,
    spacing: float = 1.12,
    spec: FontSpec | None = None,
) -> TextBlock:
    """Largest font size (stepping down) at which ``text`` fits the box.

    ``spec`` selects a style font (default: the bold/regular fallback font).
    If even ``min_size`` does not fit, the text is truncated with an ellipsis.
    """
    size = max_size
    while True:
        font = _font(size, bold) if spec is None else _sfont(spec, size)
        lines = _wrap(text, font, max_width)
        block = TextBlock(font, lines, round(size * spacing))
        if (len(lines) <= max_lines and block.height <= max_height) or size <= min_size:
            break
        size = max(min_size, size - max(2, size // 20))
    if len(lines) > max_lines or block.height > max_height:
        keep = max(1, min(max_lines, (max_height - size) // block.line_height + 1))
        lines = lines[:keep]
        last = lines[-1]
        while last and font.getlength(last + "…") > max_width:
            last = last[:-1].rstrip()
        lines[-1] = last + "…"
        block = TextBlock(font, lines, block.line_height)
    return block


def _fit_lines(text: str, spec: FontSpec, max_w: float, *, max_size: int, min_size: int,
               max_lines: int) -> tuple[int, list[str]]:
    """(size, lines) in 1080p px: largest size whose wrap has <= ``max_lines`` lines."""
    block = fit_text(text, round(max_w * _SS), 10**6, max_size=max_size * _SS,
                     min_size=min_size * _SS, max_lines=max_lines, spec=spec)
    if len(block.lines) > max_lines:  # pragma: no cover - fit_text truncates first
        block = TextBlock(block.font, block.lines[:max_lines], block.line_height)
    return round((block.font.size or min_size * _SS) / _SS), block.lines


# --- drawing at 2x ---------------------------------------------------------------

Point = tuple[float, float]
Box = tuple[float, float, float, float]


class _Paint(TypedDict, total=False):
    alpha: int
    blur: float
    offset: Point


class _Layer:
    """Transparent RGBA layer in 1080p coordinates, drawn at ``_SS``x.

    Every shape is drawn as a coverage mask and composited in its colour, so
    overlapping semi-transparent shapes blend correctly and edges stay clean.
    """

    def __init__(self, size: tuple[int, int]) -> None:
        self.size = size
        self.img = Image.new("RGBA", (size[0] * _SS, size[1] * _SS), (0, 0, 0, 0))

    # -- core
    def _apply(self, draw_fn: Callable[[ImageDraw.ImageDraw], None], color: RGB, *,
               alpha: int = 255, blur: float = 0.0, offset: Point = (0, 0)) -> None:
        mask = Image.new("L", self.img.size, 0)
        draw_fn(ImageDraw.Draw(mask))
        bbox = mask.getbbox()
        if bbox is None:
            return
        pad = math.ceil(blur * _SS * 3)
        x0, y0 = max(0, bbox[0] - pad), max(0, bbox[1] - pad)
        x1, y1 = min(mask.width, bbox[2] + pad), min(mask.height, bbox[3] + pad)
        region = mask.crop((x0, y0, x1, y1))
        if blur:
            region = region.filter(ImageFilter.GaussianBlur(blur * _SS))
        if alpha < 255:
            region = region.point(lambda a: a * alpha // 255)
        tile = Image.new("RGBA", region.size, (*color, 255))
        tile.putalpha(region)
        ox, oy = round(offset[0] * _SS), round(offset[1] * _SS)
        dx, dy = x0 + ox, y0 + oy
        if dx < 0 or dy < 0:  # alpha_composite needs a non-negative destination
            tile = tile.crop((max(0, -dx), max(0, -dy), tile.width, tile.height))
            dx, dy = max(0, dx), max(0, dy)
        self.img.alpha_composite(tile, (dx, dy))

    @staticmethod
    def _s(points: Sequence[Point]) -> list[tuple[float, float]]:
        return [(x * _SS, y * _SS) for x, y in points]

    # -- shapes
    def polygon(self, points: Sequence[Point], color: RGB, **kw: Unpack[_Paint]) -> None:
        pts = self._s(points)
        self._apply(lambda d: d.polygon(pts, fill=255), color, **kw)

    def outline_polygon(self, points: Sequence[Point], color: RGB, width: float,
                        **kw: Unpack[_Paint]) -> None:
        pts = self._s(points)
        w = max(1, round(width * _SS))
        self._apply(lambda d: d.line([*pts, pts[0], pts[1]], fill=255, width=w, joint="curve"),
                    color, **kw)

    def rect(self, box: Box, color: RGB, *, radius: float = 0, width: float = 0,
             **kw: Unpack[_Paint]) -> None:
        b = tuple(v * _SS for v in box)
        r = round(radius * _SS)
        w = round(width * _SS)

        def draw(d: ImageDraw.ImageDraw) -> None:
            if w:
                d.rounded_rectangle(b, radius=r, outline=255, width=w)
            else:
                d.rounded_rectangle(b, radius=r, fill=255)
        self._apply(draw, color, **kw)

    def ellipse(self, box: Box, color: RGB, *, width: float = 0,
                **kw: Unpack[_Paint]) -> None:
        b = tuple(v * _SS for v in box)
        w = round(width * _SS)

        def draw(d: ImageDraw.ImageDraw) -> None:
            if w:
                d.ellipse(b, outline=255, width=w)
            else:
                d.ellipse(b, fill=255)
        self._apply(draw, color, **kw)

    def line(self, points: Sequence[Point], color: RGB, width: float,
             **kw: Unpack[_Paint]) -> None:
        pts = self._s(points)
        w = max(1, round(width * _SS))
        self._apply(lambda d: d.line(pts, fill=255, width=w), color, **kw)

    # -- text
    def text(self, xy: Point, text: str, spec: FontSpec, size: float, color: RGB, *,
             anchor: str = "ls", tracking: float = 0.0, **kw: Unpack[_Paint]) -> None:
        font = _sfont(spec, round(size * _SS))
        x, y = xy[0] * _SS, xy[1] * _SS
        if not tracking:
            self._apply(lambda d: d.text((x, y), text, font=font, fill=255, anchor=anchor),
                        color, **kw)
            return
        total = text_width(text, spec, size, tracking) * _SS
        if anchor[0] == "m":
            x -= total / 2
        elif anchor[0] == "r":
            x -= total
        a = "l" + anchor[1]

        def draw(d: ImageDraw.ImageDraw) -> None:
            cx = x
            for ch in text:
                d.text((cx, y), ch, font=font, fill=255, anchor=a)
                cx += font.getlength(ch) + tracking * size * _SS
        self._apply(draw, color, **kw)

    def result(self) -> Image.Image:
        return self.img.convert("RGBa").reduce(_SS).convert("RGBA")


def text_width(text: str, spec: FontSpec, size: float, tracking: float = 0.0) -> float:
    """Advance width in 1080p px."""
    font = _sfont(spec, round(size * _SS))
    if not tracking:
        return font.getlength(text) / _SS
    return (sum(font.getlength(ch) for ch in text)
            + tracking * size * _SS * max(0, len(text) - 1)) / _SS


def _metrics(spec: FontSpec, size: float, lines: Sequence[str]) -> tuple[float, float]:
    """(cap height, descent below baseline of ``lines``) in 1080p px."""
    font = _sfont(spec, round(size * _SS))
    cap = -font.getbbox("H", anchor="ls")[1] / _SS
    desc = max((font.getbbox(line, anchor="ls")[3] for line in lines), default=0) / _SS
    return cap, max(desc, 0.04 * size)


# --- style shapes -----------------------------------------------------------------


def _slant(box: Box, k: float) -> list[Point]:
    """Parallelogram leaning right by ``k`` px over its height."""
    x0, y0, x1, y1 = box
    return [(x0 + k, y0), (x1 + k, y0), (x1, y1), (x0, y1)]


def _clipped(box: Box, c: float) -> list[Point]:
    """Rectangle with two clipped corners (top-left, bottom-right): HUD panel."""
    x0, y0, x1, y1 = box
    return [(x0 + c, y0), (x1, y0), (x1, y1 - c), (x1 - c, y1), (x0, y1), (x0, y0 + c)]


def _brackets(lay: _Layer, box: Box, color: RGB, *, arm: float = 34, gap: float = 12,
              width: float = 5) -> None:
    x0, y0, x1, y1 = box[0] - gap, box[1] - gap, box[2] + gap, box[3] + gap
    for cx, cy, dx, dy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        lay.line([(cx + dx * arm, cy), (cx, cy), (cx, cy + dy * arm)], color, width)


def _panel(lay: _Layer, st: Style, box: Box, fill: RGB, *, alpha: int = 255,
           role: Literal["box", "badge", "tag", "chip"] = "box") -> None:
    """The backing shape of a text element in the style's shape language."""
    x0, y0, x1, y1 = box
    h = y1 - y0
    big = role in ("box", "badge")
    if st.shape == "block":
        r = st.radius if role != "chip" else h / 2
        if big:  # duotone offset block behind
            back = st.accent2 if role == "box" else st.accent3
            lay.rect(box, back, radius=r, offset=(14, 14))
        lay.rect(box, st.ink, radius=r, alpha=110, blur=16, offset=(0, 10))
        lay.rect(box, fill, radius=r, alpha=alpha)
    elif st.shape == "slant":
        pts = _slant(box, 0.22 * h if role != "chip" else 0.3 * h)
        if big:
            lay.polygon(pts, st.accent2 if role == "box" else st.ink, offset=(10, 10))
        lay.polygon(pts, fill, alpha=alpha)
    elif st.shape == "hud":
        c = min(28.0, h * 0.28)
        pts = _clipped(box, c)
        if big:
            lay.polygon(pts, st.accent, alpha=120, blur=14)
        lay.polygon(pts, fill, alpha=alpha)
        if role in ("box", "chip") and st.outline:
            lay.outline_polygon(pts, st.outline, 3 if role == "box" else 2)
        if role == "box":
            _brackets(lay, box, st.accent)
    elif st.shape == "glass":
        r = st.radius if role in ("box",) else h / 2
        if big:
            lay.rect(box, st.accent2, radius=r, alpha=120, blur=28, offset=(0, 8))
        lay.rect(box, fill, radius=r, alpha=alpha)
        if role in ("box", "chip") and st.outline:
            lay.rect(box, st.outline, radius=r, width=2, alpha=120)
    else:  # brutal
        r = st.radius
        lay.rect(box, st.ink, radius=r, offset=(st.hard_shadow, st.hard_shadow)
                 if role != "chip" else (6, 6))
        lay.rect(box, fill, radius=r, alpha=alpha)
        if st.outline:
            lay.rect(box, st.outline, radius=r, width=st.outline_width if role != "chip" else 4)


def _text_box(lay: _Layer, st: Style, lines: Sequence[str], spec: FontSpec, size: float,
              x: float, y: float, *, fill: RGB, color: RGB, alpha: int = 255,
              align: Literal["left", "center"] = "left", role: Literal["box", "tag", "chip"]
              = "box", tracking: float = 0.0, pad: tuple[float, float] | None = None,
              line_gap: float = 1.08) -> Box:
    """Draw ``lines`` on their backing. ``x`` is the left edge (or centre); returns the box.

    The slant style puts every line on its own slab (kinetic ribbons).
    """
    cap, desc = _metrics(spec, size, lines)
    px, py = pad or (0.42 * size, 0.32 * size)
    widths = [text_width(line, spec, size, tracking) for line in lines]
    lh = size * line_gap
    if st.shape == "slant" and role == "box" and len(lines) > 1:
        gap = 0.16 * size
        slab_h = cap + desc + 2 * py
        top = y
        boxes: list[Box] = []
        for i, (line, w) in enumerate(zip(lines, widths)):
            indent = 0.0 if align == "center" else i * 0.35 * size
            bx0 = (x - w / 2 - px) if align == "center" else x + indent
            box = (bx0, top, bx0 + w + 2 * px, top + slab_h)
            _panel(lay, st, box, fill, alpha=alpha, role="box")
            boxes.append(box)
            top += slab_h + gap
        for line, w, box in zip(lines, widths, boxes):
            k = 0.22 * (box[3] - box[1])
            lay.text((box[0] + px + k / 2, box[1] + py + cap), line, spec, size, color,
                     tracking=tracking)
        return (min(b[0] for b in boxes), boxes[0][1], max(b[2] + 0.22 * (b[3] - b[1])
                for b in boxes), boxes[-1][3])
    width = max(widths)
    height = cap + (len(lines) - 1) * lh + desc + 2 * py
    bx0 = x - width / 2 - px if align == "center" else x
    box = (bx0, y, bx0 + width + 2 * px, y + height)
    _panel(lay, st, box, fill, alpha=alpha, role=role)
    shift = 0.22 * height / 2 if st.shape == "slant" else 0.0
    for i, (line, w) in enumerate(zip(lines, widths)):
        base = y + py + cap + i * lh
        tx = (x - w / 2 if align == "center" else bx0 + px) + shift
        lay.text((tx, base), line, spec, size, color, tracking=tracking)
    return box


def _box_height(st: Style, spec: FontSpec, size: float, lines: Sequence[str], *,
                pad: tuple[float, float] | None = None, line_gap: float = 1.08) -> float:
    cap, desc = _metrics(spec, size, lines)
    py = (pad or (0.42 * size, 0.32 * size))[1]
    if st.shape == "slant" and len(lines) > 1:
        return len(lines) * (cap + desc + 2 * py) + (len(lines) - 1) * 0.16 * size
    return cap + (len(lines) - 1) * size * line_gap + desc + 2 * py


def _case(st: Style, text: str) -> str:
    return text.upper() if st.uppercase else text


# --- overlay elements --------------------------------------------------------------


def _brand(lay: _Layer, st: Style, x: float, y: float, size: float = 40) -> Box:
    """"Omni" white + "Facts" accent on an ink chip; (x, y) = top-left. Returns the box."""
    spec = st.body
    cap, desc = _metrics(spec, size, ["OmniFacts"])
    wo = text_width("Omni", spec, size)
    wf = text_width("Facts", spec, size)
    px, py = 0.55 * size, 0.38 * size
    box = (x, y, x + wo + wf + 2 * px, y + cap + desc + 2 * py)
    _panel(lay, st, box, st.ink, alpha=_CHIP_ALPHA, role="chip")
    shift = 0.3 * (box[3] - box[1]) / 2 if st.shape == "slant" else 0.0
    base = y + py + cap
    lay.text((x + px + shift, base), "Omni", spec, size, WHITE)
    lay.text((x + px + shift + wo, base), "Facts", spec, size, st.accent)
    return box


def _progress(lay: _Layer, st: Style, rank: int, count: int, right: float, top: float,
              height: float) -> None:
    """Countdown pips #count..#1 on an ink chip; current rank highlighted."""
    pip, cur, gap = 22.0, 52.0, 10.0
    inner = (count - 1) * (pip + gap) + cur
    px = 0.6 * height
    box = (right - inner - 2 * px, top, right, top + height)
    _panel(lay, st, box, st.ink, alpha=_CHIP_ALPHA, role="chip")
    cy = top + height / 2
    x = box[0] + px + (0.15 * height if st.shape == "slant" else 0)
    ph = 14.0
    for i in range(count):
        r_here = count - i  # leftmost = #count
        w = cur if r_here == rank else pip
        color = st.accent if r_here == rank else WHITE
        alpha = 255 if r_here >= rank else 80
        b = (x, cy - ph / 2, x + w, cy + ph / 2)
        if st.shape == "glass":
            if r_here == rank:
                lay.rect(b, color, radius=ph / 2)
            else:
                lay.ellipse((x + pip / 2 - ph / 2, b[1], x + pip / 2 + ph / 2, b[3]), color,
                            alpha=alpha)
        elif st.shape == "slant":
            lay.polygon(_slant(b, 6), color, alpha=alpha)
        elif st.shape == "hud":
            lay.rect(b, color, alpha=alpha)
            if r_here == rank:
                lay.rect(b, color, alpha=160, blur=6)
        elif st.shape == "brutal":
            lay.rect(b, color, alpha=alpha, radius=2)
        else:
            lay.rect(b, color, alpha=alpha, radius=ph / 2)
        x += w + gap


def _badge(lay: _Layer, st: Style, label: str, box: Box) -> None:
    """Big rank badge ("#7") filling ``box`` in the style's shape."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if st.shape == "glass":
        lay.ellipse(box, st.accent2, alpha=140, blur=30)
        lay.ellipse(box, st.badge_fill)
        lay.ellipse((x0 + 12, y0 + 12, x1 - 12, y1 - 12), WHITE, width=4, alpha=170)
    elif st.shape == "slant":
        k = 0.22 * h
        lay.polygon(_slant(box, k), st.accent2, offset=(12, 12))
        lay.polygon(_slant(box, k), st.badge_fill)
        x0, x1 = x0 + k / 2, x1 + k / 2
    elif st.shape == "hud":
        pts = _clipped(box, 0.2 * h)
        lay.polygon(pts, st.accent, alpha=150, blur=18)
        lay.polygon(pts, st.badge_fill)
        lay.outline_polygon(_clipped((x0 - 12, y0 - 12, x1 + 12, y1 + 12), 0.22 * h),
                            st.accent, 3, alpha=200)
    else:
        _panel(lay, st, box, st.badge_fill, role="badge")
    spec = st.heading
    size, _ = _fit_lines(label, spec, w * 0.74, max_size=round(h * 0.62), min_size=40,
                         max_lines=1)
    cap, _desc = _metrics(spec, size, [label])
    cx = (x0 + x1) / 2
    lay.text((cx - text_width(label, spec, size) / 2, (y0 + y1) / 2 + cap / 2), label, spec,
             size, st.badge_text)


def _tag(lay: _Layer, st: Style, text: str, x: float, y: float, *, size: float = 34,
         align: Literal["left", "center"] = "left") -> Box:
    return _text_box(lay, st, [text], st.body, size, x, y, fill=st.tag_fill, color=st.tag_text,
                     role="tag", tracking=st.tracking, align=align, pad=(0.62 * size, 0.42 * size))


def _chip(lay: _Layer, st: Style, text: str, x: float, y: float, *, size: float = 38,
          align: Literal["left", "center"] = "left") -> Box:
    return _text_box(lay, st, [text], st.body, size, x, y, fill=st.ink, color=WHITE,
                     alpha=_CHIP_ALPHA, role="chip", align=align,
                     pad=(0.6 * size, 0.42 * size))


# --- overlays ----------------------------------------------------------------------

_SAFE_BOTTOM = HEIGHT * CAPTION_BAND[0] - 52  # bottom of the area intro/outro centre in
_LT_BOTTOM = HEIGHT * LOWER_THIRD[1]  # lower third: bottom edge of badge + headline
_LT_BADGE = 124.0  # lower-third rank badge (square), 1080p px
_LT_GAP = 26.0  # badge -> headline box


def overlay_image(episode: Episode, seg: Segment, st: Style) -> Image.Image:
    """Transparent 1920x1080 RGBA overlay of one segment (see ``render_overlays``)."""
    return overlay_parts(episode, seg, st)["full"]


def overlay_parts(episode: Episode, seg: Segment, st: Style) -> dict[str, Image.Image]:
    """``{"full": ..., "badge": ..., "title": ..., "corner": ...}`` full-frame RGBA layers.

    ``full`` is the complete overlay as shown at the start of the segment;
    ``badge`` and ``title`` (present when the segment has them) contain only
    that element, at the same position. ``corner`` (items only) is the small
    ``#N`` tag that replaces badge and title later in the segment; it is not
    part of ``full``.
    """
    lay = _Layer((WIDTH, HEIGHT))
    badge = _Layer((WIDTH, HEIGHT))
    title = _Layer((WIDTH, HEIGHT))
    corner = _Layer((WIDTH, HEIGHT))
    brand_box = _brand(lay, st, _M, 56)
    if seg.kind == "item":
        assert seg.rank is not None and seg.headline is not None
        chip_h = brand_box[3] - brand_box[1]
        _progress(lay, st, seg.rank, len(episode.items), WIDTH - _M, 56, chip_h)
        _item_overlay(badge, title, st, seg.rank, seg.headline["en"])
        _tag(corner, st, f"#{seg.rank}", _M, brand_box[3] + 20, size=30)
    elif seg.kind == "intro":
        _intro_overlay(badge, title, st, episode.title["en"], len(episode.items))
    elif seg.kind == "outro":
        _outro_overlay(title, lay, st)
    else:  # hook / cold open: brand plus a teaser tag
        _tag(lay, st, f"TOP {len(episode.items)}", WIDTH - _M - text_width(
            f"TOP {len(episode.items)}", st.body, 34, st.tracking) - 2 * 0.62 * 34, 60)
    parts = {"base": lay.result(), "badge": badge.result(), "title": title.result(),
             "corner": corner.result()}
    full = parts["base"].copy()
    full.alpha_composite(parts["badge"])
    full.alpha_composite(parts["title"])
    out = {"full": full}
    for name in ("badge", "title", "corner"):
        if parts[name].getchannel("A").getbbox() is not None:
            out[name] = parts[name]
    return out


def _lt_title_x(st: Style) -> float:
    """Left edge of the lower-third headline box (room for the HUD corner brackets)."""
    return _M + _LT_BADGE + _LT_GAP + (8 if st.shape == "hud" else 0)


def lower_third_fit(st: Style, headline: str) -> tuple[int, list[str]]:
    """(font size, lines) of an item headline in the lower third (<= 64 px, <= 2 lines)."""
    spec = st.heading
    text = _case(st, headline)
    box_extra = 2 * 0.42 * TITLE_MAX_SIZE  # text box padding (see _text_box)
    if st.shape == "slant":
        box_extra += 0.22 * 2.3 * TITLE_MAX_SIZE + 0.35 * TITLE_MAX_SIZE  # lean + line indent
    max_w = LOWER_THIRD_W - _lt_title_x(st) + _M - box_extra
    return _fit_lines(text, spec, max_w, max_size=TITLE_MAX_SIZE, min_size=TITLE_MIN_SIZE,
                      max_lines=TITLE_MAX_LINES)


def _item_overlay(badge_lay: _Layer, title_lay: _Layer, st: Style, rank: int,
                  headline: str) -> None:
    """Rank badge + headline box as a lower third, bottom left (both bottoms aligned)."""
    size, lines = lower_third_fit(st, headline)
    spec = st.heading
    title_h = _box_height(st, spec, size, lines)
    group_h = max(_LT_BADGE, title_h)
    mid = _LT_BOTTOM - group_h / 2
    top = mid - _LT_BADGE / 2
    _badge(badge_lay, st, f"#{rank}", (_M, top, _M + _LT_BADGE, top + _LT_BADGE))
    x = _lt_title_x(st)
    _text_box(title_lay, st, lines, spec, size, x, mid - title_h / 2, fill=st.box_fill,
              color=st.box_text, alpha=st.box_alpha)


def _intro_overlay(badge_lay: _Layer, title_lay: _Layer, st: Style, title: str,
                   count: int) -> None:
    """Hook card: "TOP N" tag, title (<= ``INTRO_TITLE_MAX`` px) and tagline, centred.

    Everything is transient (badge / title layers): the renderer removes it after
    a few seconds so the photos carry the rest of the intro.
    """
    spec = st.heading
    text = _case(st, title)
    size, lines = _fit_lines(text, spec, 1360, max_size=INTRO_TITLE_MAX, min_size=56,
                             max_lines=3)
    tag_size, chip_size = 36.0, 34.0
    tag_h = _box_height(st, st.body, tag_size, ["TOP"], pad=(0, 0.42 * tag_size))
    title_h = _box_height(st, spec, size, lines)
    chip_h = _box_height(st, st.body, chip_size, [TAGLINE], pad=(0, 0.42 * chip_size))
    g1, g2 = 30.0, 34.0
    total = tag_h + g1 + title_h + g2 + chip_h
    area_top, area_bottom = 190.0, _SAFE_BOTTOM
    y = area_top + (area_bottom - area_top - total) / 2
    _tag(badge_lay, st, f"TOP {count}", WIDTH / 2, y, size=tag_size, align="center")
    y += tag_h + g1
    _text_box(title_lay, st, lines, spec, size, WIDTH / 2, y, fill=st.box_fill, color=st.box_text,
              alpha=st.box_alpha, align="center")
    y += title_h + g2
    _chip(title_lay, st, TAGLINE, WIDTH / 2, y, size=chip_size, align="center")


def _outro_overlay(title_lay: _Layer, lay: _Layer, st: Style) -> None:
    spec = st.heading
    text = _case(st, SUBSCRIBE)
    size, lines = _fit_lines(text, spec, 1400, max_size=120, min_size=60, max_lines=2)
    q = _case(st, QUESTION)
    q_size = 54.0
    title_h = _box_height(st, spec, size, lines)
    q_h = _box_height(st, st.body, q_size, [q], pad=(0, 0.42 * q_size))
    c_h = _box_height(st, st.body, 36, [COMMENTS], pad=(0, 0.42 * 36))
    g = 38.0
    total = title_h + g + q_h + g * 0.6 + c_h
    y = 190 + (_SAFE_BOTTOM - 190 - total) / 2
    _text_box(title_lay, st, lines, spec, size, WIDTH / 2, y, fill=st.box_fill, color=st.box_text,
              alpha=st.box_alpha, align="center")
    y += title_h + g
    _tag(lay, st, q, WIDTH / 2, y, size=q_size, align="center")
    y += q_h + g * 0.6
    _chip(lay, st, COMMENTS, WIDTH / 2, y, size=36, align="center")


# --- photo backgrounds --------------------------------------------------------------


def load_photo(path: Path, size: tuple[int, int]) -> Image.Image:
    """Photo cropped to ``size``'s aspect (16:9), centred slightly above the middle."""
    with Image.open(path) as im:
        rgb = ImageOps.exif_transpose(im).convert("RGB")
    return ImageOps.fit(rgb, size, Image.Resampling.LANCZOS, centering=(0.5, 0.45))


def _screen(img: Image.Image, glow: np.ndarray) -> Image.Image:
    """Screen-blend a float RGB glow (0..1) onto ``img``: only ever brightens."""
    a = np.asarray(img, dtype=np.float32) / 255.0
    out = 1.0 - (1.0 - a) * (1.0 - glow)
    return Image.fromarray(np.clip(out * 255.0 + 0.5, 0, 255).astype(np.uint8), "RGB")


def _radial(size: tuple[int, int], cx: float, cy: float, radius: float) -> np.ndarray:
    """Soft radial falloff (1 at the centre -> 0 at ``radius``), relative coords."""
    w, h = size
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.hypot((xs / w - cx) * (w / h), ys / h - cy) / radius
    falloff: np.ndarray = np.clip(1.0 - d, 0.0, 1.0) ** 2
    return falloff


def _light_leak(img: Image.Image, st: Style, strength: float) -> Image.Image:
    if strength <= 0:
        return img
    w, h = img.size
    small = (max(1, w // 8), max(1, h // 8))
    g1 = _radial(small, 1.02, -0.05, 0.75)[..., None] * np.array(st.accent2, np.float32) / 255
    g2 = _radial(small, -0.05, 1.05, 0.6)[..., None] * np.array(st.accent3, np.float32) / 255
    glow = np.clip((g1 + g2) * strength, 0, 1)
    glow_img = Image.fromarray((glow * 255).astype(np.uint8), "RGB").resize(
        (w, h), Image.Resampling.BICUBIC)
    return _screen(img, np.asarray(glow_img, dtype=np.float32) / 255.0)


def grade_photo(img: Image.Image, st: Style, *, boost: float = 1.0) -> Image.Image:
    """Vivid colour grade: saturation, vibrance, contrast, a little brightness, light leak.

    Never darkens the image overall (brightness >= 1 and a screen-blended glow).
    ``boost`` > 1 pushes everything a bit further (thumbnails).
    """
    img = img.convert("RGB")
    img = ImageEnhance.Color(img).enhance(1 + (st.saturation - 1) * boost)
    if st.vibrance > 0:
        hsv = np.asarray(img.convert("HSV"), dtype=np.float32)
        s = hsv[..., 1] / 255.0
        s = s + st.vibrance * boost * (1.0 - s) * np.clip(s * 4.0, 0.0, 1.0)
        hsv[..., 1] = np.clip(s * 255.0, 0, 255)
        img = Image.fromarray(hsv.astype(np.uint8), "HSV").convert("RGB")
    img = ImageEnhance.Contrast(img).enhance(1 + (st.contrast - 1) * boost)
    img = ImageEnhance.Brightness(img).enhance(1 + (st.brightness - 1) * boost)
    return _light_leak(img, st, st.light_leak * boost)


def photo_background(asset: ImageAsset, st: Style, size: tuple[int, int] = (WIDTH, HEIGHT)
                     ) -> Image.Image:
    """Graded photo (RGB) with the credit line bottom right (pan/zoom-safe)."""
    img = grade_photo(load_photo(asset.path, size), st)
    _credit(img, asset, st)
    return img


_CREDIT_SAFE = 0.125  # Ken Burns crops up to 12% from any edge


def _credit(img: Image.Image, asset: ImageAsset, st: Style) -> None:
    """Small semi-transparent credit chip, bottom right.

    Right-aligned at 12.5% from the right and bottom edges (inside the render's
    pan/zoom-safe area, so it never leaves the frame), and left of it nothing
    but the item lower third: the chip starts right of ``LOWER_THIRD_W`` so it
    never meets badge, headline, brand or progress pips.
    """
    w, h = img.size
    scale = h / HEIGHT
    size = 20 * scale
    spec = FontSpec(st.body.file, st.body.weight)
    text = asset.credit_line
    px, py = 0.5 * size, 0.3 * size
    right = w * (1 - _CREDIT_SAFE)
    min_left = (_M + LOWER_THIRD_W + 72) * scale  # clear of the lower third and its glow
    limit = right - min_left - 2 * px
    if text_width(text, spec, size) > limit and " / " in text:
        head, lic = text.rsplit(" / ", 1)  # shorten the author, never the licence
        while text_width(f"{head}… / {lic}", spec, size) > limit and len(head) > 10:
            head = head[:-1].rstrip()
        text = f"{head.rstrip('…')}… / {lic}"
    lay = _Layer((w, h))
    tw = text_width(text, spec, size)
    cap, desc = _metrics(spec, size, [text])
    chip_h = cap + desc + 2 * py
    bottom = h * (1 - _CREDIT_SAFE)
    top = bottom - chip_h
    left = right - tw - 2 * px
    lay.rect((left, top, right, bottom), st.ink, radius=chip_h / 2, alpha=150)
    lay.text((left + px, top + py + cap), text, spec, size, WHITE, alpha=235)
    base = img.convert("RGBA")
    base.alpha_composite(lay.result())
    img.paste(base.convert("RGB"))


# --- generated backdrops -------------------------------------------------------------


def _rng(seed: str) -> np.random.Generator:
    return np.random.default_rng(zlib.crc32(seed.encode("utf-8")))


def _arr(c: RGB) -> np.ndarray:
    return np.array(c, dtype=np.float32) / 255.0


def backdrop(st: Style, size: tuple[int, int], *, seed: str = "") -> Image.Image:
    """Vivid generated background (RGB) in the style's colours; deterministic per seed."""
    rng = _rng(f"{st.name}:{seed}")
    kind = st.backdrop_kind
    if kind == "mesh":
        return _mesh(st.backdrop, size, rng)
    if kind == "rays":
        return _rays(st, size, rng)
    if kind == "grid":
        return _hud_grid(st, size, rng)
    if kind == "dots":
        return _dots(st, size, rng)
    return _blocks(st, size, rng)


def _mesh(colors: Sequence[RGB], size: tuple[int, int], rng: np.random.Generator,
          points: int = 7) -> Image.Image:
    """Gradient mesh / aurora: colour points blended by inverse distance."""
    gw, gh = 160, 90
    ys, xs = np.mgrid[0:gh, 0:gw].astype(np.float32)
    u, v = xs / (gw - 1) * 16 / 9, ys / (gh - 1)
    acc = np.zeros((gh, gw, 3), np.float32)
    wsum = np.zeros((gh, gw), np.float32)
    for i in range(points):
        px, py = rng.uniform(-0.1, 1.1) * 16 / 9, rng.uniform(-0.1, 1.1)
        c = _arr(colors[i % len(colors)])
        wgt = 1.0 / (np.hypot(u - px, v - py) ** 2.6 + 0.02)
        acc += wgt[..., None] * c
        wsum += wgt
    mesh = acc / wsum[..., None]
    # Flowing aurora ribbons: brighten along two sine bands.
    for _ in range(2):
        phase, amp, ycen = rng.uniform(0, 6.3), rng.uniform(0.06, 0.14), rng.uniform(0.25, 0.7)
        band = np.exp(-((v - ycen - amp * np.sin(u * 3.1 + phase)) / 0.07) ** 2)
        mesh = 1 - (1 - mesh) * (1 - 0.35 * band[..., None])
    img = Image.fromarray((np.clip(mesh, 0, 1) * 255).astype(np.uint8), "RGB")
    return img.resize(size, Image.Resampling.BICUBIC)


def _gradient(size: tuple[int, int], a: RGB, b: RGB, angle: float = 0.6) -> Image.Image:
    w, h = size
    gw, gh = 160, 90
    ys, xs = np.mgrid[0:gh, 0:gw].astype(np.float32)
    t = (xs / gw * math.cos(angle) + ys / gh * math.sin(angle))
    t = (t - t.min()) / max(float(t.max() - t.min()), 1e-6)
    arr = _arr(a) * (1 - t[..., None]) + _arr(b) * t[..., None]
    img = Image.fromarray((arr * 255).astype(np.uint8), "RGB")
    return img.resize((w, h), Image.Resampling.BICUBIC)


def _blocks(st: Style, size: tuple[int, int], rng: np.random.Generator) -> Image.Image:
    """Vibrant & block-based: duotone gradient, big geometric blocks and circles."""
    w, h = size
    s = h / HEIGHT
    c = st.backdrop
    base = _gradient(size, c[0], _mix(c[0], c[1], 0.55)).convert("RGBA")
    lay = _Layer(size)
    off = rng.uniform(-0.08, 0.08) * w
    lay.polygon([(w * 0.52 + off, h), (w * 0.86 + off, 0), (w * 1.1, 0), (w * 1.1, h)],
                c[1], alpha=235)
    lay.polygon([(w * 0.74 + off, h), (w * 0.95 + off, 0), (w * 1.1, 0), (w * 1.1, h)],
                c[3] if len(c) > 3 else c[2], alpha=255)
    cx, cy, r = w * rng.uniform(0.25, 0.4), h * rng.uniform(0.6, 0.75), 260 * s
    lay.ellipse((cx - r, cy - r, cx + r, cy + r), c[2], alpha=230)
    lay.ellipse((cx - r * 1.35, cy - r * 1.35, cx + r * 1.35, cy + r * 1.35), WHITE,
                width=10 * s, alpha=140)
    for i in range(6):  # dot row
        x = w * 0.08 + i * 46 * s
        lay.ellipse((x, h * 0.86, x + 18 * s, h * 0.86 + 18 * s), WHITE, alpha=200)
    lay.rect((w * 0.62, h * 0.12, w * 0.62 + 150 * s, h * 0.12 + 150 * s), c[2], radius=24 * s,
             alpha=255)
    base.alpha_composite(lay.result())
    return base.convert("RGB")


def _rays(st: Style, size: tuple[int, int], rng: np.random.Generator) -> Image.Image:
    """Kinetic: sunburst of alternating rays radiating from a glowing core."""
    w, h = size
    gw, gh = w // 2, h // 2
    ys, xs = np.mgrid[0:gh, 0:gw].astype(np.float32)
    cx, cy = gw * rng.uniform(0.62, 0.74), gh * rng.uniform(0.4, 0.55)
    ang = np.arctan2(ys - cy, xs - cx) + rng.uniform(0, 1)
    rays = (np.sin(ang * 14) > 0).astype(np.float32)
    a, b = _arr(st.backdrop[1]), _arr(_mix(st.backdrop[1], (255, 255, 255), 0.22))
    arr = a * (1 - rays[..., None]) + b * rays[..., None]
    d = np.hypot(xs - cx, ys - cy) / gh
    core = np.clip(1 - d / 0.55, 0, 1) ** 1.5
    arr = arr * (1 - core[..., None]) + _arr(st.backdrop[0]) * core[..., None]
    img = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8), "RGB").resize(
        size, Image.Resampling.BICUBIC).convert("RGBA")
    lay = _Layer(size)
    s = h / HEIGHT
    x, y = cx * 2, cy * 2
    for r, wd in ((330, 14), (420, 6)):
        lay.ellipse((x - r * s, y - r * s, x + r * s, y + r * s), st.ink, width=wd * s, alpha=230)
    for i in range(5):  # speed lines
        yy = h * (0.18 + 0.12 * i)
        lay.rect((w * 0.04, yy, w * (0.16 + 0.05 * (i % 3)), yy + 10 * s), st.ink, alpha=220)
    img.alpha_composite(lay.result())
    return img.convert("RGB")


def _hud_grid(st: Style, size: tuple[int, int], rng: np.random.Generator) -> Image.Image:
    """HUD: bright holographic-blue radial field, grid lines, rings, markers."""
    w, h = size
    s = h / HEIGHT
    cx, cy = rng.uniform(0.6, 0.72), rng.uniform(0.42, 0.55)
    small = (w // 8, h // 8)
    t = _radial(small, cx, cy, 1.25)[..., None]
    edge, mid, hot = _arr((10, 34, 110)), _arr(st.accent3), _arr((120, 230, 255))
    arr = edge * (1 - t) + mid * t
    arr = arr * (1 - t ** 3) + hot * (t ** 3)
    img = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8), "RGB").resize(
        size, Image.Resampling.BICUBIC).convert("RGBA")
    lay = _Layer(size)
    step = 64 * s
    x = 0.0
    while x < w:
        lay.line([(x, 0), (x, h)], st.accent, 1.5 * s, alpha=50)
        x += step
    y = 0.0
    while y < h:
        lay.line([(0, y), (w, y)], st.accent, 1.5 * s, alpha=50)
        y += step
    px, py = cx * w, cy * h
    for r, wd, a in ((180, 3, 200), (300, 2, 150), (440, 6, 110), (560, 2, 90)):
        lay.ellipse((px - r * s, py - r * s, px + r * s, py + r * s), st.accent, width=wd * s,
                    alpha=a)
    lay.line([(px - 620 * s, py), (px + 620 * s, py)], st.accent, 2 * s, alpha=160)
    lay.line([(px, py - 620 * s), (px, py + 620 * s)], st.accent, 2 * s, alpha=160)
    for ang in rng.uniform(0, 2 * math.pi, 3):  # alert markers on the outer ring
        mx, my = px + math.cos(ang) * 440 * s, py + math.sin(ang) * 440 * s
        lay.rect((mx - 12 * s, my - 12 * s, mx + 12 * s, my + 12 * s), st.accent2)
    img.alpha_composite(lay.result())
    return img.convert("RGB")


def _dots(st: Style, size: tuple[int, int], rng: np.random.Generator) -> Image.Image:
    """Neubrutalism: flat colour, halftone dots, hard-edged shapes with black outlines."""
    w, h = size
    s = h / HEIGHT
    c = st.backdrop
    img = Image.new("RGBA", size, (*c[0], 255))
    lay = _Layer(size)
    step = 44 * s
    yy = step / 2
    row = 0
    while yy < h:
        xx = step / 2 + (step / 2 if row % 2 else 0)
        while xx < w:
            lay.ellipse((xx - 5 * s, yy - 5 * s, xx + 5 * s, yy + 5 * s), WHITE, alpha=70)
            xx += step
        yy += step
        row += 1
    ox = rng.uniform(-0.05, 0.05) * w
    sh = st.hard_shadow * s
    cx, cy, r = w * 0.74 + ox, h * 0.5, 300 * s
    lay.ellipse((cx - r + sh, cy - r + sh, cx + r + sh, cy + r + sh), st.ink)
    lay.ellipse((cx - r, cy - r, cx + r, cy + r), c[1])
    lay.ellipse((cx - r, cy - r, cx + r, cy + r), st.ink, width=st.outline_width * s)
    box = (w * 0.08 - ox, h * 0.58, w * 0.08 - ox + 360 * s, h * 0.58 + 220 * s)
    lay.rect((box[0] + sh, box[1] + sh, box[2] + sh, box[3] + sh), st.ink, radius=10 * s)
    lay.rect(box, c[2], radius=10 * s)
    lay.rect(box, st.ink, radius=10 * s, width=st.outline_width * s)
    tri = [(w * 0.5, h * 0.1), (w * 0.58, h * 0.32), (w * 0.42, h * 0.32)]
    lay.polygon([(x + sh, y + sh) for x, y in tri], st.ink)
    lay.polygon(tri, c[3] if len(c) > 3 else WHITE)
    lay.outline_polygon(tri, st.ink, st.outline_width * s)
    img.alpha_composite(lay.result())
    return img.convert("RGB")


# --- thumbnail --------------------------------------------------------------------------

_THUMB_STOP = frozenset("""
a an the of about to in on at for and or with you your that this these those is are was
we can't cant didn't didnt don't dont know never ever which what why how really backed by
de del la el los las que no sobre un una y en o do da dos das você voce não nao um uma e
hakkında hakkinda bir ve ile için icin olan
""".split())
_FACT_WORDS = frozenset({"facts", "fact", "datos", "fatos", "curiosidades", "gerçek", "gerçekler"})


def thumbnail_words(title: str, lang: str = "en", max_words: int = 4) -> str:
    """Shout-y 3-4 word version of a title: ``"10 Terrifying Facts About Space (Backed by
    NASA)"`` -> ``"TERRIFYING SPACE FACTS"``."""
    text = re.sub(r"\([^)]*\)|\[[^]]*\]", " ", title)
    # Drop trailing clauses: "... Facts That Will Keep You Up at Night" -> "... Facts".
    text = re.split(r"(?i)\s(?:that|which|who|you|que|ki)\s|[:|—–]", text, maxsplit=1)[0]
    words = [w.strip(".,:;!?\"'“”‘’—–-") for w in text.split()]
    words = [w for w in words if w and not re.fullmatch(r"#?\d+[%.,]?\d*", w)]
    kept = [w for w in words if w.lower() not in _THUMB_STOP] or words
    if lang == "en":
        facts = [w for w in kept if w.lower() in _FACT_WORDS]
        rest = [w for w in kept if w.lower() not in _FACT_WORDS]
        if facts:  # "Terrifying Facts Space" -> "Terrifying Space Facts"
            kept = rest[: max_words - 1] + facts[:1]
    return " ".join(kept[:max_words]).upper()


def thumbnail_image(words: str, image: ImageAsset | None, st: Style, *,
                    count: int = 10) -> Image.Image:
    """1280x720 RGB thumbnail: graded photo right, stacked word slabs left, ring + badge."""
    w, h = THUMB_WIDTH, THUMB_HEIGHT
    if image is not None:
        bg = grade_photo(load_photo(image.path, (w, h)), st, boost=1.6)
    else:
        bg = backdrop(st, (w, h), seed="thumbnail")
    img = bg.convert("RGBA")
    lay = _Layer((w, h))

    # Ring around the focal point (right of centre), with glow.
    cx, cy, r = 905.0, 330.0, 190.0
    lay.ellipse((cx - r, cy - r, cx + r, cy + r), st.accent, width=26, alpha=200, blur=16)
    lay.ellipse((cx - r, cy - r, cx + r, cy + r), st.accent, width=16)

    # Words: one slab per line, the first word in the accent colour.
    spec = st.heading
    tokens = words.split()
    lines = _thumb_lines(tokens, spec)
    size = _thumb_size(lines, spec, 620, 470)
    cap, desc = _metrics(spec, size, lines)
    py, px, gap = 0.16 * size, 0.24 * size, 0.12 * size
    slab_h = cap + max(desc, 0.08 * size) + 2 * py
    total = len(lines) * slab_h + (len(lines) - 1) * gap
    y = (h - total) / 2 + 20
    for i, line in enumerate(lines):
        hot = i == 0
        fill = st.badge_fill if hot else st.box_fill
        color = st.badge_text if hot else st.box_text
        tw = text_width(line, spec, size)
        box = (44.0, y, 44 + tw + 2 * px, y + slab_h)
        _panel(lay, st, box, fill, role="box" if not hot else "badge")
        k = 0.22 * slab_h / 2 if st.shape == "slant" else 0.0
        lay.text((box[0] + px + k, y + py + cap), line, spec, size, color)
        y += slab_h + gap

    # "TOP 10" badge, top right, and a small brand chip bottom left.
    label = f"TOP {count}"
    bsize = 54.0
    bw = text_width(label, spec, bsize) + 0.9 * bsize
    bh = _metrics(spec, bsize, [label])[0] + 0.9 * bsize
    bbox = (w - 40 - bw, 36.0, w - 40.0, 36 + bh)
    _panel(lay, st, bbox, st.tag_fill, role="badge")
    k = 0.22 * bh / 2 if st.shape == "slant" else 0.0
    lay.text(((bbox[0] + bbox[2]) / 2 + k, (bbox[1] + bbox[3]) / 2), label, spec, bsize,
             st.tag_text, anchor="mm")
    _brand(lay, st, 44, h - 44 - 0.76 * 28 - 30, size=28)
    img.alpha_composite(lay.result())
    return img.convert("RGB")


def _thumb_lines(tokens: Sequence[str], spec: FontSpec) -> list[str]:
    """One word per line, except short neighbours that are merged (max 3 lines)."""
    lines = list(tokens) or ["FACTS"]
    while len(lines) > 3:
        i = min(range(len(lines) - 1), key=lambda j: len(lines[j]) + len(lines[j + 1]))
        lines[i:i + 2] = [f"{lines[i]} {lines[i + 1]}"]
    return lines


def _thumb_size(lines: Sequence[str], spec: FontSpec, max_w: float, max_h: float) -> float:
    size = 160.0
    while size > 50:
        cap, desc = _metrics(spec, size, lines)
        slab = cap + max(desc, 0.08 * size) + 0.32 * size
        tot = len(lines) * slab + (len(lines) - 1) * 0.12 * size
        if (max(text_width(line, spec, size) for line in lines) + 0.48 * size <= max_w
                and tot <= max_h):
            break
        size -= 4
    return size
