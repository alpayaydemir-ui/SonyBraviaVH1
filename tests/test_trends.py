"""Offline tests for omnifacts.trends (no yt-dlp, no network)."""

from __future__ import annotations

import json
import subprocess
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from omnifacts import trends
from omnifacts.trends import (
    Video,
    build_queries,
    build_report,
    dedupe,
    format_duration,
    format_views,
    parse_search_output,
    rank_by_views,
    slugify,
    suggest_titles,
    word_counts,
)


def _line(vid: str, title: str, views: Any = 1000, duration: Any = 600, **extra: Any) -> str:
    data = {"id": vid, "title": title, "view_count": views, "duration": duration,
            "channel": f"Chan {vid}", "url": f"https://www.youtube.com/watch?v={vid}"}
    data.update(extra)
    return json.dumps(data)


FAKE = [
    _line("a", "10 Terrifying Facts About Space", views=5_000_000, duration=720),
    _line("b", "Mind-Blowing Space Facts You Didn't Know", views=2_500_000, duration=600),
    "",
    "not json at all",
    "[1, 2]",
    json.dumps({"id": "", "title": "no id"}),
    json.dumps({"id": "x"}),
    _line("c", "Top 10 SCARY Space Facts", views=None, duration=None),
    _line("a", "10 Terrifying Facts About Space", views=5_100_000, duration=720),
    _line("d", "What is a black hole?", views=900, duration=3725.4, url=None),
]


def test_build_queries_default_and_clamp() -> None:
    qs = build_queries("  deep   space ")
    assert len(qs) == trends.DEFAULT_QUERIES
    assert qs[0] == "deep space facts"
    assert "top 10 deep space facts" in qs
    assert "scary deep space facts" in qs
    assert len(build_queries("x", 1)) == 4
    assert len(build_queries("x", 99)) == 8
    assert len(set(build_queries("x", 8))) == 8


def test_build_queries_empty_topic() -> None:
    with pytest.raises(ValueError):
        build_queries("   ")


def test_parse_search_output_skips_bad_lines() -> None:
    videos = parse_search_output(FAKE)
    assert [v.id for v in videos] == ["a", "b", "c", "a", "d"]
    c = videos[2]
    assert c.views is None and c.duration is None
    d = videos[4]
    assert d.url == "https://www.youtube.com/watch?v=d"
    assert d.duration == pytest.approx(3725.4)
    assert videos[0].channel == "Chan a"


def test_parse_uses_uploader_fallback() -> None:
    line = json.dumps({"id": "z", "title": "T", "uploader": "Up"})
    (v,) = parse_search_output([line])
    assert v.channel == "Up" and v.views is None


def test_dedupe_and_rank() -> None:
    unique = dedupe(parse_search_output(FAKE))
    assert sorted(v.id for v in unique) == ["a", "b", "c", "d"]
    a = next(v for v in unique if v.id == "a")
    assert a.views == 5_100_000
    ranked = rank_by_views(unique, limit=3)
    assert [v.id for v in ranked] == ["a", "b", "d"]


@pytest.mark.parametrize(
    ("seconds", "expected"), [(None, "?"), (59.6, "1:00"), (600, "10:00"), (3725, "1:02:05")]
)
def test_format_duration(seconds: float | None, expected: str) -> None:
    assert format_duration(seconds) == expected


@pytest.mark.parametrize(
    ("views", "expected"), [(None, "?"), (950, "950"), (12_400, "12K"), (23_200_000, "23.2M")]
)
def test_format_views(views: int | None, expected: str) -> None:
    assert format_views(views) == expected


def test_slugify() -> None:
    assert slugify("Deep Space!") == "deep-space"
    assert slugify("???") == "topic"


def test_word_counts_excludes_stopwords_numbers_and_topic() -> None:
    counts = word_counts(["10 Terrifying Facts About Space", "Scary space facts"], ["space"])
    assert counts["facts"] == 2
    assert counts["terrifying"] == 1
    assert "space" not in counts and "about" not in counts and "10" not in counts


def test_suggest_titles_uses_seen_adjective() -> None:
    titles = suggest_titles("black holes", word_counts(["creepy creepy facts"]))
    assert len(titles) == 5
    assert titles[0] == "10 Creepy Facts About Black Holes"
    assert all(len(t) <= 100 for t in titles)
    assert len(set(titles)) == 5


def test_suggest_titles_fallback() -> None:
    assert suggest_titles("space", word_counts([]))[0] == "10 Terrifying Facts About Space"


def test_build_report_contents() -> None:
    videos = parse_search_output(FAKE)
    report = build_report("space", ["space facts", "scary space facts"], videos, date(2026, 1, 2))
    assert report.startswith("# Trend report: space")
    assert "2026-01-02" in report
    assert "5 total, 4 unique" in report
    assert "## Top 4 by views" in report
    # highest views first, URL present
    first_row = next(line for line in report.splitlines() if line.startswith("| 1 |"))
    assert "5.1M" in first_row and "https://www.youtube.com/watch?v=a" in first_row
    assert "median" in report and "mean" in report
    assert "## 5 title ideas for OmniFacts" in report
    assert "1. 10 Terrifying Facts About Space" in report
    assert "terrifying" in report


def test_build_report_escapes_pipes_and_handles_no_durations() -> None:
    videos = [Video("p", "A | B", "Ch|an", 10, None, "https://y/p")]
    report = build_report("space", ["q"], videos, date(2026, 1, 1))
    assert "A \\| B" in report and "Ch\\|an" in report
    assert "no length data" in report


def test_main_writes_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="\n".join(FAKE), stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    rc = trends.main(["Deep Space", "--queries", "4", "--per-query", "5", "--out", str(tmp_path)])
    assert rc == 0
    assert len(calls) == 4
    assert calls[0][0] == "yt-dlp"
    assert "--flat-playlist" in calls[0] and "-j" in calls[0]
    assert calls[0][-1] == "ytsearch5:Deep Space facts"
    files = list(tmp_path.glob("deep-space-*.md"))
    assert len(files) == 1
    assert "# Trend report: Deep Space" in files[0].read_text(encoding="utf-8")
    assert str(files[0]) in capsys.readouterr().out


def test_main_no_results(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def failing_run(cmd: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError("yt-dlp")

    monkeypatch.setattr(subprocess, "run", failing_run)
    assert trends.main(["space", "--out", str(tmp_path)]) == 1
    assert not list(tmp_path.iterdir())
