"""SRT -> ASS karaoke captions (no ffmpeg needed)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from omnifacts.captions import (
    MAX_LINE_CHARS,
    SrtCue,
    build_ass,
    cue_events,
    pages,
    parse_srt,
    split_times,
    syllables,
)

SRT = """1
00:00:00,000 --> 00:00:01,183
From down here,

2
00:00:01,183 --> 00:00:03,550
space looks calm and beautiful.

3
00:00:03,850 --> 00:00:09,310
But the closer scientists look at the night sky with their huge telescopes, the scarier
and stranger everything gets for all of us.
"""


def _ass_seconds(stamp: str) -> float:
    h, m, s = stamp.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def test_parse_srt() -> None:
    cues = parse_srt(SRT)
    assert len(cues) == 3
    assert cues[0] == SrtCue(0.0, 1.183, "From down here,")
    assert cues[2].text.startswith("But the closer") and cues[2].text.endswith("of us.")


@pytest.mark.parametrize(("word", "count"), [("a", 1), ("space", 1), ("beautiful", 3),
                                             ("telescope", 3), ("95%", 2), ("Güneş", 2)])
def test_syllables(word: str, count: int) -> None:
    assert syllables(word) == count


def test_split_times_cover_the_cue_exactly() -> None:
    words = "space looks calm and beautiful.".split()
    timed = split_times(1.18, 3.55, words)
    assert timed[0].start == 1.18 and timed[-1].end == 3.55
    for a, b in zip(timed, timed[1:]):
        assert a.end == b.start  # contiguous
    for w in timed:
        assert 1.18 <= w.start <= w.end <= 3.55
    # longer words get more time
    by_word = {w.word: w.end - w.start for w in timed}
    assert by_word["beautiful."] > by_word["and"]


def test_pages_respect_line_limits() -> None:
    words = ("But the closer scientists look at the night sky with their huge telescopes, "
             "the scarier and stranger everything gets for all of us.").split()
    screens = pages(words)
    assert len(screens) >= 2
    assert [w for s in screens for line in s for w in line] == words  # order kept, none lost
    for screen in screens:
        assert 1 <= len(screen) <= 2
        for line in screen:
            assert len(" ".join(line)) <= MAX_LINE_CHARS


def test_cue_events_word_times_add_up() -> None:
    cue = parse_srt(SRT)[2]
    screens = cue_events(cue)
    flat = [w for s in screens for line in s for w in line]
    assert flat[0].start == pytest.approx(3.85) and flat[-1].end == pytest.approx(9.31)
    assert sum(w.end - w.start for w in flat) == pytest.approx(9.31 - 3.85)


def test_build_ass(tmp_path: Path) -> None:
    srt = tmp_path / "subs.srt"
    srt.write_text(SRT, encoding="utf-8")
    out = build_ass(srt, tmp_path / "subs.ass", band=(0.80, 0.95))
    text = out.read_text(encoding="utf-8")
    assert "PlayResX: 1920" in text and "PlayResY: 1080" in text
    style = next(ln for ln in text.splitlines() if ln.startswith("Style: Caption,"))
    fields = style.split(",")
    assert fields[18] == "2"  # bottom centre
    assert fields[21] == "54"  # MarginV = 5 % of 1080: text ends at 95 % of the height
    events = [ln for ln in text.splitlines() if ln.startswith("Dialogue:")]
    assert len(events) >= 4  # the long third cue is split into several screens
    total_cs = 0
    for ev in events:
        parts = ev.split(",", 9)
        start, end = _ass_seconds(parts[1]), _ass_seconds(parts[2])
        body = parts[9]
        assert body.count("\\N") <= 1  # at most two lines
        kf = [int(v) for v in re.findall(r"\\kf(\d+)", body)]
        assert kf and sum(kf) == round((end - start) * 100)  # words fill the event exactly
        total_cs += sum(kf)
        # every word is reset to white when it has been spoken (only the active one glows)
        assert body.count("\\1c&H00FFFFFF") == len(kf)
    assert total_cs == round(1.18 * 100) + round((3.55 - 1.18) * 100) + round((9.31 - 3.85) * 100)


def test_build_ass_rejects_unknown_style(tmp_path: Path) -> None:
    srt = tmp_path / "s.srt"
    srt.write_text(SRT, encoding="utf-8")
    with pytest.raises(ValueError, match="unknown caption style"):
        build_ass(srt, tmp_path / "s.ass", style="nope")
    with pytest.raises(ValueError, match="band"):
        build_ass(srt, tmp_path / "s.ass", band=(0.9, 0.8))
