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

from test_upload import FakeHttpError, FakeRequest, FakeYouTube, fake_media, make_out_dir

NOW = datetime(2026, 11, 18, 13, 0, tzinfo=UTC)  # a Wednesday, 08:00 New York


@pytest.fixture(autouse=True)
def daily_cadence(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests cover the slot/queue logic with a daily cadence; the real
    Mon/Wed/Fri cadence and the upload window are covered in test_cadence.py."""
    monkeypatch.setattr(schedule, "LONG_WEEKDAYS", tuple(range(7)))
    monkeypatch.setattr(schedule, "MAX_LEAD_DAYS", 10_000)


def console() -> Console:
    return Console(out=io.StringIO(), err=io.StringIO())


def text(c: Console) -> str:
    assert isinstance(c.out, io.StringIO) and isinstance(c.err, io.StringIO)
    return c.out.getvalue() + c.err.getvalue()


def build_info(episode: str, status: str = "ok", schema: int = 2,
               missing: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {"schema": schema, "channel": "omnifacts", "episode": episode, "status": status,
            "missing_images": missing or [], "error": None}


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
        self.builds: dict[str, dict[str, Any] | None] = {}  # episode -> build_info (default ok)
        self.ctx = Context(queue_path=self.queue_path, console=self.console,
                           now=lambda: self.clock, fetch=self.fetch, connect=self.connect,
                           sleep=lambda s: None, media_factory=fake_media,
                           episodes_dir=tmp / "episodes", build_info=self.build_info)

    def build_info(self, channel: str, episode: str) -> dict[str, Any] | None:
        return self.builds.get(episode, build_info(episode))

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


def test_repo_queue_file_is_valid() -> None:
    """publish/queue.json is live data (the bot commits it): check the schema, not contents."""
    import re
    from dataclasses import fields as dc_fields

    path = Path(__file__).resolve().parents[1] / "publish" / "queue.json"
    raw = path.read_text(encoding="utf-8")
    doc = json.loads(raw)
    assert set(doc) == {"version", "items"} and doc["version"] == 1
    assert isinstance(doc["items"], list)
    names = {f.name for f in dc_fields(Item)}
    for entry in doc["items"]:
        assert isinstance(entry, dict) and set(entry) <= names, entry
        assert {"channel", "episode", "status"} <= set(entry), entry
    queue = load_queue(path)  # rejects unknown statuses
    from omnifacts.upload import PROFILES
    seen = set()
    for item in queue.items:
        assert item.channel in PROFILES
        assert schedule._EP_RE.match(item.episode)
        assert (item.channel, item.episode) not in seen, f"duplicate {item.episode}"
        seen.add((item.channel, item.episode))
        assert item.status in schedule.STATUSES
        assert isinstance(item.attempts, int) and item.attempts >= 0
        for stamp in (item.publish_at, item.added_at, item.uploaded_at):
            assert stamp is None or re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", stamp)
        assert item.video_id is None or re.fullmatch(r"[A-Za-z0-9_-]{11}", item.video_id)
        if item.status == "scheduled":
            assert item.video_id and item.publish_at
    # no secrets / personal data
    for needle in (r"refresh_token", r"client_secret", r"access_token", r"ya29\.",
                   r"1//0", r"\bya29", r"MODAL_TOKEN", r"ak-[A-Za-z0-9]{8,}",
                   r"as-[A-Za-z0-9]{8,}", r"[\w.+-]+@[\w-]+\.[\w.]+", r"/home/", r"\\Users\\"):
        assert not re.search(needle, raw), f"queue.json matches {needle!r}"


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



# --- workflow "Commit queue" step on a dirty tree (real git, local bare remote) ------------------------

ROOT = Path(__file__).resolve().parents[1]


def _commit_step(workflow: str) -> str:
    yaml = pytest.importorskip("yaml")
    doc = yaml.safe_load((ROOT / ".github" / "workflows" / workflow).read_text())
    for job in doc["jobs"].values():
        for step in job["steps"]:
            if step.get("name") == "Commit queue":
                return str(step["run"])
    raise AssertionError(f"{workflow}: no 'Commit queue' step")


def _git(cwd: Path, *args: str) -> str:
    import subprocess
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                          text=True).stdout


@pytest.mark.parametrize("workflow", ["cloud-build.yml", "daily-publish.yml"])
def test_commit_step_pushes_only_queue_from_dirty_tree(tmp_path: Path, workflow: str) -> None:
    """Run 44505290948: pip rewrote tracked build/lib/*, so pull --rebase refused to run."""
    import shutil
    import subprocess
    if shutil.which("git") is None or shutil.which("bash") is None:
        pytest.skip("git/bash missing")
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")

    def git(cwd: Path, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                              text=True, env=env).stdout

    remote, seed, ci, other = (tmp_path / n for n in ("remote.git", "seed", "ci", "other"))
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    git(tmp_path, "clone", "-q", str(remote), str(seed))
    (seed / "publish").mkdir()
    (seed / "publish" / "queue.json").write_text('{"version": 1, "items": []}\n')
    (seed / "build" / "lib").mkdir(parents=True)
    (seed / "build" / "lib" / "cloud.py").write_text("old\n")       # tracked by mistake
    (seed / "README").write_text("r\n")
    git(seed, "add", "-A")
    git(seed, "commit", "-q", "-m", "seed")
    git(seed, "push", "-q", "origin", "HEAD:main")

    git(tmp_path, "clone", "-q", str(remote), str(ci))
    # Someone pushes in the meantime → the CI clone must rebase before pushing.
    git(tmp_path, "clone", "-q", str(remote), str(other))
    (other / "README").write_text("r2\n")
    git(other, "commit", "-q", "-am", "concurrent")
    git(other, "push", "-q")

    # The job's leftovers: queue change + modified tracked file + untracked junk.
    (ci / "publish" / "queue.json").write_text('{"version": 1, "items": [{"episode": "ep003"}]}\n')
    (ci / "build" / "lib" / "cloud.py").write_text("rebuilt by pip\n")
    (ci / "src" / "x.egg-info").mkdir(parents=True)
    (ci / "src" / "x.egg-info" / "PKG-INFO").write_text("junk\n")
    (ci / "stray.txt").write_text("junk\n")

    proc = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", _commit_step(workflow)],
                          cwd=ci, capture_output=True, text=True,
                          env={**env, "COMMIT_MSG": "publish: queue ep003", "MODE": "run",
                               "EPISODE": ""})
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "push edildi" in proc.stdout

    git(other, "pull", "-q")
    assert '"ep003"' in (other / "publish" / "queue.json").read_text()
    assert (other / "README").read_text() == "r2\n"
    assert (other / "build" / "lib" / "cloud.py").read_text() == "old\n"
    assert not (other / "stray.txt").exists()
    assert git(other, "show", "--name-only", "--format=%s", "HEAD").split() == \
        ["publish:", "queue", "ep003", "publish/queue.json"]


def test_commit_step_noop_when_queue_unchanged(tmp_path: Path) -> None:
    import shutil
    import subprocess
    if shutil.which("git") is None:
        pytest.skip("git missing")
    _git(tmp_path, "init", "-q")
    (tmp_path / "publish").mkdir()
    (tmp_path / "publish" / "queue.json").write_text("{}\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "commit", "-q", "-m", "seed")
    proc = subprocess.run(["bash", "-e", "-c", _commit_step("cloud-build.yml")], cwd=tmp_path,
                          capture_output=True, text=True, env={**os.environ, "COMMIT_MSG": "x"})
    assert proc.returncode == 0 and "değişmedi" in proc.stdout


# --- build status gate (build_info.json from P18) -------------------------------------------------


def test_add_skips_needs_review_build(world: World) -> None:
    world.builds["ep005"] = build_info("ep005", "needs_review", missing=[
        {"segment": "hook", "have": 0, "need": 1}, {"segment": "item_3", "have": 1, "need": 3}])
    assert world.run("add", "ep005") == schedule.ADD_SKIPPED
    assert world.queue().items == []
    assert "inceleme gerekiyor: ep005 (eksik segmentler: hook 0/1, item_3 1/3)" in \
        text(world.console)


@pytest.mark.parametrize("info, needle", [
    (None, "build bulunamadı: ep006"),
    (build_info("ep006", schema=1), "eski build: ep006 (schema 1)"),
    ({k: v for k, v in build_info("ep006").items() if k != "schema"}, "eski build: ep006"),
    (build_info("ep006", "failed") | {"error": "boom"}, "build başarısız: ep006"),
])
def test_add_skips_unready_builds(world: World, info: dict[str, Any] | None,
                                  needle: str) -> None:
    world.builds["ep006"] = info
    assert world.run("add", "ep006") == schedule.ADD_SKIPPED
    assert world.queue().items == [] and needle in text(world.console)


def test_add_ok_build_and_no_build_check(world: World) -> None:
    world.builds["ep008"] = None
    assert world.run("add", "ep007") == 0
    assert world.run("add", "--no-build-check", "ep008") == 0
    assert [i.episode for i in world.queue().items] == ["ep007", "ep008"]


def test_cloud_build_info_reads_volume(monkeypatch: pytest.MonkeyPatch) -> None:
    files = {"/builds/omnifacts/ep003/build_info.json":
             json.dumps(build_info("ep003", "needs_review",
                                   missing=[{"segment": "hook", "have": 0, "need": 1}])).encode(),
             "/builds/omnifacts/ep004/build_failed.json":
             json.dumps(build_info("ep004", "failed")).encode()}

    class Backend:
        def read_bytes(self, path: str) -> bytes | None:
            return files.get(path)

    module = types.SimpleNamespace(main=None, ModalBackend=Backend, VOLUME_BUILDS="/builds",
                                   BUILD_INFO="build_info.json",
                                   BUILD_FAILED="build_failed.json")
    monkeypatch.setitem(sys.modules, "omnifacts.cloud", module)
    info = schedule.cloud_build_info("omnifacts", "ep003")
    assert info is not None and info["status"] == "needs_review"
    assert schedule.cloud_build_info("omnifacts", "ep004")["status"] == "failed"  # type: ignore[index]
    assert schedule.cloud_build_info("omnifacts", "ep009") is None


def test_build_info_matches_p18_format(monkeypatch: pytest.MonkeyPatch) -> None:
    """Our reader understands the document P18 writes (needs_review + missing_images)."""
    import importlib
    monkeypatch.delitem(sys.modules, "omnifacts.cloud")  # the autouse fake → real module
    cloud = importlib.import_module("omnifacts.cloud")
    t = datetime(2026, 11, 19, tzinfo=UTC)
    info = cloud.make_build_info(channel="omnifacts", episode="ep003", status="needs_review",
                                 style=None, started_at=t, finished_at=t,
                                 missing_images=[{"segment": "hook", "have": 0, "need": 1}])
    assert schedule.build_problem("ep003", info) == \
        "inceleme gerekiyor: ep003 (eksik segmentler: hook 0/1)"
    ok = cloud.make_build_info(channel="omnifacts", episode="ep003", status="ok", style=None,
                               started_at=t, finished_at=t)
    assert schedule.build_problem("ep003", ok) is None


# --- upload-file (a video rendered outside the pipeline, "build": "external") --------------------


def _external(world: World, episode: str = "ep020") -> Path:
    """episodes/<ep>/episode.json in the world + media/<ep>/video.mp4 + thumbnail.jpg."""
    from PIL import Image

    from conftest import make_episode_dict

    data = make_episode_dict()
    data.update(id=episode, build="external")
    ep_dir = world.tmp / "episodes" / episode
    ep_dir.mkdir(parents=True)
    (ep_dir / "episode.json").write_text(json.dumps(data), encoding="utf-8")
    media = world.tmp / "media" / episode
    media.mkdir(parents=True)
    (media / "video.mp4").write_bytes(b"\0" * 4096)
    Image.new("RGB", (64, 36), (10, 20, 30)).save(media / "thumbnail.jpg")
    return media


def test_upload_file_now_public_and_recorded(world: World) -> None:
    media = _external(world)
    assert world.run("upload-file", "ep020", "--media", str(media)) == 0, text(world.console)
    (item,) = world.queue().items
    assert (item.episode, item.status, item.video_id) == ("ep020", "published", "vid12345678")
    assert item.publish_at == item.uploaded_at == "2026-11-18T13:00:00Z"
    assert item.title == "Title (en)"
    body = world.yt.kwargs("videos.insert")["body"]
    assert body["status"] == {"privacyStatus": "public", "selfDeclaredMadeForKids": False,
                              "containsSyntheticMedia": True}
    assert body["snippet"]["title"] == "Title (en)"
    assert sorted(body["localizations"]) == ["es", "pt"]
    thumb = world.yt.kwargs("thumbnails.set")["media_body"]
    assert (thumb["path"].name, thumb["mimetype"]) == ("thumbnail.jpg", "image/jpeg")
    assert not [k for k, _ in world.yt.calls if k == "captions.insert"]
    # the daily run never uploads it again
    world.clock = NOW + timedelta(days=1)
    assert world.run("run") == 0
    assert world.fetched == []
    assert world.run("upload-file", "ep020", "--media", str(media)) == 1
    assert "zaten kuyrukta" in text(world.console)


def test_upload_file_scheduled_and_takes_over_queued_item(world: World) -> None:
    media = _external(world)
    world.run("add", "ep020", "--no-build-check")
    assert world.run("upload-file", "ep020", "--media", str(media),
                     "--at", "2026-11-19T15:00:00-05:00") == 0, text(world.console)
    (item,) = world.queue().items
    assert (item.status, item.publish_at) == ("scheduled", "2026-11-19T20:00:00Z")
    assert world.yt.kwargs("videos.insert")["body"]["status"]["privacyStatus"] == "private"
    assert world.yt.kwargs("videos.insert")["body"]["status"]["publishAt"] == \
        "2026-11-19T20:00:00Z"


def test_upload_file_replace_held_episode(world: World) -> None:
    media = _external(world)
    assert world.run("upload-file", "ep020", "--media", str(media),
                     "--at", "2026-11-19T15:00:00-05:00") == 0, text(world.console)
    old = world.queue().items[0].video_id
    # --replace only applies to a held episode
    assert world.run("upload-file", "ep020", "--media", str(media), "--replace") == 1
    assert "önce hold" in text(world.console)
    assert world.run("hold", "ep020") == 0, text(world.console)
    assert world.run("upload-file", "ep020", "--media", str(media),
                     "--at", "2026-11-19T15:00:00-05:00", "--replace") == 0, text(world.console)
    (item,) = world.queue().items
    assert (item.status, item.publish_at) == ("scheduled", "2026-11-19T20:00:00Z")
    assert old and old in item.notes and "gizli kaldı" in item.notes



class Channel(FakeYouTube):
    """Channel with known videos: ``{id: status}``; ``videos.delete`` really removes one."""

    def __init__(self, there: dict[str, dict[str, Any]]) -> None:
        super().__init__()
        self.there = there

    def request(self, name: str, method: str, kwargs: dict[str, Any]) -> Any:
        if (name, method) == ("videos", "list"):
            self.calls.append(("videos.list", kwargs))
            found = [{"id": i, "status": s} for i, s in self.there.items() if i == kwargs["id"]]
            return FakeRequest({"items": found}, [])
        if (name, method) == ("videos", "delete"):
            self.calls.append(("videos.delete", kwargs))
            del self.there[kwargs["id"]]
            return FakeRequest(None, [])
        return super().request(name, method, kwargs)


OLD, NEW = "OLDvideo-_1", "NEWvideo-_2"
PRIVATE = {"privacyStatus": "private"}
PLANNED = {"privacyStatus": "private", "publishAt": "2026-11-19T20:00:00Z"}


def _replaced(tmp_path: Path, there: dict[str, dict[str, Any]], *extra: Item) -> World:
    w = World(tmp_path, yt=Channel(there))
    note = f"düzeltilmiş sürümle değiştirildi; eski video {OLD} gizli kaldı, Studio'dan sil"
    schedule.save_queue(w.ctx.queue_path, Queue([Item(
        "omnifacts", "ep020", "scheduled", publish_at="2026-11-19T20:00:00Z", video_id=NEW,
        notes=note), *extra]))
    return w


def test_delete_old_removes_only_the_replaced_cut(tmp_path: Path) -> None:
    w = _replaced(tmp_path, {OLD: PRIVATE, NEW: PLANNED, "OTHERvideo1": PRIVATE})
    assert w.run("delete-old", "ep020") == 0, text(w.console)
    assert set(w.yt.there) == {NEW, "OTHERvideo1"}
    (item,) = w.queue().items
    assert (item.video_id, item.status) == (NEW, "scheduled")
    assert f"eski video {OLD} silindi" in item.notes and not schedule.old_versions(item)
    assert w.run("delete-old", "ep020") == 1  # nothing left to delete


def test_delete_old_already_gone(tmp_path: Path) -> None:
    w = _replaced(tmp_path, {NEW: PLANNED})
    assert w.run("delete-old", "ep020") == 0, text(w.console)
    assert "zaten silinmiş" in w.queue().items[0].notes
    assert "videos.delete" not in w.yt.names()


@pytest.mark.parametrize(("there", "extra", "why"), [
    ({OLD: PRIVATE}, [], "yeni sürüm"),                                    # new cut is missing
    ({OLD: {"privacyStatus": "public"}, NEW: PLANNED}, [], "yayında"),
    ({OLD: PLANNED, NEW: PLANNED}, [], "planlı"),
    ({OLD: PRIVATE, NEW: PLANNED},
     [Item("omnifacts", "ep021", "published", video_id=OLD)], "kullanılıyor"),
])
def test_delete_old_refusals(tmp_path: Path, there: dict[str, dict[str, Any]], extra: list[Item],
                             why: str) -> None:
    w = _replaced(tmp_path, dict(there), *extra)
    assert w.run("delete-old", "ep020") == 1
    assert why in text(w.console) and "videos.delete" not in w.yt.names()
    assert set(w.yt.there) == set(there)


def test_upload_file_media_metadata_overrides(world: World) -> None:
    media = _external(world)
    (media / "metadata_en.txt").write_text(
        "=== TITLE ===\nOwn title\n\n=== DESCRIPTION ===\nImage credits: X / CC BY 4.0\n\n"
        "=== TAGS ===\nfacts\n", encoding="utf-8")
    assert world.run("upload-file", "ep020", "--media", str(media)) == 0, text(world.console)
    snippet = world.yt.kwargs("videos.insert")["body"]["snippet"]
    assert (snippet["title"], snippet["description"]) == ("Own title",
                                                          "Image credits: X / CC BY 4.0")


@pytest.mark.parametrize("args", [
    ["../ep020"],                                   # bad name
    ["ep020", "--at", "2026-11-18T13:05:00Z"],      # less than 15 min ahead
    ["ep404"],                                      # no episode.json
])
def test_upload_file_refusals(world: World, args: list[str]) -> None:
    media = _external(world)
    assert world.run("upload-file", *args[:1], "--media", str(media), *args[1:]) == 1
    assert world.yt.calls == [] and not world.queue().items


def test_upload_file_needs_video(world: World) -> None:
    media = _external(world)
    (media / "video.mp4").unlink()
    assert world.run("upload-file", "ep020", "--media", str(media)) == 1
    assert "video.mp4 bulunamadı" in text(world.console)


def _step(workflow: str, name: str) -> str:
    yaml = pytest.importorskip("yaml")
    doc = yaml.safe_load((ROOT / ".github" / "workflows" / workflow).read_text())
    for job in doc["jobs"].values():
        for step in job["steps"]:
            if step.get("name") == name:
                return str(step["run"])
    raise AssertionError(f"{workflow}: no {name!r} step")


def test_cloud_build_skips_external_episodes(tmp_path: Path) -> None:
    import shutil
    import subprocess
    if shutil.which("jq") is None or shutil.which("bash") is None:
        pytest.skip("jq/bash missing")
    for ep, extra in (("ep020", {"build": "external"}), ("ep021", {})):
        (tmp_path / "episodes" / ep).mkdir(parents=True)
        (tmp_path / "episodes" / ep / "episode.json").write_text(json.dumps({"id": ep, **extra}))
    out = tmp_path / "gh_output"
    proc = subprocess.run(["bash", "-e", "-c", _step("cloud-build.yml", "Which episodes")],
                          cwd=tmp_path, capture_output=True, text=True,
                          env={"PATH": os.environ["PATH"], "INPUT_EPISODES": "ep020 ep021",
                               "GITHUB_OUTPUT": str(out)})
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert out.read_text() == "list=ep021\n"
    assert "ep020 harici build" in proc.stdout


@pytest.mark.parametrize(("episode", "ok"), [("ep020", True), ("../x", False), ("", False)])
def test_daily_publish_input_check_covers_upload_file(episode: str, ok: bool) -> None:
    import subprocess
    yaml = pytest.importorskip("yaml")
    doc = yaml.safe_load((ROOT / ".github" / "workflows" / "daily-publish.yml").read_text())
    step = next(s for s in doc["jobs"]["publish"]["steps"] if s.get("name") == "Check input")
    assert "upload-file" in step["if"]
    proc = subprocess.run(["bash", "-e", "-c", step["run"]], capture_output=True, text=True,
                          env={"PATH": os.environ["PATH"], "EPISODE": episode})
    assert (proc.returncode == 0) is ok


def test_shorts_do_not_take_long_form_day_or_upload_count() -> None:
    short = Item("omnifacts", "ep021", status="scheduled", publish_at="2026-11-19T17:00:00Z",
                 video_id="v1", title="Why Do We Say 'X'? #Shorts",
                 uploaded_at="2026-11-18T12:00:00Z")
    q = Queue([short])
    assert next_slot(q, "omnifacts", NOW).isoformat() == "2026-11-19T20:00:00+00:00"
    assert schedule.uploads_today(q, "omnifacts", NOW) == 0
    short.title = "A long-form title"
    assert next_slot(q, "omnifacts", NOW).isoformat() == "2026-11-20T20:00:00+00:00"
    assert schedule.uploads_today(q, "omnifacts", NOW) == 1
