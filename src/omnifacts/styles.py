"""Visual styles for the OmniFacts cards, overlays and thumbnails.

Every style is derived from the ``ui-ux-pro-max`` design data
(``data/styles.csv``, ``data/colors.csv``, ``data/typography.csv``); the
source rows are quoted in the comments. All fonts live in ``assets/fonts/``
and are SIL Open Font License 1.1 (Google Fonts, licence file next to each).

The shared design rules (from the ``canvas-design`` principles): a limited,
intentional palette per style, one loud accent, big type, generous margins,
nothing overlapping, and readability from a *local* backing shape (box,
tag, hard or soft shadow) instead of darkening the whole frame.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

RGB = tuple[int, int, int]

FONTS_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"

Shape = Literal["block", "slant", "hud", "glass", "brutal"]
Backdrop = Literal["blocks", "rays", "grid", "mesh", "dots"]


@dataclass(frozen=True)
class FontSpec:
    """A font file under ``assets/fonts`` plus an optional variable-font weight."""

    file: str  # relative to FONTS_DIR
    weight: int | None = None  # for variable fonts (``wght`` axis)

    @property
    def path(self) -> Path:
        return FONTS_DIR / self.file


@dataclass(frozen=True)
class Style:
    name: str
    label: str  # human readable, for the style board
    source: str  # ui-ux-pro-max rows this style is derived from
    # Typography
    heading: FontSpec  # badge, headline, thumbnail words
    body: FontSpec  # labels, brand, small text
    uppercase: bool  # headlines in capitals
    tracking: float  # extra letter spacing for small labels (em)
    # Palette
    accent: RGB  # loud colour: badge, "Facts", progress
    accent2: RGB  # second colour: tags, stripes, glows
    accent3: RGB  # third colour: backdrop and details
    ink: RGB  # darkest colour (outlines, text on light fills)
    box_fill: RGB  # headline box
    box_text: RGB  # headline text on box_fill
    badge_fill: RGB
    badge_text: RGB
    tag_fill: RGB  # small label ("FACT #7", "TOP 10")
    tag_text: RGB
    backdrop: tuple[RGB, ...]  # colours of the generated background (no photo)
    backdrop_kind: Backdrop
    # Shapes
    shape: Shape
    radius: int  # corner radius of boxes (px at 1080p)
    outline: RGB | None  # box/badge outline colour
    outline_width: int
    hard_shadow: int  # offset of a flat 45° shadow (0 = soft shadow instead)
    box_alpha: int = 255  # opacity of the headline box (kept >= 235: contrast)
    # Photo grade (never darker than the source)
    saturation: float = 1.15
    contrast: float = 1.06
    vibrance: float = 0.25  # extra saturation for dull pixels (0..1)
    brightness: float = 1.04
    light_leak: float = 0.18  # strength of the accent-coloured screen glow


# --- the styles -------------------------------------------------------------------

STYLES: dict[str, Style] = {
    # styles.csv #6 "Vibrant & Block-based": bold, energetic, block layout,
    #   geometric shapes, high colour contrast, duotone, large type.
    #   Primary: Electric Purple #BF00FF, Vivid Pink #FF1493, Bright Cyan #00FFFF,
    #   Sunburst #FFAA00; secondary Lime #CCFF00, Shocking Pink #FF006E.
    # colors.csv #13 "Gaming": #7C3AED purple, #F43F5E rose action, bg #0F0F23.
    # typography.csv #37 "Gaming Bold": Russo One / Chakra Petch.
    "vibrant-block": Style(
        name="vibrant-block",
        label="Vibrant & Block-based",
        source="styles.csv #6; colors.csv #13 Gaming; typography.csv #37 Gaming Bold",
        heading=FontSpec("russoone/RussoOne-Regular.ttf"),
        body=FontSpec("chakrapetch/ChakraPetch-Bold.ttf"),
        uppercase=False,
        tracking=0.04,
        accent=(255, 170, 0),  # Sunburst
        accent2=(255, 20, 147),  # Vivid Pink
        accent3=(0, 229, 255),  # Bright Cyan (slightly deeper for the backdrop)
        ink=(15, 15, 35),  # Gaming bg #0F0F23
        box_fill=(124, 58, 237),  # Gaming purple #7C3AED
        box_text=(255, 255, 255),
        badge_fill=(255, 170, 0),
        badge_text=(15, 15, 35),
        tag_fill=(255, 20, 147),
        tag_text=(15, 15, 35),  # white on pink is only 3.6:1
        backdrop=((124, 58, 237), (255, 20, 147), (0, 229, 255), (255, 170, 0)),
        backdrop_kind="blocks",
        shape="block",
        radius=18,
        outline=None,
        outline_width=0,
        hard_shadow=0,
        saturation=1.2,
        contrast=1.08,
        light_leak=0.22,
    ),
    # styles.csv #48 "Kinetic Typography": text as the main visual, oversized
    #   hero text, high contrast, bold colours for emphasis.
    # styles.csv #47 "Exaggerated Minimalism": black/white + single vibrant accent,
    #   font-weight 900, tight letter spacing.
    # typography.csv #57 "Gen Z Brutal": Anton / (Epilogue) - "loud, shouty, bold";
    #   body from typography.csv #3 "Tech Startup": Space Grotesk.
    "kinetic-type": Style(
        name="kinetic-type",
        label="Kinetic Typography",
        source="styles.csv #48 + #47; typography.csv #57 Gen Z Brutal, #3 Tech Startup",
        heading=FontSpec("anton/Anton-Regular.ttf"),
        body=FontSpec("spacegrotesk/SpaceGrotesk[wght].ttf", 700),
        uppercase=True,
        tracking=0.08,
        accent=(255, 229, 0),  # single loud yellow
        accent2=(255, 0, 110),  # Shocking Pink #FF006E (emphasis)
        accent3=(255, 255, 255),
        ink=(10, 10, 10),
        box_fill=(10, 10, 10),
        box_text=(255, 255, 255),
        badge_fill=(255, 229, 0),
        badge_text=(10, 10, 10),
        tag_fill=(255, 0, 110),
        tag_text=(10, 10, 10),  # white on pink is only 3.8:1
        backdrop=((255, 229, 0), (255, 0, 110), (20, 20, 20)),
        backdrop_kind="rays",
        shape="slant",
        radius=0,
        outline=None,
        outline_width=0,
        hard_shadow=0,
        saturation=1.18,
        contrast=1.1,
        light_leak=0.12,
    ),
    # styles.csv #51 "HUD / Sci-Fi FUI": thin lines, neon cyan/blue on black,
    #   technical markers, decorative brackets, glow. Neon Cyan #00FFFF,
    #   Holographic Blue #0080FF, Alert Red #FF0000; transparent black, grid #333.
    # colors.csv #89 "Space Tech / Aerospace": bg #0B0B10, launch blue #3B82F6.
    # typography.csv #36 "Crypto/Web3": Orbitron; body Chakra Petch (#37).
    "hud-scifi": Style(
        name="hud-scifi",
        label="HUD / Sci-Fi FUI",
        source="styles.csv #51; colors.csv #89 Space Tech; typography.csv #36 + #37",
        heading=FontSpec("orbitron/Orbitron[wght].ttf", 900),
        body=FontSpec("chakrapetch/ChakraPetch-SemiBold.ttf"),
        uppercase=True,
        tracking=0.18,
        accent=(0, 255, 255),  # Neon Cyan
        accent2=(255, 64, 64),  # Alert Red, softened a touch for video
        accent3=(0, 128, 255),  # Holographic Blue
        ink=(11, 11, 16),  # #0B0B10
        box_fill=(11, 14, 24),
        box_text=(255, 255, 255),
        badge_fill=(0, 255, 255),
        badge_text=(11, 11, 16),
        tag_fill=(255, 64, 64),
        tag_text=(11, 11, 16),  # white on red is only 3.5:1
        backdrop=((0, 128, 255), (0, 255, 255), (255, 64, 64), (11, 11, 16)),
        backdrop_kind="grid",
        shape="hud",
        radius=0,
        outline=(0, 255, 255),
        outline_width=3,
        hard_shadow=0,
        box_alpha=240,
        saturation=1.15,
        contrast=1.08,
        light_leak=0.16,
    ),
    # styles.csv #65 "Gradient Mesh / Aurora Evolved": multi-colour mesh gradients,
    #   aurora, iridescent. Cyan #00FFFF, Magenta #FF00FF, Yellow #FFFF00,
    #   Blue #0066FF, Green #00FF66.  styles.csv #10 "Aurora UI": Blue->Purple->
    #   Pink->Teal, luminous.  typography.csv #3 "Tech Startup": Space Grotesk.
    "aurora": Style(
        name="aurora",
        label="Gradient Mesh / Aurora",
        source="styles.csv #65 + #10; typography.csv #3 Tech Startup",
        heading=FontSpec("spacegrotesk/SpaceGrotesk[wght].ttf", 700),
        body=FontSpec("spacegrotesk/SpaceGrotesk[wght].ttf", 700),
        uppercase=False,
        tracking=0.06,
        accent=(0, 255, 102),  # Green #00FF66
        accent2=(255, 0, 255),  # Magenta
        accent3=(0, 102, 255),  # Blue #0066FF
        ink=(16, 10, 48),
        box_fill=(26, 16, 74),  # deep violet "glass", nearly opaque
        box_text=(255, 255, 255),
        badge_fill=(0, 255, 102),
        badge_text=(16, 10, 48),
        tag_fill=(255, 0, 255),
        tag_text=(16, 10, 48),
        backdrop=((0, 102, 255), (255, 0, 255), (0, 255, 255), (0, 255, 102),
                  (128, 0, 255)),
        backdrop_kind="mesh",
        shape="glass",
        radius=36,
        outline=(255, 255, 255),
        outline_width=2,
        hard_shadow=0,
        box_alpha=238,
        saturation=1.2,
        contrast=1.05,
        light_leak=0.24,
    ),
    # styles.csv #38 "Neubrutalism": hard black borders (3px+), bright pop colours,
    #   no gradients, hard offset shadows, sharp corners. #FFEB3B yellow,
    #   #FF5252 red, #2196F3 blue, #000000 borders.
    # typography.csv #53 "Neubrutalist Bold": Lexend Mega (labels, badge);
    #   headlines in Archivo Black (Lexend Mega is too wide for 3-line headlines).
    "neubrutal": Style(
        name="neubrutal",
        label="Neubrutalism",
        source="styles.csv #38; typography.csv #53 Neubrutalist Bold",
        heading=FontSpec("archivoblack/ArchivoBlack-Regular.ttf"),
        body=FontSpec("lexendmega/LexendMega[wght].ttf", 800),
        uppercase=False,
        tracking=0.0,
        accent=(255, 235, 59),  # #FFEB3B
        accent2=(255, 82, 82),  # #FF5252
        accent3=(33, 150, 243),  # #2196F3
        ink=(0, 0, 0),
        box_fill=(255, 255, 255),
        box_text=(0, 0, 0),
        badge_fill=(255, 235, 59),
        badge_text=(0, 0, 0),
        tag_fill=(255, 82, 82),
        tag_text=(0, 0, 0),
        backdrop=((33, 150, 243), (255, 235, 59), (255, 82, 82), (255, 255, 255)),
        backdrop_kind="dots",
        shape="brutal",
        radius=10,
        outline=(0, 0, 0),
        outline_width=6,
        hard_shadow=14,
        saturation=1.18,
        contrast=1.08,
        light_leak=0.1,
    ),
}

DEFAULT_STYLE = "vibrant-block"

# Topic keywords -> style. First match wins; anything else gets DEFAULT_STYLE.
_TOPIC_STYLES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("space", "universe", "planet", "galaxy", "star", "nasa", "cosmos", "astronom",
      "black hole", "moon", "mars", "robot", "ai ", "technolog", "future", "computer"),
     "hud-scifi"),
    (("ocean", "sea", "deep", "aurora", "weather", "light", "colour", "color",
      "music", "dream", "brain", "sleep"),
     "aurora"),
    (("food", "animal", "dog", "cat", "kids", "fun", "weird", "funny", "game"),
     "neubrutal"),
    (("history", "war", "myth", "record", "money", "world", "country", "body"),
     "kinetic-type"),
)


def get_style(name: str) -> Style:
    try:
        return STYLES[name]
    except KeyError:
        raise ValueError(f"unknown style {name!r}; expected one of {sorted(STYLES)}") from None


def style_for_topic(topic: str) -> str:
    """Style name for an episode topic, e.g. ``"10 Facts About Space"`` -> ``"hud-scifi"``."""
    text = f" {topic.lower()} "
    for keywords, style in _TOPIC_STYLES:
        if any(k in text for k in keywords):
            return style
    return DEFAULT_STYLE
