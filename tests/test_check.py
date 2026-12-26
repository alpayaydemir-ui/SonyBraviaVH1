"""Tests for the editorial episode checker (omnifacts.check)."""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from omnifacts import check
from omnifacts.check import check_episode, domain_allowed, main

REPO_ROOT = Path(__file__).resolve().parent.parent
EP002 = REPO_ROOT / "episodes" / "ep002"


def _ep002() -> dict[str, Any]:
    """ep002 as a passing fixture (a classic long episode, so without its
    ``"build": "external"`` marker: it was built and uploaded by hand)."""
    data: dict[str, Any] = json.loads((EP002 / "episode.json").read_text(encoding="utf-8"))
    data.pop("build", None)
    return data


@pytest.fixture
def write_ep(tmp_path: Path) -> Callable[[dict[str, Any], str], Path]:
    """Write an episode dict to tmp_path/episodes/<name>/episode.json."""

    def _write(data: dict[str, Any], name: str = "ep900") -> Path:
        folder = tmp_path / "episodes" / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "episode.json").write_text(json.dumps(data), encoding="utf-8")
        return folder

    return _write


def _statuses(folder: Path) -> dict[str, str]:
    _, results = check_episode(folder)
    return {r.message: r.status for r in results}


def _failed(folder: Path) -> list[str]:
    _, results = check_episode(folder)
    return [r.message for r in results if r.status == "fail"]


def test_ep002_passes(write_ep: Callable[..., Path], capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(write_ep(_ep002()))]) == 0
    out = capsys.readouterr().out
    assert "✗" not in out and "GEÇTİ" in out


def test_real_ep001_and_ep002_pass() -> None:
    """The two prototype episodes were brought up to the current rules on 09.12.2026."""
    for ep in ("ep001", "ep002"):
        assert _failed(REPO_ROOT / "episodes" / ep) == [], ep


@pytest.mark.parametrize("url, ok", [
    ("https://science.nasa.gov/sun/facts/", True),
    ("https://oceanservice.noaa.gov/facts/x.html", True),
    ("https://www.britannica.com/animal/octopus", True),
    ("https://www.nature.com/articles/abc", True),
    ("https://www.si.edu/stories/x", True),
    ("https://ocean.si.edu/ocean-life/x", True),
    ("https://www.nps.gov/yell/", True),
    ("https://news.harvard.edu/x", True),
    ("https://www.nhm.ac.uk/discover/x.html", True),
    ("https://en.wikipedia.org/wiki/Octopus", False),
    ("https://example.com/facts", False),
    ("https://fakenasa.gov.example.com/", False),
    ("https://notnasa.gov.evil.com/", False),
])
def test_domain_allowed(url: str, ok: bool) -> None:
    assert domain_allowed(url) is ok


def _break(mutate: Callable[[dict[str, Any]], None]) -> dict[str, Any]:
    data = copy.deepcopy(_ep002())
    mutate(data)
    return data


def _item(data: dict[str, Any], rank: int) -> dict[str, Any]:
    return next(i for i in data["items"] if i["rank"] == rank)


BROKEN: list[tuple[str, Callable[[dict[str, Any]], None], str]] = [
    ("no hook", lambda d: d.pop("hook"), "Hook yok"),
    ("long intro", lambda d: d["intro"].update(en="word " * 40), "Intro çok uzun"),
    ("welcome", lambda d: d["intro"].update(en="Welcome back to OmniFacts. Number ten."),
     "Welcome"),
    ("order", lambda d: d["items"].reverse(), "sırası"),
    ("headline", lambda d: _item(d, 4)["headline"].update(en="X" * 50), "Uzun başlık"),
    ("teaser", lambda d: _item(d, 7).pop("teaser"), "Teaser eksik: #7"),
    ("midroll missing", lambda d: d.pop("midroll_prompt"), "Midroll yorum"),
    ("midroll rank", lambda d: d["midroll_prompt"].update(after_rank=3), "Midroll #3"),
    ("outro", lambda d: d["outro"].update(en="word " * 60), "Outro çok uzun"),
    ("short item", lambda d: _item(d, 2)["text"].update(en="Too short."), "#2 (2)"),
    ("long item", lambda d: _item(d, 2)["text"].update(en="word " * 140), "#2 (140)"),
    ("http", lambda d: _item(d, 3).update(source="http://www.nasa.gov/x"), "https olmayan"),
    ("wikipedia", lambda d: _item(d, 3).update(source="https://en.wikipedia.org/wiki/DART"),
     "İzin listesi dışında"),
    ("image", lambda d: _item(d, 6).pop("image"), "Görsel ipucu eksik: #6"),
    ("one-word image", lambda d: _item(d, 9).update(image="anglerfish"),
     "Zayıf görsel ipucu: #9 (çok kısa (1 kelime))"),
    ("two-word intro image", lambda d: d.update(intro_image="vampire squid"),
     "Zayıf görsel ipucu: intro"),
    ("foreign image url", lambda d: _item(d, 9).update(image="https://example.com/a.jpg"),
     "desteklenmeyen URL (example.com)"),
    ("title", lambda d: d["title"].update(en="T" * 80), "YouTube başlığı 80"),
    ("es missing", lambda d: d["title"].pop("es"), "Çeviri eksik: title.es"),
    ("pt missing", lambda d: d["description"].pop("pt"), "description.pt"),
]


@pytest.mark.parametrize("name, mutate, expected", BROKEN, ids=[b[0] for b in BROKEN])
def test_broken_examples_fail(write_ep: Callable[..., Path], name: str,
                              mutate: Callable[[dict[str, Any]], None], expected: str) -> None:
    folder = write_ep(_break(mutate))
    fails = _failed(folder)
    assert any(expected in f for f in fails), fails
    assert main([str(folder)]) == 1


def test_total_too_short(write_ep: Callable[..., Path], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(check, "TOTAL_MIN_MINUTES", 7.0)
    assert any("Toplam süre" in f for f in _failed(write_ep(_ep002())))


def test_schema_error_fails(write_ep: Callable[..., Path],
                            capsys: pytest.CaptureFixture[str]) -> None:
    folder = write_ep(_break(lambda d: d.pop("items")))
    assert main([str(folder)]) == 1
    assert "Şema hatası" in capsys.readouterr().out


def test_repeat_topic_and_headline(write_ep: Callable[..., Path]) -> None:
    write_ep(_ep002(), "ep002")
    other = _break(lambda d: d.update(id="ep900"))
    folder = write_ep(other, "ep900")
    fails = _failed(folder)
    assert any("Konu/başlık daha önce" in f for f in fails)
    assert any("Aynı bilgi başlığı" in f for f in fails)


def test_repeat_source_is_only_a_warning(write_ep: Callable[..., Path]) -> None:
    write_ep(_ep002(), "ep002")

    def fresh(d: dict[str, Any]) -> None:
        d.update(id="ep900", topic="Something else")
        d["title"]["en"] = "A different title"
        for it in d["items"]:
            it["headline"]["en"] = f"New headline {it['rank']}"

    folder = write_ep(_break(fresh), "ep900")
    _, results = check_episode(folder)
    assert not [r for r in results if r.status == "fail"]
    assert any(r.status == "warn" and "Aynı kaynak" in r.message for r in results)


def test_one_bad_dir_fails_the_run(tmp_path: Path) -> None:
    good = tmp_path / "a" / "ep901"
    bad = tmp_path / "b" / "ep902"
    for folder, data in ((good, _ep002()), (bad, _break(lambda d: d.pop("hook")))):
        folder.mkdir(parents=True)
        (folder / "episode.json").write_text(json.dumps(data), encoding="utf-8")
    assert main([str(good)]) == 0
    assert main([str(good), str(bad)]) == 1


@pytest.mark.parametrize("hint, problem", [
    ("https://images.nasa.gov/details/PIA22556", ""),
    ("https://commons.wikimedia.org/wiki/File:Vampyroteuthis_infernalis.jpg", ""),
    ("https://oceanexplorer.noaa.gov/facts/isopod.html", ""),
    ("Vampyroteuthis infernalis vampire squid", ""),
    ("vampire squid", "çok kısa (2 kelime)"),
    ("https://www.flickr.com/photos/x", "desteklenmeyen URL (www.flickr.com)"),
    (None, "yok"),
])
def test_image_hint_problem(hint: str | None, problem: str) -> None:
    assert check.image_hint_problem(hint) == problem


def test_living_topic_warns_without_scientific_name(write_ep: Callable[..., Path]) -> None:
    def creatures(d: dict[str, Any]) -> None:
        d["topic"] = "10 Bizarre Creatures of the Deep Sea"
        _item(d, 9)["image"] = "Vampyroteuthis infernalis vampire squid"

    _, results = check_episode(write_ep(_break(creatures)))
    warn = [r.message for r in results if r.status == "warn" and "Bilimsel ad" in r.message]
    listed = warn[0].split(": ", 1)[1].split(", ") if warn else []
    assert "#8" in listed and "#9" not in listed  # "spacesuit test chamber" vs a binomial
    assert not [r for r in results if r.status == "fail"]


def test_space_topic_needs_no_scientific_name(write_ep: Callable[..., Path]) -> None:
    _, results = check_episode(write_ep(_ep002()))
    assert not any("Bilimsel ad" in r.message for r in results)


def test_build_external_passes_check(write_ep: Callable[..., Path]) -> None:
    data = _ep002()
    data["build"] = "external"
    assert main([str(write_ep(data))]) == 0


def _short_ep() -> dict[str, Any]:
    words = " ".join(["word"] * 70)
    return {
        "id": "ep900", "topic": "Idiom: test idiom", "build": "external", "format": "short",
        "title": {"en": "Why Do We Say 'Test'? #Shorts", "es": "¿Por qué? #Shorts",
                  "pt": "Por quê? #Shorts"},
        "description": {"en": "d", "es": "d", "pt": "d"},
        "tags": {"en": ["idioms"]}, "hook": {"en": "Why test?"}, "intro": {"en": "It means x."},
        "items": [{"rank": 1, "headline": {"en": "Test"}, "text": {"en": words},
                   "source": "https://www.phrases.org.uk/meanings/test.html"}],
        "outro": {"en": "Follow OmniFacts for more."},
    }


def test_short_passes_short_rules(write_ep: Callable[..., Path]) -> None:
    assert main([str(write_ep(_short_ep()))]) == 0


def test_short_needs_shorts_tag_and_length(write_ep: Callable[..., Path]) -> None:
    data = _short_ep()
    data["title"]["en"] = "Why Do We Say 'Test'?"
    data["items"][0]["text"]["en"] = "too short"
    _, results = check_episode(write_ep(data))
    fails = [r.message for r in results if r.status == "fail"]
    assert any("#Shorts" in m for m in fails) and any("kelime" in m for m in fails)


def _story_ep() -> dict[str, Any]:
    words = " ".join(["word"] * 50)
    return {
        "id": "ep901", "topic": "Story: test story", "build": "external", "format": "story",
        "title": {"en": "A Test Story", "es": "Una historia", "pt": "Uma história"},
        "description": {"en": "A short story by Test Author.", "es": "d", "pt": "d"},
        "tags": {"en": ["story"]}, "hook": {"en": "What if?"}, "intro": {"en": "A story."},
        "items": [{"rank": r, "headline": {"en": f"Fact {r}"}, "text": {"en": words},
                   "source": f"https://pmc.ncbi.nlm.nih.gov/articles/PMC{r}/"} for r in (1, 2)],
        "outro": {"en": "Follow OmniFacts for more."},
    }


def test_story_passes_story_rules(write_ep: Callable[..., Path]) -> None:
    assert main([str(write_ep(_story_ep()))]) == 0


def test_story_needs_credit_sources_and_length(write_ep: Callable[..., Path]) -> None:
    data = _story_ep()
    data["description"]["en"] = "No credit here."
    data["items"][0]["text"]["en"] = "too short"
    data["items"][1]["source"] = "https://en.wikipedia.org/wiki/Test"
    _, results = check_episode(write_ep(data))
    fails = [r.message for r in results if r.status == "fail"]
    assert any("atfı" in m for m in fails) and any("aralık" in m for m in fails)
    assert any("İzin listesi" in m for m in fails)



def test_total_cap_is_ten_minutes(write_ep: Callable[..., Path],
                                  monkeypatch: pytest.MonkeyPatch) -> None:
    """Long videos: 5–10 min (hard cap 10); item word range scaled with it (60–137)."""
    assert (check.TOTAL_MIN_MINUTES, check.TOTAL_MAX_MINUTES) == (5.0, 10.0)
    assert (check.ITEM_MIN_WORDS, check.ITEM_MAX_WORDS) == (60, 137)
    folder = write_ep(_ep002())
    n = check.total_words(check.load_episode(folder / "episode.json"))
    monkeypatch.setattr(check, "WORDS_PER_MINUTE", n / 9.5)  # ≈9.5 min: ok now
    assert not any("Toplam süre" in f for f in _failed(folder))
    monkeypatch.setattr(check, "WORDS_PER_MINUTE", n / 10.5)  # ≈10.5 min: over the cap
    assert any("Toplam süre" in f for f in _failed(folder))


def test_record_keepers_are_sources_for_shorts_only():
    url = "https://www.riaa.com/gold-platinum/"
    assert check.domain_allowed(url, check.SHORT_EXTRA_DOMAINS)
    assert not check.domain_allowed(url)
    assert not check.domain_allowed("https://riaa.com.example.net/", check.SHORT_EXTRA_DOMAINS)


def _almanac_ep() -> dict[str, Any]:
    data = _story_ep()
    text = " ".join(["word"] * 40)
    data.update({"id": "ep902", "topic": "Year in review", "format": "almanac", "items": [
        {"rank": r, "headline": {"en": f"Month {r}"}, "text": {"en": text},
         "source": "https://www.npr.org/2026/01/01/x"} for r in range(1, 13)]})
    return data


def test_almanac_accepts_twelve_months_and_news_sources(write_ep: Callable[..., Path]) -> None:
    assert main([str(write_ep(_almanac_ep()))]) == 0


def test_almanac_rejects_blogs_missing_months_and_long_pages(write_ep: Callable[..., Path]) -> None:
    data = _almanac_ep()
    data["items"][0]["source"] = "https://someblog.example.com/x"
    assert main([str(write_ep(data))]) == 1
    data = _almanac_ep()
    data["items"] = data["items"][:6]
    assert main([str(write_ep(data))]) == 1
    data = _almanac_ep()
    data["items"][3]["text"] = {"en": " ".join(["word"] * 200)}
    assert main([str(write_ep(data))]) == 1


def test_news_sources_stay_rejected_for_other_formats(write_ep: Callable[..., Path]) -> None:
    data = _story_ep()
    data["items"][0]["source"] = "https://www.npr.org/2026/01/01/x"
    assert main([str(write_ep(data))]) == 1
