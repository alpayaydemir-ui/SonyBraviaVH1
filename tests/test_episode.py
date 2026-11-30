from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from conftest import EP001_DIR
from omnifacts.episode import (
    HOOK_MAX_WORDS,
    LANGS,
    REQUIRED_LANGS,
    Episode,
    EpisodeError,
    Item,
    Midroll,
    Segment,
    load_episode,
)

WriteEpisode = Callable[[Any], Path]


# --- valid input -----------------------------------------------------------


def test_load_valid_folder(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    folder = write_episode(episode_dict)
    ep = load_episode(folder)
    assert isinstance(ep, Episode)
    assert ep.id == "test001"
    assert ep.topic == "Test topic"
    assert ep.root == folder.resolve()
    assert ep.title == {lang: f"Title ({lang})" for lang in LANGS}
    assert ep.tags["tr"] == ["facts", "tag tr"]
    assert all(isinstance(it, Item) for it in ep.items)


def test_load_valid_json_file_path(
    episode_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    folder = write_episode(episode_dict)
    ep = load_episode(folder / "episode.json")
    assert ep.root == folder.resolve()


def test_items_sorted_10_to_1(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    ep = load_episode(write_episode(episode_dict))
    assert [it.rank for it in ep.items] == list(range(10, 0, -1))
    assert ep.items[0].headline["en"] == "Headline 10 (en)"
    assert ep.items[0].source == "https://example.org/fact/10"


def test_segments_order(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    ep = load_episode(write_episode(episode_dict))
    segs = ep.segments()
    assert len(segs) == 12
    assert all(isinstance(s, Segment) for s in segs)
    assert [s.key for s in segs] == (
        ["intro"] + [f"item{r:02d}" for r in range(10, 0, -1)] + ["outro"]
    )
    assert [s.kind for s in segs] == ["intro"] + ["item"] * 10 + ["outro"]
    assert [s.rank for s in segs] == [None, *range(10, 0, -1), None]

    intro, first, last, outro = segs[0], segs[1], segs[10], segs[11]
    assert intro.headline is None and intro.text["es"] == "Intro (es)"
    assert outro.headline is None and outro.text["pt"] == "Outro (pt)"
    assert first.key == "item10" and first.headline is not None
    assert first.headline["tr"] == "Headline 10 (tr)"
    assert first.text["en"] == "Text 10 (en)"
    assert last.key == "item01" and last.rank == 1


def test_http_source_allowed(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    episode_dict["items"][0]["source"] = "http://example.org/x"
    load_episode(write_episode(episode_dict))


def test_limits_are_inclusive(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    episode_dict["title"]["en"] = "x" * 100
    episode_dict["description"]["es"] = "y" * 5000
    episode_dict["items"][0]["headline"]["tr"] = "z" * 60
    load_episode(write_episode(episode_dict))


def test_episode_is_frozen(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    ep = load_episode(write_episode(episode_dict))
    with pytest.raises(AttributeError):
        ep.id = "other"  # type: ignore[misc]


# --- the real episodes -----------------------------------------------------


def test_ep001_is_valid() -> None:
    ep = load_episode(EP001_DIR)
    assert ep.id == "ep001"
    assert ep.root == EP001_DIR.resolve()
    assert len(ep.segments()) == 12
    for item in ep.items:
        assert item.source.startswith("https://")
        words = len(item.text["en"].split())
        assert 35 <= words <= 65, f"item{item.rank:02d} has {words} EN words"


EP002_DIR = EP001_DIR.parent / "ep002"


def _words(text: str) -> int:
    return len(text.split())


def test_ep002_is_valid() -> None:
    ep = load_episode(EP002_DIR)
    assert ep.id == "ep002"
    assert ep.intro_image
    # English-only narration; es/pt/tr only as title/description translations
    assert ep.narration_langs == ("en",)
    assert ep.translation_langs == ("es", "pt", "tr")
    assert len(ep.title["en"]) <= 60
    assert set(ep.tags) == {"en"}
    for lang in LANGS:
        assert "audio track" not in ep.description.get(lang, "").lower()
    # retention structure
    assert ep.hook is not None and _words(ep.hook["en"]) <= HOOK_MAX_WORDS
    assert "number one" in ep.hook["en"].lower()
    assert _words(ep.intro["en"]) <= 25  # <= ~10 s
    assert not ep.intro["en"].lower().startswith("welcome")
    assert _words(ep.outro["en"]) <= 50  # <= ~20 s
    assert "subscribe" in ep.outro["en"].lower()
    assert "watch this next" in ep.outro["en"].lower()
    assert ep.midroll_prompt is not None and ep.midroll_prompt.after_rank == 5
    assert "comments" in ep.midroll_prompt.text["en"]
    for item in ep.items:
        assert item.image, f"item{item.rank:02d} has no image"
        host = item.source.split("/")[2]
        assert host.endswith(("nasa.gov", "esa.int", "britannica.com")), host
        words = _words(item.text["en"])
        assert 55 <= words <= 85, f"item{item.rank:02d} has {words} EN words"
        assert (item.teaser is None) == (item.rank == 1), item.rank
    total = sum(_words(seg.text["en"]) for seg in ep.segments())
    for seg in ep.segments():
        assert "#" not in seg.text["en"], seg.key  # TTS would read "hashtag"
    # ~10-15 % shorter than the first version (971 words)
    assert 820 <= total <= 875, total


# --- invalid input ---------------------------------------------------------


def _expect_error(data: Any, write_episode: WriteEpisode, *fragments: str) -> None:
    with pytest.raises(EpisodeError) as excinfo:
        load_episode(write_episode(data))
    msg = str(excinfo.value)
    for fragment in fragments:
        assert fragment in msg, f"{fragment!r} not in {msg!r}"


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(EpisodeError, match="cannot read"):
        load_episode(tmp_path / "nope")


def test_invalid_json(tmp_path: Path) -> None:
    (tmp_path / "episode.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(EpisodeError, match="invalid JSON"):
        load_episode(tmp_path)


def test_top_level_not_object(write_episode: WriteEpisode) -> None:
    _expect_error([1, 2, 3], write_episode, "JSON object")


def test_unknown_top_level_field(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    episode_dict["thumbnail"] = "x.png"
    _expect_error(episode_dict, write_episode, "unknown top-level", "thumbnail")


def test_missing_top_level_field(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    del episode_dict["outro"]
    _expect_error(episode_dict, write_episode, "missing top-level", "outro")


@pytest.mark.parametrize("lang", REQUIRED_LANGS)
def test_missing_language(
    lang: str, episode_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    del episode_dict["intro"][lang]
    _expect_error(episode_dict, write_episode, f"intro.{lang}", "missing language")


def test_missing_required_language_in_item(
    episode_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    del episode_dict["items"][4]["text"]["en"]
    _expect_error(episode_dict, write_episode, "items[4].text.en", "missing language")


@pytest.mark.parametrize("lang", [lang for lang in LANGS if lang not in REQUIRED_LANGS])
def test_partial_narration_language_rejected(
    lang: str, episode_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    # es narration in the intro but not in item #7 would leave a hole in the es track
    del episode_dict["items"][3]["text"][lang]
    _expect_error(episode_dict, write_episode, "item #7.text",
                  "narration languages must match", f"missing {lang}")


def test_headline_missing_narration_language(
    episode_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    del episode_dict["items"][0]["headline"]["tr"]
    _expect_error(episode_dict, write_episode, "item #3.headline", "missing tr")


def test_extra_headline_translations_allowed(
    en_only_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    en_only_dict["items"][0]["headline"]["es"] = "Titular"
    ep = load_episode(write_episode(en_only_dict))
    assert ep.narration_langs == ("en",)


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_language(value: str, episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    episode_dict["title"]["es"] = value
    _expect_error(episode_dict, write_episode, "title.es", "empty")


def test_empty_language_in_item(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    episode_dict["items"][2]["text"]["pt"] = ""
    _expect_error(episode_dict, write_episode, "items[2].text.pt", "empty")


def test_unknown_language(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    episode_dict["outro"]["de"] = "Tschüss"
    _expect_error(episode_dict, write_episode, "outro", "unknown language", "de")


def test_localized_not_object(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    episode_dict["intro"] = "just a string"
    _expect_error(episode_dict, write_episode, "intro", "must be an object")


def test_missing_tag_language(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    del episode_dict["tags"]["en"]
    _expect_error(episode_dict, write_episode, "tags.en", "missing language")


def test_optional_tag_language(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    del episode_dict["tags"]["tr"]
    ep = load_episode(write_episode(episode_dict))
    assert "tr" not in ep.tags


def test_empty_tag_list(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    episode_dict["tags"]["pt"] = []
    _expect_error(episode_dict, write_episode, "tags.pt", "non-empty list")


def test_tags_too_long(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    episode_dict["tags"]["en"] = ["x" * 99] * 6
    _expect_error(episode_dict, write_episode, "tags.en", "too long")


@pytest.mark.parametrize("count", [9, 11])
def test_wrong_item_count(
    count: int, episode_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    items = episode_dict["items"]
    if count < len(items):
        del items[count:]
    else:
        items.append(dict(items[0]))
    _expect_error(episode_dict, write_episode, "items", "exactly 10", f"got {count}")


def test_duplicate_rank(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    episode_dict["items"][1]["rank"] = episode_dict["items"][0]["rank"]
    _expect_error(episode_dict, write_episode, "items[1].rank", "duplicate")


@pytest.mark.parametrize("rank", [0, 11, -1])
def test_rank_out_of_range(
    rank: int, episode_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    episode_dict["items"][4]["rank"] = rank
    _expect_error(episode_dict, write_episode, "items[4].rank", "between 1 and 10")


@pytest.mark.parametrize("rank", ["3", 3.0, True])
def test_rank_not_int(rank: Any, episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    episode_dict["items"][0]["rank"] = rank
    _expect_error(episode_dict, write_episode, "items[0].rank", "integer")


@pytest.mark.parametrize(
    "source", ["ftp://example.org/x", "example.org/x", "https://", "javascript:alert(1)", ""]
)
def test_source_not_http(
    source: str, episode_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    episode_dict["items"][3]["source"] = source
    _expect_error(episode_dict, write_episode, "items[3].source")


def test_title_too_long(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    episode_dict["title"]["tr"] = "x" * 101
    _expect_error(episode_dict, write_episode, "title.tr", "too long", "101 > 100")


def test_description_too_long(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    episode_dict["description"]["pt"] = "x" * 5001
    _expect_error(episode_dict, write_episode, "description.pt", "too long")


def test_angle_brackets_rejected(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    episode_dict["description"]["en"] = "Facts <3"
    _expect_error(episode_dict, write_episode, "description.en", "'<'")


def test_headline_too_long(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    episode_dict["items"][5]["headline"]["es"] = "x" * 61
    _expect_error(episode_dict, write_episode, "items[5].headline.es", "too long", "61 > 60")


def test_unknown_item_field(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    episode_dict["items"][0]["thumbnail"] = "whale.png"
    _expect_error(episode_dict, write_episode, "items[0]", "unknown field", "thumbnail")


# --- optional image fields -------------------------------------------------


def test_image_fields_default_to_none(
    episode_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    ep = load_episode(write_episode(episode_dict))
    assert ep.intro_image is None
    assert all(item.image is None for item in ep.items)


def test_image_fields_loaded(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    episode_dict["intro_image"] = "nebula hubble"
    episode_dict["items"][1]["image"] = "https://images.nasa.gov/details/PIA12345"  # rank 10
    ep = load_episode(write_episode(episode_dict))
    assert ep.intro_image == "nebula hubble"
    assert ep.items[0].rank == 10
    assert ep.items[0].image == "https://images.nasa.gov/details/PIA12345"
    assert all(item.image is None for item in ep.items[1:])


def test_item_image_keyword_is_last_and_optional() -> None:
    loc = {lang: "x" for lang in LANGS}
    item = Item(10, loc, loc, "https://example.org")
    assert item.image is None
    assert Item(10, loc, loc, "https://example.org", "moon").image == "moon"


@pytest.mark.parametrize("value", ["", "  ", None, 3, ["moon"]])
def test_item_image_invalid(
    value: Any, episode_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    episode_dict["items"][2]["image"] = value
    _expect_error(episode_dict, write_episode, "items[2].image")


@pytest.mark.parametrize("value", ["", "   ", None, {"en": "moon"}])
def test_intro_image_invalid(
    value: Any, episode_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    episode_dict["intro_image"] = value
    _expect_error(episode_dict, write_episode, "intro_image")


def test_missing_item_field(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    del episode_dict["items"][0]["source"]
    _expect_error(episode_dict, write_episode, "items[0]", "missing field", "source")


def test_error_message_includes_file(
    episode_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    episode_dict["id"] = ""
    _expect_error(episode_dict, write_episode, "episode.json", "id")


def test_episode_error_is_value_error() -> None:
    assert issubclass(EpisodeError, ValueError)


# --- English-only episodes, hook / teaser / midroll -----------------------------


def _en(value: Any) -> Any:
    """Keep only the English entry of every localized object."""
    if isinstance(value, dict):
        if set(value) <= set(LANGS) and "en" in value and value:
            return {"en": value["en"]}
        return {k: _en(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_en(v) for v in value]
    return value


@pytest.fixture
def en_only_dict(episode_dict: dict[str, Any]) -> dict[str, Any]:
    data: dict[str, Any] = _en(episode_dict)
    return data


def test_english_only_episode(en_only_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    ep = load_episode(write_episode(en_only_dict))
    assert ep.narration_langs == ("en",)
    assert ep.translation_langs == ()
    assert set(ep.title) == set(ep.tags) == {"en"}
    assert all(set(seg.text) == {"en"} for seg in ep.segments())
    assert [seg.key for seg in ep.segments()][0] == "intro"  # no hook


def test_english_only_with_translated_title(
    en_only_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    en_only_dict["title"]["tr"] = "Başlık"
    en_only_dict["description"]["tr"] = "Açıklama"
    en_only_dict["title"]["es"] = "Título"  # no description -> not a translation
    ep = load_episode(write_episode(en_only_dict))
    assert ep.translation_langs == ("tr",)
    assert ep.narration_langs == ("en",)


@pytest.mark.parametrize("field", ["title", "description", "intro", "outro"])
def test_english_required(
    field: str, en_only_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    en_only_dict[field] = {"es": "solo español"}
    _expect_error(en_only_dict, write_episode, f"{field}.en", "missing language")


def test_optional_language_must_not_be_empty(
    en_only_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    en_only_dict["title"]["pt"] = " "
    _expect_error(en_only_dict, write_episode, "title.pt", "empty")


def _with_retention(data: dict[str, Any]) -> dict[str, Any]:
    data["hook"] = {"en": "A short cold open. And number one will surprise you."}
    data["midroll_prompt"] = {"after_rank": 5, "text": {"en": "Tell me in the comments."}}
    for raw in data["items"]:
        if raw["rank"] != 1:
            raw["teaser"] = {"en": f"But number {raw['rank'] - 1} is worse."}
    return data


def test_hook_teaser_midroll_segments(
    en_only_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    ep = load_episode(write_episode(_with_retention(en_only_dict)))
    segs = ep.segments()
    assert [s.key for s in segs] == [
        "hook", "intro", *(f"item{r:02d}" for r in range(10, 0, -1)), "outro"
    ]
    assert [s.kind for s in segs[:3]] == ["hook", "intro", "item"]
    assert segs[0] == Segment("hook", "hook", None, None,
                              {"en": "A short cold open. And number one will surprise you."})
    by_key = {s.key: s for s in segs}
    # teaser appended to its own item (no extra segment)
    assert by_key["item10"].text["en"] == "Text 10 (en) But number 9 is worse."
    # midroll after #5, before the teaser
    assert by_key["item05"].text["en"] == (
        "Text 5 (en) Tell me in the comments. But number 4 is worse."
    )
    assert by_key["item01"].text["en"] == "Text 1 (en)"
    assert ep.midroll_prompt == Midroll(5, {"en": "Tell me in the comments."})
    item10 = next(it for it in ep.items if it.rank == 10)
    assert item10.text == {"en": "Text 10 (en)"}  # raw text untouched
    assert item10.teaser == {"en": "But number 9 is worse."}


def test_retention_fields_in_multilanguage_episode(
    episode_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    episode_dict["hook"] = {lang: f"Hook ({lang})" for lang in LANGS}
    episode_dict["items"][0]["teaser"] = {lang: f"Teaser ({lang})" for lang in LANGS}
    ep = load_episode(write_episode(episode_dict))
    seg = next(s for s in ep.segments() if s.key == "item03")
    assert seg.text["tr"] == "Text 3 (tr) Teaser (tr)"
    assert ep.segments()[0].text == {lang: f"Hook ({lang})" for lang in LANGS}


def test_hook_language_mismatch(
    episode_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    episode_dict["hook"] = {"en": "English only hook"}
    _expect_error(episode_dict, write_episode, "hook", "narration languages must match",
                  "missing es")


def test_hook_too_long(en_only_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    en_only_dict["hook"] = {"en": " ".join(["word"] * (HOOK_MAX_WORDS + 1))}
    _expect_error(en_only_dict, write_episode, "hook.en", "too long")


def test_teaser_must_be_one_sentence(
    en_only_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    en_only_dict["items"][0]["teaser"] = {"en": "One sentence. Another one."}
    _expect_error(en_only_dict, write_episode, "items[0].teaser.en", "single sentence")


@pytest.mark.parametrize("teaser", [
    "But number four is worse...",
    "So what happens next?",
    "But number four isn't far away; it's right here.",
])
def test_teaser_single_sentence_ok(
    teaser: str, en_only_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    en_only_dict["items"][0]["teaser"] = {"en": teaser}
    load_episode(write_episode(en_only_dict))


@pytest.mark.parametrize(
    ("value", "fragment"),
    [
        ("text", "must be an object"),
        ({"after_rank": 5}, "missing field(s): text"),
        ({"after_rank": 5, "text": {"en": "x"}, "x": 1}, "unknown field(s): x"),
        ({"after_rank": 0, "text": {"en": "x"}}, "between 1 and 10"),
        ({"after_rank": "5", "text": {"en": "x"}}, "must be an integer"),
        ({"after_rank": True, "text": {"en": "x"}}, "must be an integer"),
        ({"after_rank": 5, "text": {"en": ""}}, "midroll_prompt.text.en"),
    ],
)
def test_midroll_invalid(
    value: Any, fragment: str, en_only_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    en_only_dict["midroll_prompt"] = value
    _expect_error(en_only_dict, write_episode, "midroll_prompt", fragment)


def test_ep001_still_multilanguage() -> None:
    ep = load_episode(EP001_DIR)
    assert ep.narration_langs == LANGS
    assert ep.hook is None and ep.midroll_prompt is None
    assert ep.segments()[0].key == "intro"


def test_build_external_accepted(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    assert load_episode(write_episode(episode_dict)).build is None
    episode_dict["build"] = "external"
    assert load_episode(write_episode(episode_dict)).build == "external"


def test_build_other_value_rejected(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    episode_dict["build"] = "modal"
    _expect_error(episode_dict, write_episode, "build", "external")


def _short(d: dict[str, Any]) -> dict[str, Any]:
    d.update(build="external", format="short", items=[d["items"][2]])  # the rank-1 item
    return d


def test_short_format_has_one_item(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    ep = load_episode(write_episode(_short(episode_dict)))
    assert ep.is_short and [it.rank for it in ep.items] == [1]


def test_short_format_needs_external_build(episode_dict: dict[str, Any],
                                           write_episode: WriteEpisode) -> None:
    d = _short(episode_dict)
    del d["build"]
    _expect_error(d, write_episode, "format", "external")


def _story(d: dict[str, Any]) -> dict[str, Any]:
    d.update(build="external", format="story",
             items=[it for it in d["items"] if it["rank"] in (1, 2)])
    return d


def test_story_format_takes_one_to_five_items(episode_dict: dict[str, Any],
                                              write_episode: WriteEpisode) -> None:
    ep = load_episode(write_episode(_story(episode_dict)))
    assert ep.is_story and not ep.is_short and len(ep.items) == 2


def test_story_format_rejects_too_many_items(episode_dict: dict[str, Any],
                                             write_episode: WriteEpisode) -> None:
    d = _story(episode_dict)
    d["items"] = [dict(d["items"][0], rank=r) for r in range(1, 7)]
    _expect_error(d, write_episode, "items", "1-5")


def test_story_format_needs_external_build(episode_dict: dict[str, Any],
                                           write_episode: WriteEpisode) -> None:
    d = _story(episode_dict)
    del d["build"]
    _expect_error(d, write_episode, "format", "external")


def test_unknown_format_rejected(episode_dict: dict[str, Any], write_episode: WriteEpisode) -> None:
    episode_dict.update(build="external", format="poem")
    _expect_error(episode_dict, write_episode, "format", "story")
