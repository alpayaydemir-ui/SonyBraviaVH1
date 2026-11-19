"""``omnifacts.schedule``: queue, slots, daily limit, hold/release — no network, no OAuth.

The Modal fetch (``omnifacts.cloud``, package P18) and the YouTube client are fakes.
"""

from __future__ import annotations

import io
import json
import os
import sys
import types
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from omnifacts import schedule
from omnifacts.schedule import Context, Item, Queue, load_queue, next_slot, save_queue
from omnifacts.upload import Console

from test_upload import FakeHttpError, FakeYouTube, fake_media, make_out_dir

NOW = datetime(2026, 11, 18, 13, 0, tzinfo=UTC)  # a Wednesday, 08:00 New York


def console() -> Console:
    return Console(out=io.StringIO(), err=io.StringIO())


def text(c: Console) -> str:
    assert isinstance(c.out, io.StringIO) and isinstance(c.err, io.StringIO)
    return c.out.getvalue() + c.err.getvalue()


class World:
    """Context with a fake fetch and a fake YouTube; records calls."""

    def __init__(self, tmp: Path, *, now: datetime = NOW, yt: FakeYouTube | None = None,
                 fetch_error: Exception | None = None) -> None:
        self.tmp = tmp
        self.queue_path = tmp / "publish" / "queue.json"
        self.yt = yt or FakeYouTube()
        self.fetched: list[tuple[str, str]] = []
        self.connects: list[str] = []
        self.fetch_error = fetch_error
        self.clock = now
        self.console = console()
        self.ctx = Context(queue_path=self.queue_path, console=self.console,
                           now=lambda: self.clock, fetch=self.fetch, connect=self.connect,
                           sleep=lambda s: None, media_factory=fake_media,
                           episodes_dir=tmp / "episodes")

    def fetch(self, channel: str, episode: str, dest: Path) -> Path:
        self.fetched.append((channel, episode))
        if self.fetch_error is not None:
            raise self.fetch_error
        return make_out_dir(dest)

    def connect(self, channel: str, c: Console) -> Any:
        self.connects.append(channel)
        return self.yt

    def run(self, *argv: str) -> int:
        return schedule.main(list(argv), context=self.ctx)

    def queue(self) -> Queue:
        return load_queue(self.queue_path)


@pytest.fixture(autouse=True)
def _no_real_modal(monkeypatch: pytest.MonkeyPatch) -> None:
    """Never reach Modal: without MODAL_TOKEN_* every client / volume lookup fails at once,
    and ``omnifacts.cloud`` is a fake module unless a test installs its own."""
    if not (os.environ.get("MODAL_TOKEN_ID") and os.environ.get("MODAL_TOKEN_SECRET")):
        try:
            import modal
        except ImportError:
            pass
        else:
            def refuse(*args: Any, **kwargs: Any) -> Any:
                raise AssertionError("tests must not use the real Modal client")

            monkeypatch.setattr(modal.Client, "from_env", refuse, raising=False)
            monkeypatch.setattr(modal.Volume, "from_name", refuse, raising=False)
    fake_cloud(monkeypatch, lambda argv: pytest.fail("omnifacts.cloud not mocked"))


def fake_cloud(monkeypatch: pytest.MonkeyPatch, main: Callable[[list[str]], int]) -> None:
    """Replace ``omnifacts.cloud`` (P18) in sys.modules and on the package."""
    import omnifacts

    module = types.SimpleNamespace(main=main)
    monkeypatch.setitem(sys.modules, "omnifacts.cloud", module)
    monkeypatch.setattr(omnifacts, "cloud", module, raising=False)


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def add_status_api(yt: FakeYouTube, status: dict[str, Any] | None = None) -> None:
    """``videos.list(part=status)`` answers with ``status``."""
    if status is not None:
        yt.video_status = status


# --- slots / DST ----------------------------------------------------------------------------


@pytest.mark.parametrize(("now", "expected"), [
    # March 2026: DST starts Sunday 8 March (EST −5 → EDT −4)
    (datetime(2026, 3, 6, 13, 0, tzinfo=UTC), "2026-03-07T20:00:00Z"),  # Sat, EST
    (datetime(2026, 3, 7, 13, 0, tzinfo=UTC), "2026-03-08T19:00:00Z"),  # Sun, EDT
    # November 2026: DST ends Sunday 1 November (EDT −4 → EST −5)
    (datetime(2026, 10, 30, 13, 0, tzinfo=UTC), "2026-10-31T19:00:00Z"),  # Sat, EDT
    (datetime(2026, 10, 31, 13, 0, tzinfo=UTC), "2026-11-01T20:00:00Z"),  # Sun, EST
])
def test_next_slot_dst(now: datetime, expected: str) -> None:
    assert schedule._iso(next_slot(Queue(), "omnifacts", now)) == expected


def test_next_slot_crosses_dst_over_taken_days() -> None:
    """Days before the switch are taken: the first free one is after it."""
    q = Queue([Item("omnifacts", f"ep{i}", "scheduled", publish_at=schedule._iso(
        schedule.slot_on(datetime(2026, 3, d).date()))) for i, d in enumerate((6, 7))])
    slot = next_slot(q, "omnifacts", datetime(2026, 3, 5, 13, 0, tzinfo=UTC))
    assert schedule._iso(slot) == "2026-03-08T19:00:00Z"
    assert slot.astimezone(schedule.PUBLISH_TZ).hour == 15


def test_next_slot_late_evening_new_york_date() -> None:
    """03:00 UTC is still the previous day in New York: the slot is New York's tomorrow."""
    slot = next_slot(Queue(), "omnifacts", datetime(2026, 11, 19, 3, 0, tzinfo=UTC))
    assert schedule._iso(slot) == "2026-11-19T20:00:00Z"


def test_next_slot_skips_taken_days_per_channel(world: World) -> None:
    q = Queue([
        Item("omnifacts", "ep003", "scheduled", publish_at="2026-11-19T20:00:00Z"),
        Item("omnifacts", "ep004", "published", publish_at="2026-11-20T20:00:00Z"),
        Item("omnifacts", "ep005", "held"),
        Item("other", "ep009", "scheduled", publish_at="2026-11-21T20:00:00Z"),
    ])
    assert schedule._iso(next_slot(q, "omnifacts", NOW)) == "2026-11-21T20:00:00Z"
    assert schedule._iso(next_slot(q, "other", NOW)) == "2026-11-19T20:00:00Z"


def test_next_slot_cli(world: World) -> None:
    assert world.run("next-slot") == 0
    out = text(world.console)
    assert "2026-11-19T20:00:00Z" in out and "23:00 TR" in out


# --- queue file -------------------------------------------------------------------------------


def test_add_and_list(world: World) -> None:
    ep = world.tmp / "episodes" / "ep003"
    ep.mkdir(parents=True)
    (ep / "episode.json").write_text(json.dumps({"title": {"en": "10 Deep Sea Facts"}}))
    assert world.run("add", "ep003") == 0
    assert world.run("add", "ep003") == 0  # idempotent
    assert world.run("add", "ep004") == 0
    data = json.loads(world.queue_path.read_text())
    assert data["version"] == 1
    assert [(i["episode"], i["status"], i["channel"]) for i in data["items"]] == [
        ("ep003", "queued", "omnifacts"), ("ep004", "queued", "omnifacts")]
    assert data["items"][0]["title"] == "10 Deep Sea Facts"
    for key in ("channel", "episode", "status", "publish_at", "video_id", "notes"):
        assert key in data["items"][0]
    assert world.run("list") == 0
    assert "ep004" in text(world.console)


def test_add_rejects_bad_names(world: World) -> None:
    assert world.run("add", "../etc") == 1
    assert not world.queue_path.exists()


def test_repo_queue_file_is_empty_and_valid() -> None:
    path = Path(__file__).resolve().parents[1] / "publish" / "queue.json"
    assert load_queue(path).items == []


# --- run -----------------------------------------------------------------------------------------


def test_run_uploads_next_queued_with_publish_at(world: World) -> None:
    world.run("add", "ep003")
    world.run("add", "ep004")
    assert world.run("run") == 0
    q = world.queue()
    first, second = q.items
    assert world.fetched == [("omnifacts", "ep003")]
    assert first.status == "scheduled"
    assert first.video_id == "vid12345678"
    assert first.publish_at == "2026-11-19T20:00:00Z"
    assert first.uploaded_at == "2026-11-18T13:00:00Z"
    assert first.title == "10 Space Facts You Never Knew"
    assert second.status == "queued"
    kwargs = world.yt.kwargs("videos.insert")
    assert kwargs["body"]["status"] == {
        "privacyStatus": "private", "selfDeclaredMadeForKids": False,
        "containsSyntheticMedia": True, "publishAt": "2026-11-19T20:00:00Z"}


def test_run_at_most_one_upload_per_day(world: World) -> None:
    for ep in ("ep003", "ep004", "ep005"):
        world.run("add", ep)
    assert world.run("run") == 0
    world.clock = NOW + timedelta(hours=5)  # same (Pacific) day
    assert world.run("run") == 0
    assert world.fetched == [("omnifacts", "ep003")]
    assert "bugün zaten 1 video" in text(world.console)
    world.clock = NOW + timedelta(days=1)
    assert world.run("run") == 0
    q = world.queue()
    assert [i.status for i in q.items] == ["scheduled", "scheduled", "queued"]
    assert q.items[1].publish_at == "2026-11-20T20:00:00Z"  # next free day


def test_quota_error_keeps_item_queued(tmp_path: Path) -> None:
    yt = FakeYouTube(errors={"videos.insert": [FakeHttpError(403, "quotaExceeded")]})
    w = World(tmp_path, yt=yt)
    w.run("add", "ep003")
    assert w.run("run") == 0
    item = w.queue().items[0]
    assert item.status == "queued"
    assert item.video_id is None and item.uploaded_at is None
    assert "kota" in item.notes
    # the next day it is tried again (and the quota hit did not count as an upload)
    w.clock = NOW + timedelta(days=1)
    assert w.run("run") == 0
    assert w.queue().items[0].status == "scheduled"
    assert w.queue().items[0].attempts == 2


def test_other_upload_error_marks_failed_and_release_requeues(tmp_path: Path) -> None:
    w = World(tmp_path, yt=FakeYouTube(handle="@SomeoneElse", title="Other"))
    w.run("add", "ep003")
    assert w.run("run") == 1
    item = w.queue().items[0]
    assert item.status == "failed" and "yanlış kanal" in item.notes
    assert w.run("release", "ep003") == 0
    assert w.queue().items[0].status == "queued"


def test_fetch_failure_keeps_queued(tmp_path: Path) -> None:
    w = World(tmp_path, fetch_error=RuntimeError("volume has no /builds/omnifacts/ep003"))
    w.run("add", "ep003")
    assert w.run("run") == 1
    item = w.queue().items[0]
    assert item.status == "queued" and "build indirilemedi" in item.notes
    assert w.connects == []  # no OAuth when there is nothing to upload


def test_run_with_empty_queue(world: World) -> None:
    assert world.run("run") == 0
    assert "bekleyen bölüm yok" in text(world.console)
    assert world.fetched == []


def test_run_marks_past_items_published(world: World) -> None:
    save_queue(world.queue_path, Queue([
        Item("omnifacts", "ep001", "scheduled", publish_at="2026-11-17T20:00:00Z",
             video_id="a1"),
        Item("omnifacts", "ep002", "scheduled", publish_at="2026-11-19T20:00:00Z",
             video_id="a2")]))
    world.run("run")
    assert [i.status for i in world.queue().items] == ["published", "scheduled"]


def test_run_uses_cloud_module_when_no_fetch_given(tmp_path: Path,
                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    """Default fetch calls ``omnifacts.cloud.main(['fetch', EP, '--out', DIR])`` (P18, mocked)."""
    calls: list[list[str]] = []

    def fake_main(argv: list[str]) -> int:
        calls.append(argv)
        make_out_dir(Path(argv[argv.index("--out") + 1]))
        return 0

    fake_cloud(monkeypatch, fake_main)
    w = World(tmp_path)
    w.ctx.fetch = schedule.cloud_fetch
    w.run("add", "ep003")
    assert w.run("run") == 0
    assert calls and calls[0][:2] == ["fetch", "ep003"] and calls[0][-2:] == ["--channel", "omnifacts"]
    assert w.queue().items[0].status == "scheduled"


def test_cloud_fetch_failure_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_cloud(monkeypatch, lambda argv: 3)
    with pytest.raises(schedule.ScheduleError, match="çıkış kodu 3"):
        schedule.cloud_fetch("omnifacts", "ep003", tmp_path)


# --- hold / release ---------------------------------------------------------------------------------


def _scheduled_world(tmp_path: Path) -> World:
    w = World(tmp_path)
    w.run("add", "ep003")
    assert w.run("run") == 0
    add_status_api(w.yt)
    w.yt.calls.clear()
    return w


def _status_updates(yt: FakeYouTube) -> list[dict[str, Any]]:
    return [kw["body"] for name, kw in yt.calls if name == "videos.update"]


def test_hold_removes_publish_at(tmp_path: Path) -> None:
    w = _scheduled_world(tmp_path)
    assert w.run("hold", "ep003") == 0
    (body,) = _status_updates(w.yt)
    assert body["id"] == "vid12345678"
    assert body["status"]["privacyStatus"] == "private"
    assert "publishAt" not in body["status"]
    assert body["status"]["containsSyntheticMedia"] is True  # status part kept
    assert "uploadStatus" not in body["status"]  # read-only fields not sent
    item = w.queue().items[0]
    assert item.status == "held" and item.publish_at is None
    assert item.video_id == "vid12345678"


def test_release_reschedules_to_next_free_slot(tmp_path: Path) -> None:
    w = _scheduled_world(tmp_path)
    w.run("hold", "ep003")
    w.clock = NOW + timedelta(days=1)  # ep004 took Friday meanwhile
    w.run("add", "ep004")
    w.run("run")
    w.yt.calls.clear()
    assert w.run("release", "ep003") == 0
    (body,) = _status_updates(w.yt)
    assert body["status"]["publishAt"] == "2026-11-21T20:00:00Z"
    item = w.queue().find("ep003")
    assert item.status == "scheduled" and item.publish_at == "2026-11-21T20:00:00Z"


def test_release_at_explicit_time(tmp_path: Path) -> None:
    w = _scheduled_world(tmp_path)
    w.run("hold", "ep003")
    assert w.run("release", "ep003", "--at", "2026-11-25T15:00:00-05:00") == 0
    assert _status_updates(w.yt)[-1]["status"]["publishAt"] == "2026-11-25T20:00:00Z"


def test_release_in_the_past_is_refused(tmp_path: Path) -> None:
    w = _scheduled_world(tmp_path)
    w.run("hold", "ep003")
    assert w.run("release", "ep003", "--at", "2026-11-18T08:00:00-05:00") == 1
    assert w.queue().items[0].status == "held"


def test_hold_queued_needs_no_api_and_release_requeues(world: World) -> None:
    world.run("add", "ep003")
    assert world.run("hold", "ep003") == 0
    assert world.connects == []
    assert world.run("run") == 0
    assert world.fetched == []  # held items are not uploaded
    assert world.run("release", "ep003") == 0
    assert world.queue().items[0].status == "queued"


def test_hold_refuses_already_public_video(tmp_path: Path) -> None:
    w = _scheduled_world(tmp_path)
    add_status_api(w.yt, {"privacyStatus": "public"})
    assert w.run("hold", "ep003") == 1
    assert "zaten yayında" in text(w.console)
    assert w.queue().items[0].status == "scheduled"


def test_hold_after_publish_time(tmp_path: Path) -> None:
    w = _scheduled_world(tmp_path)
    w.clock = NOW + timedelta(days=2)
    assert w.run("hold", "ep003") == 1
    assert _status_updates(w.yt) == []


def test_hold_unknown_episode(world: World) -> None:
    assert world.run("hold", "ep404") == 1
    assert "kuyrukta yok" in text(world.console)


# --- preview -------------------------------------------------------------------------------------------


def test_preview_turkish_with_studio_link_and_tr_time(tmp_path: Path) -> None:
    w = _scheduled_world(tmp_path)
    w.run("add", "ep004")
    w.run("add", "ep005")
    save = w.queue()
    save.items.append(Item("omnifacts", "ep006", "failed", notes="2026-11-17 yanlış kanal"))
    save_queue(w.queue_path, save)
    w.console = w.ctx.console = console()
    assert w.run("preview") == 0
    out = text(w.console)
    assert "19 Kasım Perşembe 15:00 New York (23:00 TR)" in out
    assert "https://studio.youtube.com/video/vid12345678/edit" in out
    assert "10 Space Facts You Never Knew" in out
    # projected: one upload per daily run → Friday and Saturday
    assert "20 Kasım Cuma 15:00 New York (23:00 TR) — ep004" in out
    assert "21 Kasım Cumartesi 15:00 New York (23:00 TR) — ep005" in out
    assert "tahmini" in out
    assert "Dikkat" in out and "ep006" in out
    assert "mode: hold" in out


def test_preview_only_next_seven_days(world: World) -> None:
    save_queue(world.queue_path, Queue([
        Item("omnifacts", "ep010", "scheduled", publish_at="2026-12-01T20:00:00Z",
             video_id="far")]))
    assert world.run("preview", "--markdown") == 0
    out = text(world.console)
    assert "ep010" not in out and "zamanlanmış video yok" in out
    assert out.startswith("## ")


def test_tr_line_summer_time() -> None:
    assert schedule._tr_line(schedule.slot_on(datetime(2026, 7, 1).date())) == \
        "1 Temmuz Çarşamba 15:00 New York (22:00 TR)"


# --- secrets ----------------------------------------------------------------------------------------------


def test_default_connect_never_prints_env_token(tmp_path: Path,
                                                monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "1//fake-env-refresh-QQ99zzXXyy"
    monkeypatch.setenv("YT_TOKEN_JSON_OMNIFACTS", json.dumps({"refresh_token": secret,
                                                              "token": "tok-ABCDEF-123"}))
    monkeypatch.setenv("CI", "true")
    c = console()

    def boom(auth: Any, cons: Console) -> Any:
        raise schedule.UploadError(f"refresh failed for {auth.token_json}")

    monkeypatch.setattr(schedule.upload, "connect_auth", boom)
    w = World(tmp_path)
    w.ctx.connect = schedule.default_connect
    w.ctx.console = w.console = c
    w.run("add", "ep003")
    assert w.run("run") == 1
    out = text(c) + w.queue_path.read_text()
    assert secret not in out and "tok-ABCDEF-123" not in out
    assert "ortam değişkeni YT_TOKEN_JSON_OMNIFACTS" in out

