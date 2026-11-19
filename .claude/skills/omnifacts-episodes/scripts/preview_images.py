"""Dry run of the image fetcher for episode image hints (no download).

Usage::

    .venv/bin/python .claude/skills/omnifacts-episodes/scripts/preview_images.py episodes/ep003 [...]

For every item (and the intro) it shows which NASA / Wikimedia Commons images
the hint would get: a URL hint -> the one licence-checked file it points to;
a text hint -> the query variants the fetcher tries and the top candidates
that pass the licence, people and relevance filters (same functions as
``omnifacts.assets``). Read the titles: if they are off-topic (food, paintings,
people) or fewer than 2, rewrite the hint. Pixel checks only run at render
time, so a listed image can still be dropped later.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from omnifacts import assets
from omnifacts.episode import load_episode

SHOW = 4
PAUSE = 1.5  # seconds between searches (Commons answers 429 when hammered)


def preview(hint: str, key: str) -> list[str]:
    run = assets._Run(key)  # noqa: SLF001 - read-only reuse of the fetcher internals
    if assets.is_url(hint):
        cands = assets._collect(lambda _q, r: assets.candidates_for_url(hint, r), hint, run, 1)
        return [f"[url] {c.provider}: {c.title} ({c.license})" for c in cands] or \
            [f"[url] NOTHING: {[r.reason for r in run.rejected]}"]
    out: list[str] = []
    seen: set[str] = set()
    for query in assets.search_queries(hint):
        cands = []
        for search in (assets.nasa_search, assets.commons_search):
            for attempt in range(3):
                errors = len(run.errors)
                time.sleep(PAUSE)
                got = assets._collect(search, query, run, assets.TOP_CANDIDATES)
                if len(run.errors) == errors:
                    cands += got
                    break
                time.sleep(30 * (attempt + 1))  # rate limited: back off and retry
        for c in assets.rank_candidates(cands, hint, run, assets.MIN_RELEVANCE):
            if c.source_url not in seen:
                seen.add(c.source_url)
                out.append(f"[{query}] {c.provider}: {c.title} ({c.license})")
        if len(out) >= SHOW:
            break
    return out[:SHOW]


def main(argv: list[str]) -> int:
    weak = 0
    for ep_dir in argv:
        ep = load_episode(Path(ep_dir))
        print(f"\n== {ep.id} — {ep.title['en']}")
        hints = [("intro", ep.intro_image)] + [(f"item{it.rank:02d}", it.image) for it in ep.items]
        for key, hint in hints:
            if not hint:
                print(f"  {key}: (no hint)")
                weak += 1
                continue
            lines = preview(hint, key)
            mark = "✓" if len(lines) >= 2 or (lines and lines[0].startswith("[url] ") and
                                                 "NOTHING" not in lines[0]) else "✗"
            weak += mark == "✗"
            print(f"  {mark} {key}: {hint!r}")
            for line in lines:
                print(f"      {line}")
    print(f"\n{weak} weak hint(s)")
    return 1 if weak else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
