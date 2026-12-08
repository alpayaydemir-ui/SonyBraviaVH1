"""Automatic YouTube playlists (docs/PUBLISH.md "Oynatma listeleri").

An episode may name a playlist in ``episode.json`` (``"playlist": "<exact title>"``). After a
successful upload, ``schedule`` calls :func:`add_episode`: the channel playlist with exactly
that title is found (``playlists.list mine=true``) or created public, and the video is added
(``playlistItems.insert``) unless it is already there. Position: before the first item of a
later episode (ep041 < ep042 ...), so a series stays in day order even when uploaded out of
order. Never raises: a playlist problem is a warning, the upload still counts.

Needs the ``youtube.force-ssl`` scope, which the upload token already has (upload.SCOPES).
Descriptions for new playlists: ``publish/playlists.json`` (title -> {"description": ...}).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from omnifacts.episode import check_playlist_title as check_title
from omnifacts.upload import Console, QuotaError, UploadError, describe_error, execute

PLAYLISTS_FILE = Path("publish/playlists.json")
DEFAULT_DESCRIPTION = "A series from OmniFacts: surprising, fact-checked facts."
QUOTA_COST = {"playlists.list": 1, "playlists.insert": 50, "playlistItems.list": 1,
              "playlistItems.insert": 50}

Sleep = Callable[[float], None]


def episode_playlist(episodes_dir: Path, episode: str) -> str | None:
    """The ``"playlist"`` title of ``episodes/<ep>/episode.json`` (None if absent/unreadable)."""
    try:
        data = json.loads((episodes_dir / episode / "episode.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    value = data.get("playlist") if isinstance(data, dict) else None
    return value if isinstance(value, str) and check_title(value) is None else None


def description_for(title: str, path: Path = PLAYLISTS_FILE) -> str:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        text = data[title]["description"]
    except (OSError, ValueError, KeyError, TypeError):
        return DEFAULT_DESCRIPTION
    return text if isinstance(text, str) and text.strip() else DEFAULT_DESCRIPTION


def find_or_create(youtube: Any, title: str, description: str, console: Console,
                   sleep: Sleep) -> str:
    """Id of the channel playlist titled exactly ``title``; created (public) if missing."""
    token = None
    while True:
        kwargs: dict[str, Any] = {"part": "snippet", "mine": True, "maxResults": 50}
        if token:
            kwargs["pageToken"] = token
        resp = execute(youtube.playlists().list(**kwargs), "playlists.list", console, sleep)
        for pl in resp.get("items") or []:
            if (pl.get("snippet") or {}).get("title") == title:
                return str(pl["id"])
        token = resp.get("nextPageToken")
        if not token:
            break
    body = {"snippet": {"title": title, "description": description, "defaultLanguage": "en"},
            "status": {"privacyStatus": "public"}}
    resp = execute(youtube.playlists().insert(part="snippet,status", body=body),
                   "playlists.insert", console, sleep)
    console.info(f"oynatma listesi oluşturuldu: {title} ({playlist_url(str(resp['id']))})")
    return str(resp["id"])


def list_videos(youtube: Any, playlist_id: str, console: Console, sleep: Sleep) -> list[str]:
    """Video ids in the playlist, in playlist order."""
    videos: list[str] = []
    token = None
    while True:
        kwargs: dict[str, Any] = {"part": "snippet", "playlistId": playlist_id,
                                  "maxResults": 50}
        if token:
            kwargs["pageToken"] = token
        resp = execute(youtube.playlistItems().list(**kwargs), "playlistItems.list",
                       console, sleep)
        for it in resp.get("items") or []:
            vid = ((it.get("snippet") or {}).get("resourceId") or {}).get("videoId")
            if vid:
                videos.append(str(vid))
        token = resp.get("nextPageToken")
        if not token:
            return videos


def add_video(youtube: Any, playlist_id: str, video_id: str, order: Mapping[str, str],
              console: Console, sleep: Sleep) -> str:
    """Add ``video_id`` ("added" / "already"). ``order``: video id -> sort key (episode name);
    the video goes before the first item with a larger key, else at the end."""
    videos = list_videos(youtube, playlist_id, console, sleep)
    if video_id in videos:
        return "already"
    key = order.get(video_id)
    position = next((i for i, v in enumerate(videos)
                     if key is not None and order.get(v) is not None and order[v] > key), None)
    snippet: dict[str, Any] = {"playlistId": playlist_id,
                               "resourceId": {"kind": "youtube#video", "videoId": video_id}}
    if position is not None:
        try:
            execute(youtube.playlistItems().insert(
                part="snippet", body={"snippet": {**snippet, "position": position}}),
                "playlistItems.insert", console, sleep)
            return "added"
        except QuotaError:
            raise
        except UploadError as exc:  # e.g. manualSortRequired: append instead
            console.warn(f"sıra {position} verilemedi ({exc}); sona ekleniyor")
    execute(youtube.playlistItems().insert(part="snippet", body={"snippet": snippet}),
            "playlistItems.insert", console, sleep)
    return "added"


def playlist_url(playlist_id: str) -> str:
    return f"https://www.youtube.com/playlist?list={playlist_id}"


def add_episode(youtube: Any, episode: str, video_id: str, *, episodes_dir: Path,
                order: Mapping[str, str], console: Console, sleep: Sleep,
                cache: dict[str, str] | None = None,
                descriptions: Path = PLAYLISTS_FILE) -> str | None:
    """Put the uploaded ``video_id`` into the episode's playlist, if it names one.
    Returns a short note for the queue, or None (no playlist). Never raises."""
    title = episode_playlist(episodes_dir, episode)
    if title is None:
        return None
    try:
        cache = {} if cache is None else cache
        if title not in cache:
            cache[title] = find_or_create(youtube, title, description_for(title, descriptions),
                                          console, sleep)
        state = add_video(youtube, cache[title], video_id, order, console, sleep)
    except Exception as exc:  # noqa: BLE001 - never fail the upload over a playlist
        console.warn(f"{episode}: oynatma listesine eklenemedi ({console.redact(describe_error(exc))[:200]}); "
                     "yükleme yine de başarılı")
        return f"playlist: hata ({type(exc).__name__})"
    console.info(f"{episode}: oynatma listesi {'zaten içeriyor' if state == 'already' else 'eklendi'}"
                 f" → {playlist_url(cache[title])}")
    return f"playlist: {'zaten vardı' if state == 'already' else 'eklendi'}"
