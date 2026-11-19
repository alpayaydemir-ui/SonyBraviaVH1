"""Burned-in captions: SRT -> ASS with word-by-word karaoke highlight.

The narration has sentence-level cues only (no word timing), so each cue's
duration is split over its words in proportion to their estimated syllables
(plus a little per character). Every word is a ``\\kf`` karaoke span; the
word being spoken sweeps to the accent colour and turns back to white when
it is done, so only the active word is highlighted.

Layout: bold font with outline and shadow, at most 2 lines of ~32
characters, bottom-centred inside the caption band (a share of the frame
height, default 80 %..95 %). Longer cues are split into several events,
with the cue's time divided by word weight.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

PLAY_RES = (1920, 1080)
MAX_LINE_CHARS = 32
MAX_LINES = 2
FONTS_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"


@dataclass(frozen=True)
class CaptionStyle:
    font: str
    size: int  # px at 1080p
    primary: tuple[int, int, int]  # active (spoken) word
    secondary: tuple[int, int, int]  # every other word
    outline_color: tuple[int, int, int]
    outline: float
    shadow: float
    bold: bool = True
    uppercase: bool = False
    pop: float = 1.08  # active word scale (1.0 = no pop)


STYLES: dict[str, CaptionStyle] = {
    # Archivo Black ships in assets/fonts (OFL); libass falls back to a system
    # sans when it is missing.
    "default": CaptionStyle("Archivo Black", 64, (255, 206, 60), (255, 255, 255),
                            (0, 0, 0), 5.0, 3.0, bold=False),
    "classic": CaptionStyle("DejaVu Sans", 62, (255, 206, 60), (255, 255, 255),
                            (0, 0, 0), 4.5, 2.5, bold=True, pop=1.0),
}


@dataclass(frozen=True)
class SrtCue:
    start: float  # seconds
    end: float
    text: str


@dataclass(frozen=True)
class WordTiming:
    word: str
    start: float  # seconds, absolute
    end: float


# --- SRT ------------------------------------------------------------------------------

_TIME = re.compile(r"(\d+):(\d{2}):(\d{2})[,.](\d{1,3})")


def _seconds(stamp: str) -> float:
    m = _TIME.fullmatch(stamp.strip())
    if not m:
        raise ValueError(f"bad SRT timestamp {stamp!r}")
    h, mi, s, frac = m.groups()
    return int(h) * 3600 + int(mi) * 60 + int(s) + int(frac.ljust(3, "0")) / 1000


def parse_srt(text: str) -> list[SrtCue]:
    """Cues of an SRT file (blank-line separated blocks; index line optional)."""
    cues: list[SrtCue] = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").replace("﻿", "").strip()):
        lines = [ln for ln in block.split("\n") if ln.strip()]
        idx = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if idx is None:
            continue
        start_s, end_s = lines[idx].split("-->", 1)
        start, end = _seconds(start_s), _seconds(end_s.split()[0])
        body = " ".join(ln.strip() for ln in lines[idx + 1:])
        body = re.sub(r"<[^>]+>|\{[^}]*\}", "", body).strip()
        if body and end > start:
            cues.append(SrtCue(start, end, body))
    return cues


# --- word timing ------------------------------------------------------------------------

_VOWELS = re.compile(r"[aeiouyáéíóúàèìòùâêîôûãõäëïöüıAEIOUYÁÉÍÓÚÀÈÌÒÙÂÊÎÔÛÃÕÄËÏÖÜİ]+")


def syllables(word: str) -> int:
    """Rough syllable count (vowel groups; a silent final English 'e' is dropped).
    Numbers count one syllable per digit (roughly how they are spoken)."""
    digits = sum(ch.isdigit() for ch in word)
    letters = re.sub(r"[^\w]|\d|_", "", word)
    groups = len(_VOWELS.findall(letters))
    if groups > 1 and re.search(r"[^aeiouy]e$", letters.lower()):
        groups -= 1
    return max(1, groups + digits)


def word_weight(word: str) -> float:
    return syllables(word) + 0.08 * len(word)


def split_times(start: float, end: float, words: Sequence[str]) -> list[WordTiming]:
    """Divide ``start..end`` over ``words`` by :func:`word_weight`. Times are on the
    centisecond grid (ASS resolution) when ``start``/``end`` are; consecutive words
    touch and the last word ends exactly at ``end``."""
    if not words:
        return []
    weights = [word_weight(w) for w in words]
    total = sum(weights)
    out: list[WordTiming] = []
    acc = 0.0
    prev = start
    for i, (w, wt) in enumerate(zip(words, weights)):
        acc += wt
        stop = end if i == len(words) - 1 else start + round((end - start) * acc / total, 2)
        stop = min(max(stop, prev), end)
        out.append(WordTiming(w, prev, stop))
        prev = stop
    return out


def wrap_words(words: Sequence[str], max_chars: int = MAX_LINE_CHARS) -> list[list[str]]:
    """Greedy lines of at most ``max_chars`` (a longer single word gets its own line)."""
    lines: list[list[str]] = []
    cur: list[str] = []
    for w in words:
        if cur and len(" ".join([*cur, w])) > max_chars:
            lines.append(cur)
            cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    return lines


def _balance(words: Sequence[str], max_chars: int) -> list[list[str]]:
    """Two lines as even as possible (nicer than greedy for a short second line)."""
    if len(" ".join(words)) <= max_chars or len(words) < 2:
        return [list(words)]
    best: list[list[str]] | None = None
    best_diff = 10**9
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        if len(a) <= max_chars and len(b) <= max_chars and abs(len(a) - len(b)) < best_diff:
            best, best_diff = [list(words[:i]), list(words[i:])], abs(len(a) - len(b))
    return best or wrap_words(words, max_chars)


def pages(words: Sequence[str], max_chars: int = MAX_LINE_CHARS,
          max_lines: int = MAX_LINES) -> list[list[list[str]]]:
    """Group a cue's words into screens of at most ``max_lines`` lines, balanced."""
    lines = wrap_words(words, max_chars)
    if len(lines) <= max_lines:
        flat = [w for ln in lines for w in ln]
        return [_balance(flat, max_chars)] if len(lines) == 2 else [lines]
    # Several screens: spread the words evenly over the needed number of screens.
    n_pages = -(-len(lines) // max_lines)
    total = sum(len(w) + 1 for w in words)
    out: list[list[list[str]]] = []
    chunk: list[str] = []
    used = 0
    for w in words:
        chunk.append(w)
        used += len(w) + 1
        if len(out) < n_pages - 1 and used >= total * (len(out) + 1) / n_pages:
            out.append(wrap_words(chunk, max_chars))
            chunk = []
    if chunk:
        out.append(wrap_words(chunk, max_chars))
    # A screen that still needs more than max_lines lines is split further.
    final: list[list[list[str]]] = []
    for page in out:
        for i in range(0, len(page), max_lines):
            final.append(page[i:i + max_lines])
    return final


# --- ASS ----------------------------------------------------------------------------------


def _ass_color(rgb: tuple[int, int, int], alpha: int = 0) -> str:
    r, g, b = rgb
    return f"&H{alpha:02X}{b:02X}{g:02X}{r:02X}"


def _ass_time(sec: float) -> str:
    cs = max(0, round(sec * 100))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def _escape(word: str) -> str:
    return word.replace("\\", "\\\\").replace("{", "(").replace("}", ")")


def _header(style: CaptionStyle, band: tuple[float, float]) -> str:
    w, h = PLAY_RES
    margin_v = max(0, round(h * (1.0 - band[1])))
    return "\n".join([
        "[Script Info]",
        "; generated by omnifacts.captions",
        "ScriptType: v4.00+",
        f"PlayResX: {w}",
        f"PlayResY: {h}",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "YCbCr Matrix: TV.709",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Caption,{style.font},{style.size},{_ass_color(style.primary)},"
        f"{_ass_color(style.secondary)},{_ass_color(style.outline_color)},"
        f"{_ass_color((0, 0, 0), 0x60)},{-1 if style.bold else 0},0,0,0,100,100,0,0,"
        f"1,{style.outline:g},{style.shadow:g},2,120,120,{margin_v},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ])


def _event_text(lines: Sequence[Sequence[WordTiming]], style: CaptionStyle,
                event_start: float) -> str:
    """Karaoke text: per word ``{\\kf<cs>}`` plus a colour (and pop) reset when it ends."""
    parts: list[str] = []
    white = _ass_color(style.secondary)
    accent = _ass_color(style.primary)
    for li, line in enumerate(lines):
        words: list[str] = []
        for wt in line:
            cs = round((wt.end - wt.start) * 100)
            t0 = round((wt.start - event_start) * 1000)
            t1 = round((wt.end - event_start) * 1000)
            # Static values first: transforms of earlier words would otherwise carry on.
            tags = f"\\1c{accent}\\fscx100\\fscy100\\kf{cs}\\t({t1},{t1},\\1c{white})"
            if style.pop != 1.0:
                p = round(style.pop * 100)
                tags += (f"\\t({t0},{min(t0 + 80, t1)},\\fscx{p}\\fscy{p})"
                         f"\\t({t1},{t1 + 80},\\fscx100\\fscy100)")
            text = wt.word.upper() if style.uppercase else wt.word
            words.append(f"{{{tags}}}{_escape(text)}")
        parts.append(" ".join(words))
        if li < len(lines) - 1:
            parts.append("\\N")
    return "".join(parts)


def cue_events(cue: SrtCue, *, max_chars: int = MAX_LINE_CHARS,
               max_lines: int = MAX_LINES) -> list[list[list[WordTiming]]]:
    """Screens (lists of lines of timed words) for one cue; times cover the cue exactly."""
    words = cue.text.split()
    start, end = round(cue.start, 2), round(cue.end, 2)
    timed = split_times(start, end, words)
    out: list[list[list[WordTiming]]] = []
    i = 0
    for page in pages(words, max_chars, max_lines):
        screen: list[list[WordTiming]] = []
        for line in page:
            screen.append(timed[i:i + len(line)])
            i += len(line)
        out.append(screen)
    return out


def build_ass(srt: Path, out: Path, *, style: str = "default",
              band: tuple[float, float] = (0.80, 0.95)) -> Path:
    """SRT -> ASS with word-by-word karaoke (``\\kf``) highlight.

    Word times are estimated from syllables/characters (the cues carry no word
    timing) and always add up to the cue duration. At most 2 lines of ~32
    characters per screen; longer cues become several screens. Text sits
    bottom-centred with its baseline at ``band[1]`` of the frame height. ``style``
    is a key of :data:`STYLES`.
    """
    if style not in STYLES:
        raise ValueError(f"unknown caption style {style!r} (known: {', '.join(STYLES)})")
    top, bottom = band
    if not 0.0 <= top < bottom <= 1.0:
        raise ValueError(f"band must be 0 <= top < bottom <= 1, got {band!r}")
    st = STYLES[style]
    cues = parse_srt(Path(srt).read_text(encoding="utf-8-sig"))
    lines = [_header(st, band)]
    for cue in cues:
        for screen in cue_events(cue):
            flat = [w for line in screen for w in line]
            if not flat:
                continue
            s, e = flat[0].start, flat[-1].end
            if e <= s:
                continue
            lines.append(f"Dialogue: 0,{_ass_time(s)},{_ass_time(e)},Caption,,0,0,0,,"
                         f"{_event_text(screen, st, s)}")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out
