"""Still visuals: the 1920x1080 segment cards and the 1280x720 thumbnail.

All on-screen text is English (``"en"``): one video serves every language,
the other languages only get extra audio tracks. The thumbnail can be
rendered per language.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from omnifacts.episode import Episode, Segment

WIDTH, HEIGHT = 1920, 1080
THUMB_WIDTH, THUMB_HEIGHT = 1280, 720
THUMB_MAX_BYTES = 2 * 1024 * 1024

BRAND = "OmniFacts"
TAGLINE = "Fascinating facts you didn't know!"
SUBSCRIBE = "Subscribe to OmniFacts"
QUESTION = "Which fact surprised you most?"
COMMENTS = "Tell us in the comments!"

# Brand palette
NAVY = (9, 13, 46)
INDIGO = (30, 22, 88)
PURPLE = (74, 26, 118)
GLOW = (126, 70, 196)
ORANGE = (255, 140, 26)
YELLOW = (255, 206, 60)
WHITE = (255, 255, 255)
MUTED = (186, 180, 222)
DIM = (92, 84, 150)

RGB = tuple[int, int, int]

# Optional custom fonts: drop a TTF/OTF here to restyle the cards.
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

Font = ImageFont.FreeTypeFont


# --- public API --------------------------------------------------------------


def render_cards(episode: Episode, out_dir: Path) -> dict[str, Path]:
    """Render one 1920x1080 PNG per segment to ``out_dir/cards/{key}.png``.

    Returns segment key -> path, in ``episode.segments()`` order.
    """
    cards_dir = Path(out_dir) / "cards"
    cards_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, Path] = {}
    for seg in episode.segments():
        path = cards_dir / f"{seg.key}.png"
        card_image(episode, seg).save(path, optimize=False, compress_level=3)
        result[seg.key] = path
    return result


def make_thumbnail(episode: Episode, out_dir: Path, *, lang: str = "en") -> Path:
    """Render ``out_dir/thumbnail_{lang}.png`` (1280x720, < 2 MB)."""
    if lang not in episode.title:
        raise ValueError(f"unknown language {lang!r}; expected one of {sorted(episode.title)}")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"thumbnail_{lang}.png"
    img = _thumbnail_image(episode.title[lang])
    img.save(path, optimize=True)
    if path.stat().st_size >= THUMB_MAX_BYTES:  # pragma: no cover - safety net
        img.quantize(colors=256, dither=Image.Dither.FLOYDSTEINBERG).save(path, optimize=True)
    return path


def card_image(episode: Episode, seg: Segment) -> Image.Image:
    """The card shown during ``seg`` (RGB, 1920x1080)."""
    if seg.kind == "intro":
        return _intro_card(episode.title["en"])
    if seg.kind == "outro":
        return _outro_card()
    assert seg.rank is not None and seg.headline is not None
    source = next((it.source for it in episode.items if it.rank == seg.rank), "")
    return _item_card(seg.rank, seg.headline["en"], source_domain(source), len(episode.items))


def source_domain(url: str) -> str:
    """``https://www.example.org/x`` -> ``example.org``."""
    host = urlparse(url).hostname or ""
    return host[4:] if host.startswith("www.") else host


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
) -> TextBlock:
    """Largest font size (stepping down) at which ``text`` fits the box.

    If even ``min_size`` does not fit, the text is truncated with an ellipsis.
    """
    size = max_size
    while True:
        font = _font(size, bold)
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


def _draw_block(
    draw: ImageDraw.ImageDraw,
    block: TextBlock,
    x: float,
    top: float,
    fill: RGB | tuple[int, int, int, int],
    *,
    align: str = "left",
    stroke: int = 0,
    stroke_fill: RGB | None = None,
) -> None:
    ascent, _ = block.font.getmetrics()
    for i, line in enumerate(block.lines):
        y = top + ascent + i * block.line_height
        if align == "center":
            draw.text((x, y), line, font=block.font, fill=fill, anchor="ms",
                      stroke_width=stroke, stroke_fill=stroke_fill)
        else:
            draw.text((x, y), line, font=block.font, fill=fill, anchor="ls",
                      stroke_width=stroke, stroke_fill=stroke_fill)


# --- backgrounds and shapes ---------------------------------------------------


def _mix(a: RGB, b: RGB, t: float) -> RGB:
    t = min(1.0, max(0.0, t))
    return (
        round(a[0] + (b[0] - a[0]) * t),
        round(a[1] + (b[1] - a[1]) * t),
        round(a[2] + (b[2] - a[2]) * t),
    )


def _background(
    width: int, height: int, glows: Iterable[tuple[float, float, float, RGB, float]]
) -> Image.Image:
    """Diagonal navy->purple gradient plus soft radial glows.

    Computed on a small grid and upscaled bicubically, which keeps it smooth.
    ``glows`` items: (cx, cy, radius, color, strength) in relative units.
    """
    gw, gh = 96, 54
    glows = list(glows)
    small = Image.new("RGB", (gw, gh))
    px = small.load()
    assert px is not None
    for j in range(gh):
        for i in range(gw):
            u, v = i / (gw - 1), j / (gh - 1)
            t = 0.55 * u + 0.45 * v
            color = _mix(NAVY, INDIGO, t * 1.6) if t < 0.625 else _mix(INDIGO, PURPLE, (t - 0.625) / 0.375)
            for cx, cy, radius, glow, strength in glows:
                d = math.hypot((u - cx) * 16 / 9, v - cy) / radius
                if d < 1:
                    color = _mix(color, glow, strength * (1 - d) ** 2)
            px[i, j] = color
    return small.resize((width, height), Image.Resampling.BICUBIC)


def _supersampled_mask(
    size: tuple[int, int], draw_fn: Callable[[ImageDraw.ImageDraw, int], None], scale: int = 4
) -> Image.Image:
    """Draw at ``scale``x and downsample: anti-aliased shapes."""
    big = Image.new("L", (size[0] * scale, size[1] * scale), 0)
    draw_fn(ImageDraw.Draw(big), scale)
    return big.reduce(scale)


def _vertical_gradient(size: tuple[int, int], top: RGB, bottom: RGB) -> Image.Image:
    col = Image.new("RGB", (1, 256))
    for y in range(256):
        col.putpixel((0, y), _mix(top, bottom, y / 255))
    return col.resize(size, Image.Resampling.BICUBIC)


def _decorate(img: Image.Image, rings: Sequence[tuple[float, float, float]]) -> None:
    """Faint outlined circles for depth (relative cx, cy, radius)."""
    w, h = img.size
    def draw_rings(draw: ImageDraw.ImageDraw, s: int) -> None:
        for cx, cy, r in rings:
            rr = r * h * s
            box = (cx * w * s - rr, cy * h * s - rr, cx * w * s + rr, cy * h * s + rr)
            draw.ellipse(box, outline=255, width=max(2, round(h / 270)) * s)

    mask = _supersampled_mask(img.size, draw_rings, scale=2).point(lambda a: a * 46 // 255)
    overlay = Image.new("RGBA", img.size, (*GLOW, 0))
    overlay.putalpha(mask)
    img.alpha_composite(overlay)


def _soft(mask: Image.Image, radius: float) -> Image.Image:
    """Cheap large Gaussian blur: blur at quarter size, scale back up."""
    w, h = mask.size
    small = mask.resize((max(1, w // 4), max(1, h // 4)), Image.Resampling.BOX)
    small = small.filter(ImageFilter.GaussianBlur(radius / 4))
    return small.resize((w, h), Image.Resampling.BILINEAR)


def _composite_text(base: Image.Image, layer: Image.Image, *, shadow: int = 10) -> None:
    """Paste a transparent text layer onto ``base`` with a soft drop shadow."""
    alpha = layer.getchannel("A")
    sh = _soft(alpha, shadow).point(lambda a: a * 0.65)
    shadow_img = Image.new("RGBA", base.size, (4, 4, 20, 0))
    shadow_img.putalpha(sh)
    offset = max(2, shadow // 2)
    base.alpha_composite(shadow_img, (0, offset))
    base.alpha_composite(layer)


def _brand(draw: ImageDraw.ImageDraw, x: int, y: int, size: int) -> None:
    font = _font(size)
    draw.text((x, y), "Omni", font=font, fill=WHITE, anchor="ls")
    draw.text((x + font.getlength("Omni"), y), "Facts", font=font, fill=ORANGE, anchor="ls")


def _accent_disc(base: Image.Image, center: tuple[int, int], radius: int) -> None:
    cx, cy = center
    d = radius * 2
    fill = _vertical_gradient((d, d), YELLOW, ORANGE)

    def disc(draw: ImageDraw.ImageDraw, s: int) -> None:
        draw.ellipse((0, 0, d * s - 1, d * s - 1), fill=255)

    mask = _supersampled_mask((d, d), disc)
    # Glow behind the disc.
    glow = Image.new("RGBA", base.size, (*ORANGE, 0))
    glow_mask = Image.new("L", base.size, 0)
    gr = radius + radius // 5
    ImageDraw.Draw(glow_mask).ellipse((cx - gr, cy - gr, cx + gr, cy + gr), fill=90)
    glow.putalpha(_soft(glow_mask, radius // 4))
    base.alpha_composite(glow)
    disc_img = fill.convert("RGBA")
    disc_img.putalpha(mask)
    base.alpha_composite(disc_img, (cx - radius, cy - radius))

    def ring(draw: ImageDraw.ImageDraw, s: int) -> None:
        pad = 14 * s
        draw.ellipse((pad, pad, d * s - pad, d * s - pad), outline=255, width=4 * s)

    ring_mask = _supersampled_mask((d, d), ring).point(lambda a: a * 0.45)
    ring_img = Image.new("RGBA", (d, d), (*WHITE, 0))
    ring_img.putalpha(ring_mask)
    base.alpha_composite(ring_img, (cx - radius, cy - radius))


def _pill(
    base: Image.Image, box: tuple[int, int, int, int], fill: tuple[int, int, int, int]
) -> None:
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0

    def shape(draw: ImageDraw.ImageDraw, s: int) -> None:
        draw.rounded_rectangle((0, 0, w * s - 1, h * s - 1), radius=h * s // 2, fill=255)

    mask = _supersampled_mask((w, h), shape)
    if fill[3] < 255:
        mask = mask.point(lambda a: a * fill[3] // 255)
    tile = Image.new("RGBA", (w, h), fill[:3] + (0,))
    tile.putalpha(mask)
    base.alpha_composite(tile, (x0, y0))


# --- cards ----------------------------------------------------------------------

_MARGIN = 96  # keeps text inside the 5% Ken Burns crop and the TV safe area


def _canvas(glows: Iterable[tuple[float, float, float, RGB, float]],
            rings: Sequence[tuple[float, float, float]]) -> Image.Image:
    img = _background(WIDTH, HEIGHT, glows).convert("RGBA")
    _decorate(img, rings)
    return img


def _intro_card(title: str) -> Image.Image:
    img = _canvas(
        [(0.5, 0.42, 0.75, GLOW, 0.55), (0.1, 1.0, 0.5, ORANGE, 0.12)],
        [(0.86, 0.2, 0.32), (0.12, 0.85, 0.22), (0.93, 0.92, 0.12)],
    )
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    _brand(draw, _MARGIN, _MARGIN + 30, 44)

    block = fit_text(title, 1560, 440, max_size=128, min_size=64, max_lines=3)
    tag_font = _font(58)
    pill_h = 68
    gap1, gap2 = 56, 48
    total = pill_h + gap1 + block.height + gap2 + 70
    top = (HEIGHT - total) // 2 + 20

    # "TOP 10" pill
    pill_font = _font(36)
    label = "TOP 10"
    pw = round(pill_font.getlength(label)) + 80
    _pill(img, (WIDTH // 2 - pw // 2, top, WIDTH // 2 + pw // 2, top + pill_h), (*ORANGE, 255))
    draw.text((WIDTH // 2, top + pill_h // 2), label, font=pill_font, fill=NAVY, anchor="mm")

    y = top + pill_h + gap1
    _draw_block(draw, block, WIDTH // 2, y, WHITE, align="center")
    y += block.height + gap2
    draw.text((WIDTH // 2, y + 56), TAGLINE, font=tag_font, fill=YELLOW, anchor="ms")
    _composite_text(img, layer)
    return img.convert("RGB")


def _item_card(rank: int, headline: str, domain: str, count: int) -> Image.Image:
    img = _canvas(
        [(0.23, 0.52, 0.42, GLOW, 0.5), (0.85, 0.15, 0.5, PURPLE, 0.35)],
        [(0.23, 0.52, 0.36), (0.9, 0.85, 0.25), (0.62, 0.08, 0.1)],
    )
    center = (452, 560)
    radius = 250
    _accent_disc(img, center, radius)

    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    _brand(draw, _MARGIN, _MARGIN + 30, 44)

    # Countdown progress: one dot per item, 10 -> 1, current one highlighted.
    dot_r, step = 9, 34
    x_end = WIDTH - _MARGIN
    for i in range(count):
        r_here = count - i  # leftmost dot = #10
        x = x_end - (count - 1 - i) * step
        y = _MARGIN + 16
        if r_here == rank:
            draw.ellipse((x - dot_r - 4, y - dot_r - 4, x + dot_r + 4, y + dot_r + 4), fill=ORANGE)
        elif r_here > rank:
            draw.ellipse((x - dot_r, y - dot_r, x + dot_r, y + dot_r), fill=MUTED)
        else:
            draw.ellipse((x - dot_r, y - dot_r, x + dot_r, y + dot_r), outline=DIM, width=3)

    # Rank badge text.
    badge_label = f"#{rank}"
    badge = fit_text(badge_label, int(radius * 1.45), int(radius * 1.2), max_size=230,
                     min_size=80, max_lines=1)
    bdraw = ImageDraw.Draw(img)
    bdraw.text((center[0] + 4, center[1] + 6), badge_label, font=badge.font, fill=(150, 60, 0),
               anchor="mm")
    bdraw.text(center, badge_label, font=badge.font, fill=NAVY, anchor="mm")

    # Headline block, vertically centred on the badge.
    text_x = 820
    box_w = WIDTH - _MARGIN - text_x
    block = fit_text(headline, box_w, 560, max_size=112, min_size=56, max_lines=4)
    label_font = _font(34)
    label = f"FACT #{rank}"
    label_h = 34 + 36
    top = center[1] - (label_h + block.height) // 2
    draw.text((text_x, top + 34), label, font=label_font, fill=ORANGE, anchor="ls")
    draw.rectangle((text_x + label_font.getlength(label) + 24, top + 16,
                    text_x + label_font.getlength(label) + 144, top + 22), fill=ORANGE)
    _draw_block(draw, block, text_x, top + label_h, WHITE)

    if domain:
        src_font = _font(30, bold=False)
        draw.text((_MARGIN, HEIGHT - _MARGIN), f"Source: {domain}", font=src_font, fill=MUTED,
                  anchor="ls")
    _composite_text(img, layer)
    return img.convert("RGB")


def _outro_card() -> Image.Image:
    img = _canvas(
        [(0.5, 0.45, 0.7, GLOW, 0.5), (0.9, 0.0, 0.4, ORANGE, 0.1)],
        [(0.12, 0.22, 0.25), (0.88, 0.78, 0.3), (0.5, 1.02, 0.15)],
    )
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    _brand(draw, _MARGIN, _MARGIN + 30, 44)

    title = fit_text(SUBSCRIBE, 1500, 300, max_size=124, min_size=64, max_lines=2)
    q_font = _font(70)
    c_font = _font(42, bold=False)
    gap = 70
    total = title.height + gap + 80 + 40 + 60
    top = (HEIGHT - total) // 2
    _draw_block(draw, title, WIDTH // 2, top, WHITE, align="center")
    # Accent underline under the subscribe line.
    uy = top + title.height + 22
    draw.rounded_rectangle((WIDTH // 2 - 140, uy, WIDTH // 2 + 140, uy + 10), radius=5,
                           fill=ORANGE)
    y = top + title.height + gap + 70
    draw.text((WIDTH // 2, y), QUESTION, font=q_font, fill=YELLOW, anchor="ms")
    draw.text((WIDTH // 2, y + 90), COMMENTS, font=c_font, fill=MUTED, anchor="ms")
    _composite_text(img, layer)
    return img.convert("RGB")


# --- thumbnail --------------------------------------------------------------------


def _thumbnail_image(title: str) -> Image.Image:
    w, h = THUMB_WIDTH, THUMB_HEIGHT
    img = _background(w, h, [(0.78, 0.5, 0.45, GLOW, 0.6), (0.0, 0.0, 0.5, PURPLE, 0.3)])
    img = img.convert("RGBA")
    _decorate(img, [(0.78, 0.5, 0.42), (0.05, 0.95, 0.2)])

    center, radius = (1000, 380), 190
    _accent_disc(img, center, radius)
    bdraw = ImageDraw.Draw(img)
    bdraw.text((center[0], center[1] - 78), "TOP", font=_font(64), fill=NAVY, anchor="mm")
    bdraw.text((center[0], center[1] + 34), "10", font=_font(170), fill=NAVY, anchor="mm")

    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    _brand(draw, 56, 84, 40)
    block = fit_text(title, 720, 520, max_size=104, min_size=48, max_lines=4, spacing=1.08)
    top = 120 + (560 - block.height) // 2
    _draw_block(draw, block, 56, top, WHITE, stroke=6, stroke_fill=NAVY)
    _composite_text(img, layer, shadow=8)
    return img.convert("RGB")
