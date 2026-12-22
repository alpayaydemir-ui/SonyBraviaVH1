"""``omnifacts.playlist`` + the schedule hooks: find/create, skip duplicates, day order,
never failing the upload. Fake YouTube only (no network, no OAuth)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from omnifacts.episode import EpisodeError, check_playlist_title, load_episode

from test_schedule import World, _external, text
from test_upload import FakeHttpError, FakeRequest, FakeYouTube, _Resource

TITLE = "OmniFacts Advent Calendar 2026 🎄 24 Days of Holiday Facts"


class PlaylistYouTube(FakeYouTube):
    """FakeYouTube + playlists / playlistItems kept in memory."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.store: dict[str, dict[str, Any]] = {}  # id -> {"title", "items": [video ids]}
        self.fail_inserts = False

    def request(self, name: str, method: str, kwargs: dict[str, Any]) -> Any:
        key = f"{name}.{method}"
        if not key.startswith("playlist"):
            return super().request(name, method, kwargs)
        self.calls.append((key, kwargs))
        errors = self.errors.setdefault(key, [])
        if key == "playlists.list":
            return FakeRequest({"items": [{"id": i, "snippet": {"title": p["title"]}}
                                          for i, p in self.store.items()]}, errors)
        if key == "playlists.insert":
            pid = f"PL{len(self.store) + 1}"
            self.store[pid] = {"title": kwargs["body"]["snippet"]["title"], "items": [],
                                   "body": kwargs["body"]}
            return FakeRequest({"id": pid}, errors)
        if key == "playlistItems.list":
            items = self.store[kwargs["playlistId"]]["items"]
            return FakeRequest({"items": [{"id": v, "snippet": {"resourceId": {"videoId": v}}}
                                          for v in items]}, errors)
        if key == "playlistItems.insert":
            if self.fail_inserts:
                errors.append(FakeHttpError(400, "badRequest"))
            sn = kwargs["body"]["snippet"]
            items = self.store[sn["playlistId"]]["items"]
            req = FakeRequest({"id": "item"}, errors)
            pos = sn.get("position", len(items))
            vid = sn["resourceId"]["videoId"]
            original = req.execute

            def execute() -> Any:
                out = original()
                items.insert(pos, vid)
                return out
            req.execute = execute  # type: ignore[method-assign]
            return req
        if key == "playlistItems.delete":
            for p in self.store.values():
                if kwargs["id"] in p["items"]:
                    p["items"].remove(kwargs["id"])
            return FakeRequest({}, errors)
        raise AssertionError(key)

    def __getattr__(self, name: str) -> Any:
        if name in ("playlists", "playlistItems"):
            return lambda: _Resource(self, name)
        return super().__getattr__(name)


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path, yt=PlaylistYouTube())


def _with_playlist(world: World, episode: str) -> Path:
    media = _external(world, episode)
    f = world.tmp / "episodes" / episode / "episode.json"
    data = json.loads(f.read_text(encoding="utf-8"))
    data["playlist"] = TITLE
    f.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return media


def test_playlist_field_validated(tmp_path: Path) -> None:
    from conftest import make_episode_dict

    assert check_playlist_title(TITLE) is None
    for bad in ("", " x", "a" * 151, "a<b", 3):
        assert check_playlist_title(bad)
    data = make_episode_dict()
    data["playlist"] = "x>y"
    (tmp_path / "episode.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(EpisodeError, match="playlist"):
        load_episode(tmp_path)


def test_upload_file_creates_playlist_and_keeps_day_order(world: World) -> None:
    yt: PlaylistYouTube = world.yt  # type: ignore[assignment]
    (world.queue_path.parent).mkdir(parents=True, exist_ok=True)
    (world.queue_path.parent / "playlists.json").write_text(
        json.dumps({TITLE: {"description": "Daily facts."}}), encoding="utf-8")
    for ep, vid in (("ep043", "v43"), ("ep041", "v41")):
        media = _with_playlist(world, ep)
        yt.video_id = vid
        assert world.run("upload-file", ep, "--media", str(media)) == 0, text(world.console)
    (pid, pl), = yt.store.items()
    assert pl["title"] == TITLE and pl["body"]["status"]["privacyStatus"] == "public"
    assert pl["body"]["snippet"]["description"] == "Daily facts."
    assert pl["items"] == ["v41", "v43"]  # day 1 first, though uploaded second
    assert "playlist: eklendi" in world.queue().find("ep041").notes
    # sync: everything already there, nothing inserted, existing playlist reused
    n = len([k for k, _ in yt.calls if k == "playlistItems.insert"])
    assert world.run("playlist-sync") == 0, text(world.console)
    assert len([k for k, _ in yt.calls if k == "playlistItems.insert"]) == n
    assert "zaten içeriyor" in text(world.console) and len(yt.store) == 1


def test_playlist_error_never_fails_upload(world: World) -> None:
    yt: PlaylistYouTube = world.yt  # type: ignore[assignment]
    yt.store["PLx"] = {"title": TITLE, "items": []}  # made by hand: reused
    yt.fail_inserts = True
    media = _with_playlist(world, "ep041")
    assert world.run("upload-file", "ep041", "--media", str(media)) == 0, text(world.console)
    item = world.queue().find("ep041")
    assert item.status == "published" and "playlist: hata" in item.notes
    assert "yükleme yine de başarılı" in text(world.console)
    assert len(yt.store) == 1


def test_no_playlist_field_no_playlist_calls(world: World) -> None:
    media = _external(world, "ep020")
    assert world.run("upload-file", "ep020", "--media", str(media)) == 0
    assert not [k for k, _ in world.yt.calls if k.startswith("playlist")]


def test_sync_uses_map_covers_shorts_and_removes_only_listed(world: World) -> None:
    yt: PlaylistYouTube = world.yt  # type: ignore[assignment]
    publish = world.queue_path.parent
    publish.mkdir(parents=True, exist_ok=True)
    yt.store["PL1"] = {"title": "Old", "items": ["foreign", "keep"]}
    (publish / "playlist_map.json").write_text(json.dumps(
        {"playlists": {TITLE: ["ep005"]}, "remove": {"Old": ["foreign"]}}), encoding="utf-8")
    (publish / "shorts.json").write_text(json.dumps({"items": [
        {"channel": "omnifacts", "episode": "ep005-r01", "status": "scheduled",
         "video_id": "short1"}]}), encoding="utf-8")
    assert world.run("playlist-sync") == 0, text(world.console)
    assert yt.store["PL1"]["items"] == ["keep"]
    assert yt.store["PL2"]["items"] == ["short1"]


def test_repo_map_is_consistent() -> None:
    root = Path(__file__).resolve().parents[1] / "publish"
    data = json.loads((root / "playlist_map.json").read_text(encoding="utf-8"))
    episodes = [e for eps in data["playlists"].values() for e in eps]
    assert len(episodes) == len(set(episodes))
    descriptions = json.loads((root / "playlists.json").read_text(encoding="utf-8"))
    assert set(data["playlists"]) <= set(descriptions)
    assert all(check_playlist_title(t) is None for t in data["playlists"])
