"""Episode schema: loading and validating ``episode.json``.

This module is the shared contract between the pipeline stages (TTS,
visuals/render, CLI/metadata). Its public API must stay stable.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

LANGS: tuple[str, ...] = ("en", "es", "pt", "tr")

Localized = dict[str, str]
"""One non-empty string per language; every key of ``LANGS`` is required."""

EPISODE_FILENAME = "episode.json"
ITEM_COUNT = 10
TITLE_MAX = 100  # YouTube title limit
DESCRIPTION_MAX = 5000  # YouTube description limit
HEADLINE_MAX = 60  # must fit on the item card
TAGS_MAX = 500  # YouTube limit for all tags combined (see _tags_length)

_TOP_LEVEL_FIELDS = frozenset(
    {"id", "topic", "title", "description", "tags", "intro", "items", "outro"}
)
_ITEM_FIELDS = frozenset({"rank", "headline", "text", "source"})


class EpisodeError(ValueError):
    """Raised when an episode file is missing, unreadable or invalid."""


@dataclass(frozen=True)
class Item:
    rank: int  # 10..1
    headline: Localized  # short card title, <= HEADLINE_MAX chars
    text: Localized  # narrated text
    source: str  # http(s) URL


@dataclass(frozen=True)
class Segment:
    key: str  # "intro", "item10" ... "item01", "outro"
    kind: Literal["intro", "item", "outro"]
    rank: int | None
    headline: Localized | None
    text: Localized


@dataclass(frozen=True)
class Episode:
    id: str
    topic: str
    root: Path  # folder containing episode.json
    title: Localized  # <= TITLE_MAX chars
    description: Localized  # <= DESCRIPTION_MAX chars
    tags: dict[str, list[str]]
    intro: Localized
    items: tuple[Item, ...]  # sorted by rank, 10 -> 1
    outro: Localized

    def segments(self) -> list[Segment]:
        """Return the narration order: intro, item10 .. item01, outro."""
        segs = [Segment("intro", "intro", None, None, self.intro)]
        for item in self.items:
            segs.append(
                Segment(f"item{item.rank:02d}", "item", item.rank, item.headline, item.text)
            )
        segs.append(Segment("outro", "outro", None, None, self.outro))
        return segs


def load_episode(path: Path) -> Episode:
    """Load and validate an episode; ``path`` is the folder or the JSON file."""
    path = Path(path)
    file = path / EPISODE_FILENAME if path.is_dir() else path
    try:
        raw = file.read_text(encoding="utf-8")
    except OSError as exc:
        raise EpisodeError(f"{file}: cannot read episode file ({exc.strerror})") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise EpisodeError(f"{file}: invalid JSON: {exc}") from exc
    try:
        return _parse_episode(data, file.resolve().parent)
    except EpisodeError as exc:
        raise EpisodeError(f"{file}: {exc}") from None


# --- parsing helpers -------------------------------------------------------


def _parse_episode(data: Any, root: Path) -> Episode:
    if not isinstance(data, Mapping):
        raise EpisodeError("top level must be a JSON object")
    unknown = sorted(set(data) - _TOP_LEVEL_FIELDS)
    if unknown:
        raise EpisodeError(f"unknown top-level field(s): {', '.join(unknown)}")
    missing = sorted(_TOP_LEVEL_FIELDS - set(data))
    if missing:
        raise EpisodeError(f"missing top-level field(s): {', '.join(missing)}")

    title = _localized(data["title"], "title", max_len=TITLE_MAX)
    description = _localized(data["description"], "description", max_len=DESCRIPTION_MAX)
    for lang in LANGS:
        for field, value in (("title", title[lang]), ("description", description[lang])):
            if "<" in value or ">" in value:
                raise EpisodeError(f"{field}.{lang}: '<' and '>' are not allowed by YouTube")

    return Episode(
        id=_string(data["id"], "id"),
        topic=_string(data["topic"], "topic"),
        root=root,
        title=title,
        description=description,
        tags=_tags(data["tags"]),
        intro=_localized(data["intro"], "intro"),
        items=_items(data["items"]),
        outro=_localized(data["outro"], "outro"),
    )


def _string(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise EpisodeError(f"{field}: must be a string")
    if not value.strip():
        raise EpisodeError(f"{field}: must not be empty")
    return value


def _localized(value: Any, field: str, *, max_len: int | None = None) -> Localized:
    if not isinstance(value, Mapping):
        raise EpisodeError(f"{field}: must be an object with keys {', '.join(LANGS)}")
    unknown = sorted(set(value) - set(LANGS))
    if unknown:
        raise EpisodeError(f"{field}: unknown language(s): {', '.join(map(str, unknown))}")
    result: Localized = {}
    for lang in LANGS:
        where = f"{field}.{lang}"
        if lang not in value:
            raise EpisodeError(f"{where}: missing language")
        text = _string(value[lang], where)
        if max_len is not None and len(text) > max_len:
            raise EpisodeError(f"{where}: too long ({len(text)} > {max_len} characters)")
        result[lang] = text
    return result


def _tags_length(tags: list[str]) -> int:
    """Approximate YouTube's count: tags joined by commas, multi-word tags quoted."""
    return sum(len(t) + (2 if " " in t else 0) for t in tags) + max(len(tags) - 1, 0)


def _tags(value: Any) -> dict[str, list[str]]:
    if not isinstance(value, Mapping):
        raise EpisodeError(f"tags: must be an object with keys {', '.join(LANGS)}")
    unknown = sorted(set(value) - set(LANGS))
    if unknown:
        raise EpisodeError(f"tags: unknown language(s): {', '.join(map(str, unknown))}")
    result: dict[str, list[str]] = {}
    for lang in LANGS:
        where = f"tags.{lang}"
        if lang not in value:
            raise EpisodeError(f"{where}: missing language")
        tags = value[lang]
        if not isinstance(tags, list) or not tags:
            raise EpisodeError(f"{where}: must be a non-empty list of strings")
        clean = [_string(t, f"{where}[{i}]") for i, t in enumerate(tags)]
        if _tags_length(clean) > TAGS_MAX:
            raise EpisodeError(
                f"{where}: too long ({_tags_length(clean)} > {TAGS_MAX} characters)"
            )
        result[lang] = clean
    return result


def _source(value: Any, field: str) -> str:
    url = _string(value, field)
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise EpisodeError(f"{field}: must be an http(s) URL, got {url!r}")
    return url


def _items(value: Any) -> tuple[Item, ...]:
    if not isinstance(value, list):
        raise EpisodeError("items: must be a list")
    if len(value) != ITEM_COUNT:
        raise EpisodeError(f"items: expected exactly {ITEM_COUNT} items, got {len(value)}")
    items: list[Item] = []
    seen: set[int] = set()
    for i, raw in enumerate(value):
        where = f"items[{i}]"
        if not isinstance(raw, Mapping):
            raise EpisodeError(f"{where}: must be an object")
        unknown = sorted(set(raw) - _ITEM_FIELDS)
        if unknown:
            raise EpisodeError(f"{where}: unknown field(s): {', '.join(unknown)}")
        missing = sorted(_ITEM_FIELDS - set(raw))
        if missing:
            raise EpisodeError(f"{where}: missing field(s): {', '.join(missing)}")
        rank = raw["rank"]
        if isinstance(rank, bool) or not isinstance(rank, int):
            raise EpisodeError(f"{where}.rank: must be an integer")
        if not 1 <= rank <= ITEM_COUNT:
            raise EpisodeError(f"{where}.rank: must be between 1 and {ITEM_COUNT}, got {rank}")
        if rank in seen:
            raise EpisodeError(f"{where}.rank: duplicate rank {rank}")
        seen.add(rank)
        items.append(
            Item(
                rank=rank,
                headline=_localized(raw["headline"], f"{where}.headline", max_len=HEADLINE_MAX),
                text=_localized(raw["text"], f"{where}.text"),
                source=_source(raw["source"], f"{where}.source"),
            )
        )
    items.sort(key=lambda it: it.rank, reverse=True)
    return tuple(items)
