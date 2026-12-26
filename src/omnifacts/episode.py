"""Episode schema: loading and validating ``episode.json``.

This module is the shared contract between the pipeline stages (TTS,
visuals/render, CLI/metadata). Its public API must stay stable.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

LANGS: tuple[str, ...] = ("en", "es", "pt", "tr")
"""Supported languages (narration, translated titles/descriptions)."""

REQUIRED_LANGS: tuple[str, ...] = ("en",)
"""Languages every ``Localized`` field must have. The video is English only;
es/pt/tr audio comes from YouTube's auto-dubbing, so other languages are
optional (legacy multi-language episodes still carry them)."""

Localized = dict[str, str]
"""Non-empty string per language: ``REQUIRED_LANGS`` mandatory, other ``LANGS`` optional."""

EPISODE_FILENAME = "episode.json"
ITEM_COUNT = 10
TITLE_MAX = 100  # YouTube title limit
DESCRIPTION_MAX = 5000  # YouTube description limit
HEADLINE_MAX = 60  # must fit on the item card
TAGS_MAX = 500  # YouTube limit for all tags combined (see _tags_length)
HOOK_MAX_WORDS = 30  # English cold open: <= ~12 s at ~150 words per minute

_TOP_LEVEL_FIELDS = frozenset(
    {"id", "topic", "title", "description", "tags", "intro", "items", "outro"}
)
_OPTIONAL_TOP_LEVEL_FIELDS = frozenset(
    {"intro_image", "hook", "midroll_prompt", "build", "format", "playlist",
     "skip_images"}
)
BUILD_EXTERNAL = "external"
"""``"build": "external"``: the video is rendered outside the pipeline and uploaded with
``schedule upload-file``; cloud-build.yml skips the Modal build / enqueue (docs/PUBLISH.md)."""
FORMAT_SHORT = "short"
"""``"format": "short"``: a vertical YouTube Short (needs ``"build": "external"``). It has one
item (rank 1) instead of ``ITEM_COUNT``; ``check`` applies the short rules."""
FORMAT_STORY = "story"
"""``"format": "story"``: a narrated short story (e.g. a guest author's text) followed by a
sourced "could this really happen?" coda (needs ``"build": "external"``). The story itself is
fiction and lives in the video only; ``items`` are the coda's fact parts
(``STORY_ITEM_COUNTS``), each with a source like any other item."""
FORMAT_ALMANAC = "almanac"
"""``"format": "almanac"``: a year in review, month by month (needs ``"build": "external"``).
``items`` are the months (``ALMANAC_ITEM_COUNTS``, plus an optional farewell page), rank 1 = the
first one shown; news organisations are accepted as sources (check.ALMANAC_EXTRA_DOMAINS)."""
FORMATS = (FORMAT_SHORT, FORMAT_STORY, FORMAT_ALMANAC)
PLAYLIST_TITLE_MAX = 150  # YouTube playlist title limit
"""``"playlist"``: exact title of a channel playlist; after upload the video is added to it
(created public if missing). See omnifacts.playlist, docs/PUBLISH.md."""
STORY_ITEM_COUNTS = range(1, 6)
ALMANAC_ITEM_COUNTS = range(12, 15)
_ITEM_FIELDS = frozenset({"rank", "headline", "text", "source"})
_OPTIONAL_ITEM_FIELDS = frozenset({"image", "teaser", "clip"})
# our own rendered clip (tools/three3d) shown as one of the item's shots: assets/clips/<name>.mp4
LOCAL_CLIP_RE = re.compile(r"^local:([a-z0-9-]+)$")
_MIDROLL_FIELDS = frozenset({"after_rank", "text"})
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])[\"')\]]*\s+(?=\S)")


class EpisodeError(ValueError):
    """Raised when an episode file is missing, unreadable or invalid."""


@dataclass(frozen=True)
class Item:
    rank: int  # 10..1
    headline: Localized  # short card title, <= HEADLINE_MAX chars
    text: Localized  # narrated text
    source: str  # http(s) URL
    # Optional image hint for the visuals stage: an English search query for
    # an image archive (e.g. NASA) or the URL of an image/details page.
    image: str | None = None
    # Optional one-sentence curiosity bridge to the next item, narrated at the
    # end of this item (part of the item's segment, not a segment of its own).
    teaser: Localized | None = None
    # Optional "local:<name>": our own 16:9 clip (assets/clips/<name>.mp4 + .json credit,
    # tools/three3d) played as the item's second shot in the long video.
    clip: str | None = None


@dataclass(frozen=True)
class Midroll:
    """Comment prompt narrated at the end of item ``after_rank`` (part of its segment)."""

    after_rank: int
    text: Localized


SegmentKind = Literal["hook", "intro", "item", "outro"]


@dataclass(frozen=True)
class Segment:
    key: str  # "hook" (optional), "intro", "item10" ... "item01", "outro"
    kind: SegmentKind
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
    intro_image: str | None = None  # same meaning as Item.image, for the intro
    hook: Localized | None = None  # cold open, narrated before the intro (<= ~12 s)
    midroll_prompt: Midroll | None = None
    build: str | None = None  # None (Modal build) or BUILD_EXTERNAL
    format: str | None = None  # None (long-form countdown), FORMAT_SHORT or FORMAT_STORY
    playlist: str | None = None  # exact playlist title (omnifacts.playlist)
    skip_images: tuple[str, ...] = ()  # picture title parts never to show (off-topic picks)

    @property
    def is_short(self) -> bool:
        return self.format == FORMAT_SHORT

    @property
    def is_story(self) -> bool:
        return self.format == FORMAT_STORY

    @property
    def is_almanac(self) -> bool:
        return self.format == FORMAT_ALMANAC

    @property
    def narration_langs(self) -> tuple[str, ...]:
        """Languages the narration exists in (``LANGS`` order); always includes ``en``.

        Validation guarantees every narrated field has exactly these languages.
        """
        return tuple(lang for lang in LANGS if lang in self.intro)

    @property
    def translation_langs(self) -> tuple[str, ...]:
        """Non-English languages with both a translated title and description."""
        return tuple(
            lang for lang in LANGS
            if lang != "en" and lang in self.title and lang in self.description
        )

    def item_text(self, item: Item) -> Localized:
        """Narration of ``item``: its text, then the midroll prompt (if it follows
        this item), then its teaser."""
        parts = [item.text]
        if self.midroll_prompt is not None and self.midroll_prompt.after_rank == item.rank:
            parts.append(self.midroll_prompt.text)
        if item.teaser is not None:
            parts.append(item.teaser)
        return {lang: " ".join(p[lang] for p in parts) for lang in item.text}

    def segments(self) -> list[Segment]:
        """Return the narration order: [hook,] intro, item10 .. item01, outro.

        Teasers and the midroll prompt are appended to their item's text, so
        the segment keys stay ``intro``/``itemNN``/``outro`` plus the optional
        ``hook`` (kind ``"hook"``) at the very start.
        """
        segs: list[Segment] = []
        if self.hook is not None:
            segs.append(Segment("hook", "hook", None, None, self.hook))
        segs.append(Segment("intro", "intro", None, None, self.intro))
        for item in self.items:
            segs.append(
                Segment(f"item{item.rank:02d}", "item", item.rank, item.headline,
                        self.item_text(item))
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
    unknown = sorted(set(data) - _TOP_LEVEL_FIELDS - _OPTIONAL_TOP_LEVEL_FIELDS)
    if unknown:
        raise EpisodeError(f"unknown top-level field(s): {', '.join(unknown)}")
    missing = sorted(_TOP_LEVEL_FIELDS - set(data))
    if missing:
        raise EpisodeError(f"missing top-level field(s): {', '.join(missing)}")

    title = _localized(data["title"], "title", max_len=TITLE_MAX)
    description = _localized(data["description"], "description", max_len=DESCRIPTION_MAX)
    for field, loc in (("title", title), ("description", description)):
        for lang, value in loc.items():
            if "<" in value or ">" in value:
                raise EpisodeError(f"{field}.{lang}: '<' and '>' are not allowed by YouTube")

    intro = _localized(data["intro"], "intro")
    hook = _localized(data["hook"], "hook") if "hook" in data else None
    if hook is not None and _words(hook["en"]) > HOOK_MAX_WORDS:
        raise EpisodeError(
            f"hook.en: too long ({_words(hook['en'])} > {HOOK_MAX_WORDS} words, "
            "the cold open must stay under ~12 s)"
        )
    fmt = data.get("format")
    if fmt is not None and fmt not in FORMATS:
        raise EpisodeError(f"format: only {' / '.join(map(repr, FORMATS))} is allowed "
                           f"(got {fmt!r})")
    if fmt is not None and data.get("build") != BUILD_EXTERNAL:
        raise EpisodeError(f"format {fmt!r} needs \"build\": {BUILD_EXTERNAL!r}")
    counts = {FORMAT_SHORT: range(1, 2), FORMAT_STORY: STORY_ITEM_COUNTS,
              FORMAT_ALMANAC: ALMANAC_ITEM_COUNTS}.get(fmt, range(ITEM_COUNT, ITEM_COUNT + 1))
    items = _items(data["items"], counts=counts)
    midroll = _midroll(data["midroll_prompt"]) if "midroll_prompt" in data else None
    build = data.get("build")
    if build is not None and build != BUILD_EXTERNAL:
        raise EpisodeError(f"build: only {BUILD_EXTERNAL!r} is allowed (got {build!r})")
    if "playlist" in data and (problem := check_playlist_title(data["playlist"])):
        raise EpisodeError(problem)
    episode = Episode(
        id=_string(data["id"], "id"),
        topic=_string(data["topic"], "topic"),
        root=root,
        title=title,
        description=description,
        tags=_tags(data["tags"]),
        intro=intro,
        items=items,
        outro=_localized(data["outro"], "outro"),
        intro_image=_optional_string(data, "intro_image", "intro_image"),
        hook=hook,
        midroll_prompt=midroll,
        build=build,
        format=fmt,
        playlist=data.get("playlist"),
        skip_images=_skip_images(data.get("skip_images", [])),
    )
    _check_narration_langs(episode)
    return episode


def _skip_images(value: Any) -> tuple[str, ...]:
    if not isinstance(value, list) or \
            not all(isinstance(v, str) and len(v.strip()) >= 4 for v in value):
        raise EpisodeError("skip_images: must be a list of picture title parts "
                           "(4+ characters each)")
    return tuple(v.strip() for v in value)


def _words(text: str) -> int:
    return len(text.split())


def _check_narration_langs(episode: Episode) -> None:
    """Every narrated field must exist in the same languages as the intro,
    otherwise a language's audio track would have holes."""
    expected = set(episode.intro)
    fields: list[tuple[str, Localized]] = [("outro", episode.outro)]
    if episode.hook is not None:
        fields.append(("hook", episode.hook))
    if episode.midroll_prompt is not None:
        fields.append(("midroll_prompt.text", episode.midroll_prompt.text))
    for item in episode.items:
        # Headlines are on-screen/chapter labels: extra translations are allowed
        # (used for chapters in translated descriptions), missing ones are not.
        missing_headline = sorted(expected - set(item.headline))
        if missing_headline:
            raise EpisodeError(
                f"item #{item.rank}.headline: missing {', '.join(missing_headline)} "
                "(needed for every narration language)"
            )
        fields.append((f"item #{item.rank}.text", item.text))
        if item.teaser is not None:
            fields.append((f"item #{item.rank}.teaser", item.teaser))
    for name, loc in fields:
        if set(loc) != expected:
            missing = sorted(expected - set(loc))
            extra = sorted(set(loc) - expected)
            detail = "; ".join(
                part for part in (
                    f"missing {', '.join(missing)}" if missing else "",
                    f"extra {', '.join(extra)}" if extra else "",
                ) if part
            )
            raise EpisodeError(
                f"{name}: narration languages must match the intro "
                f"({', '.join(sorted(expected))}): {detail}"
            )


def _midroll(value: Any) -> Midroll:
    field = "midroll_prompt"
    if not isinstance(value, Mapping):
        raise EpisodeError(f"{field}: must be an object with after_rank and text")
    unknown = sorted(set(value) - _MIDROLL_FIELDS)
    if unknown:
        raise EpisodeError(f"{field}: unknown field(s): {', '.join(unknown)}")
    missing = sorted(_MIDROLL_FIELDS - set(value))
    if missing:
        raise EpisodeError(f"{field}: missing field(s): {', '.join(missing)}")
    rank = value["after_rank"]
    if isinstance(rank, bool) or not isinstance(rank, int):
        raise EpisodeError(f"{field}.after_rank: must be an integer")
    if not 1 <= rank <= ITEM_COUNT:
        raise EpisodeError(
            f"{field}.after_rank: must be between 1 and {ITEM_COUNT}, got {rank}"
        )
    return Midroll(after_rank=rank, text=_localized(value["text"], f"{field}.text"))


def _one_sentence(loc: Localized, field: str) -> Localized:
    for lang, text in loc.items():
        if len(_SENTENCE_BREAK.split(text.strip())) > 1:
            raise EpisodeError(f"{field}.{lang}: must be a single sentence")
    return loc


def check_playlist_title(value: Any) -> str | None:
    """Problem with a ``"playlist"`` value, or None."""
    if not isinstance(value, str) or not value.strip():
        return "playlist: must be a non-empty string (the exact playlist title)"
    if value != value.strip():
        return "playlist: no leading/trailing spaces (the title must match exactly)"
    if len(value) > PLAYLIST_TITLE_MAX:
        return f"playlist: too long ({len(value)} > {PLAYLIST_TITLE_MAX} characters)"
    if "<" in value or ">" in value:
        return "playlist: '<' and '>' are not allowed by YouTube"
    return None


def _string(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise EpisodeError(f"{field}: must be a string")
    if not value.strip():
        raise EpisodeError(f"{field}: must not be empty")
    return value


def _clip(data: Mapping[str, Any], field: str) -> str | None:
    value = _optional_string(data, "clip", field)
    if value is not None and not LOCAL_CLIP_RE.match(value):
        raise EpisodeError(f"{field}: must be 'local:<name>' (a-z, 0-9, -), got {value!r}")
    return value


def _optional_string(data: Mapping[str, Any], key: str, field: str) -> str | None:
    """``None`` if ``key`` is absent; otherwise it must be a non-empty string."""
    if key not in data:
        return None
    return _string(data[key], field)


def _localized(value: Any, field: str, *, max_len: int | None = None) -> Localized:
    if not isinstance(value, Mapping):
        raise EpisodeError(
            f"{field}: must be an object with key(s) {', '.join(REQUIRED_LANGS)} "
            f"(optional: {', '.join(lang for lang in LANGS if lang not in REQUIRED_LANGS)})"
        )
    unknown = sorted(set(value) - set(LANGS))
    if unknown:
        raise EpisodeError(f"{field}: unknown language(s): {', '.join(map(str, unknown))}")
    result: Localized = {}
    for lang in LANGS:
        where = f"{field}.{lang}"
        if lang not in value:
            if lang in REQUIRED_LANGS:
                raise EpisodeError(f"{where}: missing language")
            continue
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
        raise EpisodeError(f"tags: must be an object with key(s) {', '.join(REQUIRED_LANGS)}")
    unknown = sorted(set(value) - set(LANGS))
    if unknown:
        raise EpisodeError(f"tags: unknown language(s): {', '.join(map(str, unknown))}")
    result: dict[str, list[str]] = {}
    for lang in LANGS:
        where = f"tags.{lang}"
        if lang not in value:
            if lang in REQUIRED_LANGS:
                raise EpisodeError(f"{where}: missing language")
            continue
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


def _items(value: Any, counts: range = range(ITEM_COUNT, ITEM_COUNT + 1)) -> tuple[Item, ...]:
    if not isinstance(value, list):
        raise EpisodeError("items: must be a list")
    if len(value) not in counts:
        want = (f"exactly {counts.start}" if len(counts) == 1
                else f"{counts.start}-{counts.stop - 1}")
        raise EpisodeError(f"items: expected {want} items, got {len(value)}")
    count = len(value)
    items: list[Item] = []
    seen: set[int] = set()
    for i, raw in enumerate(value):
        where = f"items[{i}]"
        if not isinstance(raw, Mapping):
            raise EpisodeError(f"{where}: must be an object")
        unknown = sorted(set(raw) - _ITEM_FIELDS - _OPTIONAL_ITEM_FIELDS)
        if unknown:
            raise EpisodeError(f"{where}: unknown field(s): {', '.join(unknown)}")
        missing = sorted(_ITEM_FIELDS - set(raw))
        if missing:
            raise EpisodeError(f"{where}: missing field(s): {', '.join(missing)}")
        rank = raw["rank"]
        if isinstance(rank, bool) or not isinstance(rank, int):
            raise EpisodeError(f"{where}.rank: must be an integer")
        if not 1 <= rank <= count:
            raise EpisodeError(f"{where}.rank: must be between 1 and {count}, got {rank}")
        if rank in seen:
            raise EpisodeError(f"{where}.rank: duplicate rank {rank}")
        seen.add(rank)
        items.append(
            Item(
                rank=rank,
                headline=_localized(raw["headline"], f"{where}.headline", max_len=HEADLINE_MAX),
                text=_localized(raw["text"], f"{where}.text"),
                source=_source(raw["source"], f"{where}.source"),
                image=_optional_string(raw, "image", f"{where}.image"),
                teaser=(
                    _one_sentence(_localized(raw["teaser"], f"{where}.teaser"),
                                  f"{where}.teaser")
                    if "teaser" in raw else None
                ),
                clip=_clip(raw, f"{where}.clip"),
            )
        )
    items.sort(key=lambda it: it.rank, reverse=True)
    return tuple(items)
