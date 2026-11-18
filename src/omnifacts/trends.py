"""YouTube trend research for a topic, via ``yt-dlp`` search metadata.

Usage::

    python -m omnifacts.trends "<topic>" [--queries N] [--per-query 40] [--out research/]

Only search metadata is fetched (``--flat-playlist -j``); nothing is
downloaded. Parsing and report generation are pure functions so they can be
tested with fake JSON lines; only :func:`run_search` touches the network.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import sys
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

TOP_N = 30
MIN_QUERIES = 4
MAX_QUERIES = 8
DEFAULT_QUERIES = 6
DEFAULT_PER_QUERY = 40
TITLE_MAX = 100

_QUERY_TEMPLATES: tuple[str, ...] = (
    "{t} facts",
    "top 10 {t} facts",
    "{t} facts you didn't know",
    "scary {t} facts",
    "mind blowing {t} facts",
    "terrifying facts about {t}",
    "{t} facts documentary",
    "things you didn't know about {t}",
)

_STOPWORDS = frozenset(
    """a an and are as at be but by can do does for from has have how i if in into is it
    its of on or our so than that the their them then there these this those to us was
    we were what when where which who why will with you your vs ft about""".split()
)

# Title patterns worth counting (label, regex). Case-insensitive.
_PATTERNS: tuple[tuple[str, str], ...] = (
    ("number list (e.g. '10 ...')", r"\b\d{1,3}\s+\w+"),
    ("'top N'", r"\btop\s+\d+"),
    ("'facts'", r"\bfacts?\b"),
    ("'you didn't know' / 'you never knew'", r"\byou (didn'?t|never|don'?t) know|never knew"),
    ("fear words (scary/terrifying/creepy/disturbing)",
     r"\b(scary|terrifying|creepy|disturbing|horrifying|frightening)\b"),
    ("awe words (mind-blowing/amazing/insane/crazy)",
     r"\b(mind[- ]?blowing|amazing|insane|crazy|incredible|unbelievable)\b"),
    ("'actually' / 'really'", r"\b(actually|really)\b"),
    ("question title ('?')", r"\?"),
    ("ALL-CAPS word", r"\b[A-Z]{4,}\b"),
    ("'will/would ...' hypothetical", r"\b(what if|would happen|will happen)\b"),
)


@dataclass(frozen=True)
class Video:
    id: str
    title: str
    channel: str
    views: int | None
    duration: float | None  # seconds
    url: str


# --- pure helpers ----------------------------------------------------------


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "topic"


def build_queries(topic: str, n: int = DEFAULT_QUERIES) -> list[str]:
    """Return ``n`` (clamped to 4..8) search variations for ``topic``."""
    topic = " ".join(topic.split())
    if not topic:
        raise ValueError("topic must not be empty")
    n = max(MIN_QUERIES, min(MAX_QUERIES, n))
    return [tpl.format(t=topic) for tpl in _QUERY_TEMPLATES[:n]]


def parse_search_output(lines: Iterable[str]) -> list[Video]:
    """Parse ``yt-dlp -j --flat-playlist`` output (one JSON object per line).

    Blank/invalid lines and entries without an id or title are skipped.
    """
    videos: list[Video] = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        vid, title = data.get("id"), data.get("title")
        if not isinstance(vid, str) or not vid or not isinstance(title, str) or not title:
            continue
        views = data.get("view_count")
        duration = data.get("duration")
        channel = data.get("channel") or data.get("uploader") or "?"
        url = data.get("url") or data.get("webpage_url")
        if not isinstance(url, str) or not url.startswith("http"):
            url = f"https://www.youtube.com/watch?v={vid}"
        videos.append(
            Video(
                id=vid,
                title=title.strip(),
                channel=str(channel),
                views=views if isinstance(views, int) and not isinstance(views, bool) else None,
                duration=float(duration)
                if isinstance(duration, (int, float)) and not isinstance(duration, bool)
                else None,
                url=url,
            )
        )
    return videos


def dedupe(videos: Iterable[Video]) -> list[Video]:
    """Keep one entry per video id (the one with the highest view count)."""
    best: dict[str, Video] = {}
    for v in videos:
        old = best.get(v.id)
        if old is None or (v.views or 0) > (old.views or 0):
            best[v.id] = v
    return list(best.values())


def rank_by_views(videos: Iterable[Video], limit: int = TOP_N) -> list[Video]:
    return sorted(videos, key=lambda v: (-(v.views or 0), v.title))[:limit]


def format_duration(seconds: float | None) -> str:
    if seconds is None:
        return "?"
    total = int(round(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def format_views(views: int | None) -> str:
    if views is None:
        return "?"
    if views >= 1_000_000:
        return f"{views / 1_000_000:.1f}M"
    if views >= 1_000:
        return f"{views / 1_000:.0f}K"
    return str(views)


def word_counts(titles: Iterable[str], exclude: Iterable[str] = ()) -> Counter[str]:
    """Count title words (lower-case, no stopwords, no pure numbers, no ``exclude``)."""
    skip = _STOPWORDS | {w.lower() for w in exclude}
    counts: Counter[str] = Counter()
    for title in titles:
        for word in re.findall(r"[a-zA-Z][a-zA-Z'\-]+", title.lower()):
            word = word.strip("'-")
            if len(word) > 2 and word not in skip:
                counts[word] += 1
    return counts


def bigram_counts(titles: Iterable[str]) -> Counter[str]:
    counts: Counter[str] = Counter()
    for title in titles:
        words = [w for w in re.findall(r"[a-z0-9']+", title.lower()) if w]
        for a, b in zip(words, words[1:]):
            if a in _STOPWORDS and b in _STOPWORDS:
                continue
            counts[f"{a} {b}"] += 1
    return counts


def pattern_counts(titles: Sequence[str]) -> list[tuple[str, int]]:
    result = []
    for label, rx in _PATTERNS:
        flags = 0 if label.startswith("ALL-CAPS") else re.IGNORECASE
        hits = sum(1 for t in titles if re.search(rx, t, flags))
        result.append((label, hits))
    return result


def suggest_titles(topic: str, counts: Counter[str], n: int = 5) -> list[str]:
    """Rule-based OmniFacts title ideas built from the strongest patterns.

    Picks the most frequent fear/awe adjective seen in titles (fallbacks
    otherwise) and fills fixed templates. No text is copied from videos.
    """
    t = " ".join(topic.split())
    tt = t.title()
    fear = next(
        (w for w, _ in counts.most_common()
         if w in {"scary", "terrifying", "creepy", "disturbing", "horrifying"}),
        "terrifying",
    ).title()
    awe = next(
        (w for w, _ in counts.most_common()
         if w in {"mind-blowing", "amazing", "insane", "crazy", "incredible", "unbelievable"}),
        "mind-blowing",
    ).title()
    candidates = [
        f"10 {fear} Facts About {tt}",
        f"10 {awe} {tt} Facts You Didn't Know",
        f"10 {tt} Facts That Sound Fake (But Are True)",
        f"{tt} Is Scarier Than You Think: 10 Facts",
        f"Top 10 {tt} Facts Nobody Told You",
        f"10 Facts About {tt} That Will Change How You See It",
    ]
    seen: set[str] = set()
    out: list[str] = []
    for c in candidates:
        if c.lower() not in seen and len(c) <= TITLE_MAX:
            seen.add(c.lower())
            out.append(c)
    return out[:n]


def _md_escape(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def build_report(
    topic: str,
    queries: Sequence[str],
    videos: Sequence[Video],
    today: date,
    top_n: int = TOP_N,
) -> str:
    """Render the Markdown report for already-fetched (possibly duplicated) videos."""
    unique = dedupe(videos)
    top = rank_by_views(unique, top_n)
    titles = [v.title for v in unique]
    durations = [v.duration for v in top if v.duration]
    all_durations = [v.duration for v in unique if v.duration]
    words = word_counts(titles, exclude=topic.split())
    lines = [
        f"# Trend report: {topic}",
        "",
        f"- Date: {today.isoformat()}",
        f"- Queries ({len(queries)}): " + ", ".join(f"`{q}`" for q in queries),
        f"- Results: {len(videos)} total, {len(unique)} unique videos",
        "- Source: YouTube search metadata via `yt-dlp --flat-playlist -j` (nothing downloaded)",
        "",
        f"## Top {len(top)} by views",
        "",
        "| # | Views | Length | Channel | Title |",
        "|---|------:|------:|---------|-------|",
    ]
    for i, v in enumerate(top, 1):
        lines.append(
            f"| {i} | {format_views(v.views)} | {format_duration(v.duration)} "
            f"| {_md_escape(v.channel)} | [{_md_escape(v.title)}]({v.url}) |"
        )
    lines += ["", "## Length", ""]
    for label, ds in ((f"Top {len(top)}", durations), ("All unique", all_durations)):
        if ds:
            lines.append(
                f"- {label}: mean {format_duration(statistics.mean(ds))}, "
                f"median {format_duration(statistics.median(ds))} ({len(ds)} with length)"
            )
        else:
            lines.append(f"- {label}: no length data")
    lines += ["", "## Most frequent title words", "", "(topic words and stopwords excluded)", ""]
    lines.append(", ".join(f"{w} ({c})" for w, c in words.most_common(25)) or "-")
    lines += ["", "## Most frequent word pairs", ""]
    pairs = [(p, c) for p, c in bigram_counts(titles).most_common(15) if c > 1]
    lines.append(", ".join(f"\"{p}\" ({c})" for p, c in pairs) or "-")
    lines += ["", "## Title patterns", "", "| Pattern | Titles | Share |", "|---|---:|---:|"]
    for label, hits in pattern_counts(titles):
        share = f"{100 * hits / len(titles):.0f}%" if titles else "-"
        lines.append(f"| {label} | {hits} | {share} |")
    lines += ["", "## 5 title ideas for OmniFacts", "", "(rule-based from the patterns above)", ""]
    lines += [f"{i}. {t}" for i, t in enumerate(suggest_titles(topic, words), 1)]
    lines.append("")
    return "\n".join(lines)


# --- side effects ----------------------------------------------------------


def run_search(query: str, per_query: int, timeout: float = 180) -> list[Video]:
    """Run one yt-dlp metadata search (network). Returns [] on failure."""
    cmd = [
        "yt-dlp", "--flat-playlist", "-j", "--no-warnings", "--skip-download",
        f"ytsearch{per_query}:{query}",
    ]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"warning: search {query!r} failed: {exc}", file=sys.stderr)
        return []
    if proc.returncode != 0:
        print(f"warning: yt-dlp exit {proc.returncode} for {query!r}", file=sys.stderr)
    return parse_search_output(proc.stdout.splitlines())


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m omnifacts.trends", description=__doc__)
    parser.add_argument("topic")
    parser.add_argument("--queries", type=int, default=DEFAULT_QUERIES,
                        help=f"number of search variations ({MIN_QUERIES}-{MAX_QUERIES})")
    parser.add_argument("--per-query", type=int, default=DEFAULT_PER_QUERY)
    parser.add_argument("--out", type=Path, default=Path("research"))
    args = parser.parse_args(argv)
    if args.per_query < 1:
        parser.error("--per-query must be >= 1")
    try:
        queries = build_queries(args.topic, args.queries)
    except ValueError as exc:
        parser.error(str(exc))
    videos: list[Video] = []
    for q in queries:
        found = run_search(q, args.per_query)
        print(f"{q!r}: {len(found)} results", file=sys.stderr)
        videos.extend(found)
    if not videos:
        print("error: no results (is yt-dlp installed and online?)", file=sys.stderr)
        return 1
    today = date.today()
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{slugify(args.topic)}-{today.isoformat()}.md"
    path.write_text(build_report(args.topic, queries, videos, today), encoding="utf-8")
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
