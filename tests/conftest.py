"""Shared fixtures: a minimal valid episode dict and a helper to write it."""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from omnifacts.episode import LANGS

REPO_ROOT = Path(__file__).resolve().parent.parent
# Legacy multi-language prototype (the old ep001, kept as a fixture; episodes/ep001 was
# rewritten as a new EN-only episode on 09.12.2026).
EP001_DIR = REPO_ROOT / "tests" / "fixtures" / "ep001"
EP002_DIR = REPO_ROOT / "episodes" / "ep002"


def _loc(prefix: str) -> dict[str, str]:
    return {lang: f"{prefix} ({lang})" for lang in LANGS}


def make_episode_dict() -> dict[str, Any]:
    """A small but fully valid episode. Items are deliberately out of order."""
    ranks = [3, 10, 1, 7, 5, 2, 9, 4, 8, 6]
    return {
        "id": "test001",
        "topic": "Test topic",
        "title": _loc("Title"),
        "description": _loc("Description"),
        "tags": {lang: ["facts", f"tag {lang}"] for lang in LANGS},
        "intro": _loc("Intro"),
        "items": [
            {
                "rank": r,
                "headline": _loc(f"Headline {r}"),
                "text": _loc(f"Text {r}"),
                "source": f"https://example.org/fact/{r}",
            }
            for r in ranks
        ],
        "outro": _loc("Outro"),
    }


@pytest.fixture
def episode_dict() -> dict[str, Any]:
    return copy.deepcopy(make_episode_dict())


@pytest.fixture
def write_episode(tmp_path: Path) -> Callable[[Any], Path]:
    """Write ``data`` as ``<tmp>/ep/episode.json`` and return the folder."""

    def _write(data: Any) -> Path:
        folder = tmp_path / "ep"
        folder.mkdir(exist_ok=True)
        (folder / "episode.json").write_text(
            json.dumps(data, ensure_ascii=False), encoding="utf-8"
        )
        return folder

    return _write
