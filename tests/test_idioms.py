import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "idioms"))
import idioms  # noqa: E402


def test_merge_shown_puts_digits_in_captions() -> None:
    words = [{"w": w, "s": i, "e": i + 1} for i, w in enumerate("In sixteen sixteen, pigs flew".split())]
    out = idioms.merge_shown(words, {"sixteen sixteen": "1616"})
    assert [w["w"] for w in out] == ["In", "1616,", "pigs", "flew"]
    assert (out[1]["s"], out[1]["e"]) == (1, 3)


def test_specs_make_valid_short_episodes() -> None:
    assert len(idioms.SPECS) == 20
    styles = [s["style"] for s in idioms.SPECS.values()]
    assert all(a != b for a, b in zip(styles, styles[1:]))
    for spec in idioms.SPECS.values():
        words = sum(len(spec[k].split()) for k in idioms.SEGMENTS)
        assert 60 <= words < 100, spec["id"]
        assert idioms.episode_dict(spec)["title"]["en"].endswith("#Shorts")
