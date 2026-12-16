"""tools/mag90 (90s Magazine Quiz template): every spec makes a valid external Short."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from omnifacts.check import check_episode
from omnifacts.episode import load_episode

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("mag90", ROOT / "tools" / "mag90" / "mag90.py")
mag90 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mag90)
SPECS = sorted(p.stem for p in (ROOT / "tools" / "mag90" / "specs").glob("ep*.json"))


@pytest.mark.parametrize("ep", SPECS)
def test_spec_makes_a_passing_short(ep: str, tmp_path: Path) -> None:
    spec = mag90.load_spec(ep)
    if spec["kind"] == "quiz":
        assert all(0 <= q["ok"] < len(q["opts"]) for q in spec["qs"])
    (tmp_path / ep).mkdir()
    (tmp_path / ep / "episode.json").write_text(json.dumps(mag90.episode_dict(spec)), encoding="utf-8")
    loaded = load_episode(tmp_path / ep)
    assert loaded.is_short and loaded.playlist == mag90.PLAYLIST
    _, results = check_episode(tmp_path / ep)
    assert [r.message for r in results if r.status == "fail"] == []


@pytest.mark.parametrize("ep", SPECS)
def test_committed_episode_matches_spec(ep: str) -> None:
    """episodes/<ep>/episode.json is generated from the spec; edit the spec, then re-run `episode`."""
    path = ROOT / "episodes" / ep / "episode.json"
    assert json.loads(path.read_text(encoding="utf-8")) == mag90.episode_dict(mag90.load_spec(ep))


def test_narration_order_and_countdown() -> None:
    quiz = {"id": "x", "kind": "quiz", "hook": "h", "intro": "i", "cta": "c",
            "qs": [{"q": "q one", "a": "a one"}, {"q": "q two", "a": "a two"}]}
    assert [s for s, _ in mag90.narration(quiz)] == ["hook", "intro", "q1", "a1", "q2", "a2", "cta"]
    assert mag90.body_text(quiz) == "q one a one q two a two"
    assert mag90.gap_after("q2") == mag90.PAUSE > mag90.gap_after("a2")
    tvn = {"id": "y", "kind": "tvn", "hook": "h", "intro": "i", "cta": "c", "pairs": [{"say": "p"}]}
    assert [s for s, _ in mag90.narration(tvn)] == ["hook", "intro", "p1", "cta"]


def test_now_time_finds_the_reveal_word() -> None:
    seg = {"start": 0.0, "end": 3.0}
    words = [{"w": "Eggs,", "s": 0.0}, {"w": "a", "s": 0.4}, {"w": "dollar", "s": 0.8}, {"w": "Today?", "s": 1.9},
             {"w": "Two", "s": 2.3}]
    assert mag90.now_time(words, seg) == 1.9
    assert mag90.now_time(words[:3], seg) == 1.5   # no cue word: middle of the line


def test_asr_ratio_ignores_case_and_punctuation() -> None:
    assert mag90.asr_ratio("Booyah! First recorded in 1990.", ["booyah", "first", "recorded", "in", "1990"]) == 1.0


def test_asr_ratio_reads_numbers_like_whisper_writes_them() -> None:
    assert mag90.asr_ratio("About twenty-eight hundred dollars.", ["About", "$2", ",800."]) < 1.0  # hundreds idiom differs
    assert mag90.asr_ratio("Eighteen percent.", ["18", "%."]) == 1.0
    assert mag90.asr_ratio("Mid-twenties in 1995.", ["mid", "-20s,", "in", "1995."]) == 1.0
    assert mag90.asr_ratio("In 2026, about thirty.", ["in", "2006,", "about", "30."]) < 0.9


def test_last_spoken_word_cuts_trailing_noise() -> None:
    assert mag90.last_spoken_word("Nineteen ninety.", ["1990", "was", "Kari."]) == 0
    assert mag90.last_spoken_word("About four days!", ["About", "four", "days,", "ABBA", "lets..."]) == 2
    assert mag90.last_spoken_word("Eighteen percent.", ["18", "%"]) == 1
