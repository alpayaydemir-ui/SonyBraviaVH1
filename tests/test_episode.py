from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from conftest import EP001_DIR
from omnifacts.episode import (
    LANGS,
    Episode,
    EpisodeError,
    Item,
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


# --- the real first episode ------------------------------------------------


def test_ep001_is_valid() -> None:
    ep = load_episode(EP001_DIR)
    assert ep.id == "ep001"
    assert ep.root == EP001_DIR.resolve()
    assert len(ep.segments()) == 12
    for item in ep.items:
        assert item.source.startswith("https://")
        words = len(item.text["en"].split())
        assert 35 <= words <= 65, f"item{item.rank:02d} has {words} EN words"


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


@pytest.mark.parametrize("lang", LANGS)
def test_missing_language(
    lang: str, episode_dict: dict[str, Any], write_episode: WriteEpisode
) -> None:
    del episode_dict["intro"][lang]
    _expect_error(episode_dict, write_episode, f"intro.{lang}", "missing language")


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
    del episode_dict["tags"]["tr"]
    _expect_error(episode_dict, write_episode, "tags.tr", "missing language")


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
    episode_dict["items"][0]["image"] = "whale.png"
    _expect_error(episode_dict, write_episode, "items[0]", "unknown field", "image")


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
