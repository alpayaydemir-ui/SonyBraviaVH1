"""Daily publishing queue: ``python -m omnifacts schedule …``.

The queue lives in the repository (``publish/queue.json``) and is committed by
GitHub Actions after every change, so it must never hold secrets or personal
data — only episode ids, statuses, times, video ids and short notes.

One video per channel per day, scheduled (``publishAt``) at 15:00
America/New_York, at least one day ahead (the review window: the weekly
``preview`` lists what is coming, ``hold`` stops a video before it goes live).

Subcommands::

    add EP [--channel C]      put a built episode at the end of the queue
    list                      the whole queue
    next-slot [--channel C]   next free day, 15:00 New York (DST-aware)
    run [--channel C]         fetch the next queued build (omnifacts.cloud),
                              upload it private with publishAt → scheduled
    hold EP                   keep it private, remove publishAt → held
    delete-old EP             delete the replaced, still private cut of a corrected episode
    release EP                schedule a held video again (failed → queued)
    preview [--days 7]        Turkish overview of the coming days
    upload-file EP --media DIR [--at ISO]
                              upload a video rendered outside the pipeline
                              (DIR/video.mp4 + thumbnail.jpg) with the metadata
                              of episodes/EP: public now, or private + publishAt

Quota errors leave the item ``queued`` (retried the next day); other upload
errors mark it ``failed`` (``release`` puts it back in the queue).
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass, field, fields
from datetime import UTC, date, datetime, timedelta
from datetime import time as dtime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from omnifacts import upload
from omnifacts.upload import Console, QuotaError, UploadError

QUEUE_PATH = Path("publish/queue.json")
QUEUE_VERSION = 1
DEFAULT_CHANNEL = upload.DEFAULT_PROFILE
STATUSES: tuple[str, ...] = ("queued", "scheduled", "held", "published", "failed")

PUBLISH_TZ = ZoneInfo("America/New_York")
PUBLISH_TIME = dtime(15, 0)
TR_TZ = ZoneInfo("Europe/Istanbul")
QUOTA_TZ = ZoneInfo("America/Los_Angeles")  # YouTube quota resets at Pacific midnight
MIN_LEAD_DAYS = 1  # never schedule for today: at least one day to review
MAX_LEAD_DAYS = 2  # upload only when the slot is at most this many days ahead
MAX_DAILY_UPLOADS = 1  # per channel
LONG_WEEKDAYS: tuple[int, ...] = (2, 6)  # long-form days: Wednesday, Sunday (NY); Sun = 3D slot
EPISODES_DIR = Path("episodes")

_EP_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")


class ScheduleError(RuntimeError):
    """A problem the user can act on; shown as is."""


# --- queue file -------------------------------------------------------------------------------


@dataclass
class Item:
    channel: str
    episode: str
    status: str = "queued"
    # UTC, "2026-11-20T20:00:00Z". On a ``queued`` item it is a fixed slot set by hand (any
    # weekday): the daily run uploads it when it is ≤ MAX_LEAD_DAYS away, ahead of the queue.
    publish_at: str | None = None
    video_id: str | None = None
    notes: str = ""
    title: str | None = None
    added_at: str | None = None
    uploaded_at: str | None = None
    attempts: int = 0

    @property
    def studio_url(self) -> str | None:
        return f"https://studio.youtube.com/video/{self.video_id}/edit" if self.video_id else None

    @property
    def is_short(self) -> bool:
        """A YouTube Short (``"format": "short"``, title ends with #Shorts): it has its own
        daily slot, so it neither takes the long-form day nor the daily upload count."""
        return (self.title or "").rstrip().endswith("#Shorts")

    def when(self) -> datetime | None:
        return _parse_utc(self.publish_at) if self.publish_at else None

    def note(self, text: str, now: datetime) -> None:
        """Latest note first, one line, kept short (the file is committed)."""
        line = f"{_iso(now)[:10]} {text}".replace("\n", " ")
        self.notes = (line + (" | " + self.notes if self.notes else ""))[:500]


@dataclass
class Queue:
    items: list[Item] = field(default_factory=list)

    def find(self, episode: str, channel: str | None = None) -> Item:
        hits = [i for i in self.items
                if i.episode == episode and (channel is None or i.channel == channel)]
        if not hits:
            raise ScheduleError(f"{episode} kuyrukta yok (`schedule list`)")
        if len(hits) > 1:
            raise ScheduleError(f"{episode} birden fazla kanalda var; --channel ver")
        return hits[0]

    def for_channel(self, channel: str) -> list[Item]:
        return [i for i in self.items if i.channel == channel]


_ITEM_FIELDS = {f.name for f in fields(Item)}


def load_queue(path: Path) -> Queue:
    if not path.is_file():
        return Queue()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        raise ScheduleError(f"{path}: geçerli JSON değil") from None
    raw = data.get("items", []) if isinstance(data, dict) else data
    items: list[Item] = []
    for entry in raw or []:
        if not isinstance(entry, dict) or not entry.get("episode"):
            raise ScheduleError(f"{path}: bozuk öğe: {entry!r}")
        item = Item(**{k: v for k, v in entry.items() if k in _ITEM_FIELDS})
        if item.status not in STATUSES:
            raise ScheduleError(f"{path}: {item.episode}: bilinmeyen durum {item.status!r}")
        items.append(item)
    return Queue(items)


def save_queue(path: Path, queue: Queue) -> None:
    """Atomic write, stable formatting (small, readable git diffs)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"version": QUEUE_VERSION, "items": [asdict(i) for i in queue.items]}
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


# --- time helpers -------------------------------------------------------------------------------


def _iso(when: datetime) -> str:
    return upload.format_publish_at(when)


def _parse_utc(value: str) -> datetime:
    when = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return when if when.tzinfo else when.replace(tzinfo=UTC)


def slot_on(day: date) -> datetime:
    """15:00 New York on ``day`` as an aware UTC datetime (EST −5 / EDT −4)."""
    return datetime.combine(day, PUBLISH_TIME, tzinfo=PUBLISH_TZ).astimezone(UTC)


def taken_days(queue: Queue, channel: str) -> set[date]:
    """New York days that already have a long video of this channel scheduled/published
    (or a queued one with a fixed ``publish_at``)."""
    days: set[date] = set()
    for item in queue.for_channel(channel):
        when = item.when()
        if when is not None and item.status in ("scheduled", "published", "queued") \
                and not item.is_short:
            days.add(when.astimezone(PUBLISH_TZ).date())
    return days


def next_slot(queue: Queue, channel: str, now: datetime,
              *, lead_days: int = MIN_LEAD_DAYS, skip: Iterable[date] = ()) -> datetime:
    """First free long-form day (Wed/Sun, New York) ≥ today + ``lead_days``, 15:00."""
    taken = taken_days(queue, channel) | set(skip)
    day = now.astimezone(PUBLISH_TZ).date() + timedelta(days=lead_days)
    while day in taken or day.weekday() not in LONG_WEEKDAYS:  # module global: tests patch it
        day += timedelta(days=1)
    return slot_on(day)


def too_early(slot: datetime, now: datetime) -> bool:
    """The daily run waits until the slot is at most ``MAX_LEAD_DAYS`` New York days away
    (Mon → Wed, Fri → Sun; the next day is the retry)."""
    days = (slot.astimezone(PUBLISH_TZ).date() - now.astimezone(PUBLISH_TZ).date()).days
    return days > MAX_LEAD_DAYS


def quota_day(when: datetime) -> date:
    return when.astimezone(QUOTA_TZ).date()


def uploads_today(queue: Queue, channel: str, now: datetime) -> int:
    """Long videos uploaded today (``#Shorts`` items do not count)."""
    today = quota_day(now)
    return sum(1 for i in queue.for_channel(channel)
               if i.uploaded_at and not i.is_short
               and quota_day(_parse_utc(i.uploaded_at)) == today)


def mark_published(queue: Queue, now: datetime) -> list[Item]:
    """Scheduled items whose time has passed → ``published`` (bookkeeping, no API)."""
    done = []
    for item in queue.items:
        when = item.when()
        if item.status == "scheduled" and when is not None and when <= now:
            item.status = "published"
            done.append(item)
    return done


# --- builds (omnifacts.cloud, package P18) ---------------------------------------------------------

FetchBuild = Callable[[str, str, Path], Path]
ReadBuildInfo = Callable[[str, str], "dict[str, Any] | None"]  # (channel, ep) -> build_info.json
MIN_BUILD_SCHEMA = 2  # older builds (before needs_review / image gate) are never queued
ADD_SKIPPED = 3  # exit code of ``add`` when the build is not ready (nothing queued)
Connect = Callable[[str, Console], Any]  # (channel/profile, console) -> youtube service


def cloud_fetch(channel: str, episode: str, dest: Path) -> Path:
    """Download ``/builds/<channel>/<episode>/`` from the Modal volume into ``dest``
    with ``python -m omnifacts.cloud fetch EP --out DIR --channel C`` (P18); returns the folder
    holding ``omnifacts_*_main.mp4``."""
    try:
        # via sys.modules (not ``from omnifacts import cloud``): tests swap the module
        cloud: Any = importlib.import_module("omnifacts.cloud")
    except ImportError as exc:
        raise ScheduleError(f"omnifacts.cloud yüklenemedi ({exc}); build indirilemiyor. "
                            "pip install '.[cloud]'") from None
    argv = ["fetch", episode, "--out", str(dest), "--channel", channel]
    try:
        code = cloud.main(argv)
    except SystemExit as exc:  # argparse inside cloud.main
        code = exc.code if isinstance(exc.code, int) else 1
    if code:
        raise ScheduleError(f"omnifacts.cloud fetch {episode} başarısız (çıkış kodu {code}); "
                            "build henüz hazır olmayabilir")
    return find_build_dir(dest)


def cloud_build_info(channel: str, episode: str) -> dict[str, Any] | None:
    """``/builds/<channel>/<episode>/build_info.json`` (or ``build_failed.json``) from the
    Modal volume, ``None`` if there is no finished build."""
    try:
        cloud: Any = importlib.import_module("omnifacts.cloud")
    except ImportError as exc:
        raise ScheduleError(f"omnifacts.cloud yüklenemedi ({exc}); build durumu okunamıyor. "
                            "pip install '.[cloud]'") from None
    try:
        backend = cloud.ModalBackend()
    except SystemExit as exc:  # modal not installed
        raise ScheduleError(f"Modal kullanılamıyor: {exc}") from None
    base = f"{cloud.VOLUME_BUILDS}/{channel}/{episode}"
    for name in (cloud.BUILD_INFO, cloud.BUILD_FAILED):
        raw = backend.read_bytes(f"{base}/{name}")
        if raw is not None:
            info = json.loads(raw)
            if not isinstance(info, dict):
                raise ScheduleError(f"{base}/{name}: beklenmeyen içerik")
            return info
    return None


def _missing_segments(missing: Any) -> str:
    parts = []
    for m in missing if isinstance(missing, list) else []:
        if isinstance(m, dict):
            parts.append(f"{m.get('segment', '?')} {m.get('have', '?')}/{m.get('need', '?')}")
    return ", ".join(parts) or "bilinmiyor"


def build_problem(episode: str, info: dict[str, Any] | None) -> str | None:
    """Why this build must not be queued (Turkish), ``None`` when it is ready (``ok``)."""
    if info is None:
        return f"build bulunamadı: {episode} (Modal'da henüz üretilmemiş)"
    schema = info.get("schema")
    if not isinstance(schema, int) or schema < MIN_BUILD_SCHEMA:
        return f"eski build: {episode} (schema {schema}); yeniden build edilmeli"
    status = info.get("status")
    if status == "needs_review":
        return (f"inceleme gerekiyor: {episode} "
                f"(eksik segmentler: {_missing_segments(info.get('missing_images'))})")
    if status != "ok":
        return f"build başarısız: {episode} (durum {status}: {info.get('error') or '-'})"
    return None


def find_build_dir(root: Path) -> Path:
    videos = sorted(root.rglob("omnifacts_*_main.mp4"))
    if not videos:
        raise ScheduleError(f"{root}: indirilen build içinde omnifacts_*_main.mp4 yok")
    return videos[0].parent


def default_connect(channel: str, console: Console) -> Any:
    auth = upload.resolve_auth(upload.get_profile(channel))
    for value in (auth.token_json, auth.client_secret_json):
        if value:
            console.redact.add(value)
    console.info(f"Kimlik: {auth.source}")
    return upload.connect_auth(auth, console)


def episode_title(episode: str, root: Path = EPISODES_DIR) -> str | None:
    """English title from ``episodes/<ep>/episode.json`` (best effort, for preview)."""
    try:
        data = json.loads((root / episode / "episode.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    title = data.get("title") if isinstance(data, dict) else None
    if isinstance(title, dict):
        title = title.get("en")
    return str(title) if title else None


# --- commands -----------------------------------------------------------------------------------


@dataclass
class Context:
    queue_path: Path
    console: Console
    now: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))
    fetch: FetchBuild = cloud_fetch
    connect: Connect = default_connect
    sleep: Callable[[float], None] = time.sleep
    media_factory: upload.MediaFactory = upload.default_media
    episodes_dir: Path = EPISODES_DIR
    build_info: ReadBuildInfo = cloud_build_info


def cmd_add(ctx: Context, episode: str, channel: str, *, check_build: bool = True) -> int:
    """Queue ``episode``; with ``check_build`` only when its Modal build is ``ok`` (schema
    ≥ 2). A ``needs_review`` / missing / failed / old build is skipped: exit ``ADD_SKIPPED``."""
    upload.get_profile(channel)
    if not _EP_RE.match(episode):
        raise ScheduleError(f"geçersiz bölüm adı: {episode!r}")
    queue = load_queue(ctx.queue_path)
    if any(i.episode == episode and i.channel == channel for i in queue.items):
        ctx.console.info(f"{episode} ({channel}) zaten kuyrukta; değişiklik yok.")
        return 0
    if check_build:
        problem = build_problem(episode, ctx.build_info(channel, episode))
        if problem is not None:
            ctx.console.info(f"Atlandı — {problem}")
            return ADD_SKIPPED
    now = ctx.now()
    item = Item(channel, episode, added_at=_iso(now),
                title=episode_title(episode, ctx.episodes_dir))
    queue.items.append(item)
    save_queue(ctx.queue_path, queue)
    position = sum(1 for i in queue.for_channel(channel) if i.status == "queued")
    ctx.console.info(f"Kuyruğa eklendi: {episode} ({channel}), sırada {position}. "
                     f"Tahmini yayın: {_tr_line(_projected(queue, channel, now).get(item.episode))}")
    return 0


def cmd_list(ctx: Context) -> int:
    queue = load_queue(ctx.queue_path)
    if not queue.items:
        ctx.console.info("Kuyruk boş.")
        return 0
    for item in queue.items:
        when = item.when()
        ctx.console.info(
            f"{item.channel:10} {item.episode:10} {item.status:9} "
            f"{_tr_line(when) if when else '-':42} {item.video_id or '-':12} "
            f"{item.title or ''}")
        if item.notes:
            ctx.console.info(f"{'':21}not: {item.notes}")
    return 0


def cmd_next_slot(ctx: Context, channel: str) -> int:
    slot = next_slot(load_queue(ctx.queue_path), channel, ctx.now())
    ctx.console.info(f"{_iso(slot)}  ({_tr_line(slot)})")
    return 0


def cmd_run(ctx: Context, channels: Sequence[str]) -> int:
    """Upload at most one queued episode per channel; returns 1 on a hard failure."""
    queue = load_queue(ctx.queue_path)
    now = ctx.now()
    changed = bool(mark_published(queue, now))
    worst = 0
    for channel in channels:
        code, did = _run_channel(ctx, queue, channel, now)
        changed = changed or did
        worst = max(worst, code)
        if did:
            save_queue(ctx.queue_path, queue)  # right after each upload
    if changed:
        save_queue(ctx.queue_path, queue)
    return worst


def _run_channel(ctx: Context, queue: Queue, channel: str, now: datetime) -> tuple[int, bool]:
    c = ctx.console
    if uploads_today(queue, channel, now) >= MAX_DAILY_UPLOADS:
        c.info(f"[{channel}] bugün zaten {MAX_DAILY_UPLOADS} video yüklendi; yarın devam.")
        return 0, False
    queued = [i for i in queue.for_channel(channel) if i.status == "queued"]
    changed = False
    for fixed in (i for i in queued if i.publish_at):
        when = fixed.when()
        if when is not None and when <= now + timedelta(minutes=15):  # missed: normal order
            fixed.publish_at = None
            fixed.note("sabit tarih kaçtı; sıradaki boş uzun video gününe", now)
            changed = True
    due = sorted((i for i in queued if i.publish_at and not too_early(i.when(), now)),
                 key=lambda i: i.publish_at or "")
    if due:
        item, slot = due[0], due[0].when()
        assert slot is not None
    else:
        item = next((i for i in queued if not i.publish_at), None)
        if item is None:
            c.info(f"[{channel}] kuyrukta bekleyen bölüm yok"
                   + (" (sabit tarihliler zamanı gelince yüklenir)." if queued else "."))
            return 0, changed
        slot = next_slot(queue, channel, now)
        if too_early(slot, now):
            c.info(f"[{channel}] sıradaki uzun video günü {_tr_line(slot)}; "
                   f"en fazla {MAX_LEAD_DAYS} gün önce yüklenir, bugün yükleme yok.")
            return 0, changed
    c.info(f"[{channel}] {item.episode}: yayın zamanı {_tr_line(slot)}")
    item.attempts += 1
    with tempfile.TemporaryDirectory(prefix=f"omnifacts-{item.episode}-") as tmp:
        try:
            out_dir = ctx.fetch(channel, item.episode, Path(tmp))
        except Exception as exc:  # noqa: BLE001 - build missing / Modal down: retry tomorrow
            item.note(f"build indirilemedi: {_short(exc, c)}", now)
            c.error(f"[{channel}] {item.episode}: build indirilemedi: {_short(exc, c)}")
            return 1, True
        try:
            plan = upload.build_plan(out_dir, publish_at=slot, now=now)
            plan.raise_problems()
            youtube = ctx.connect(channel, c)
            profile = upload.get_profile(channel)
            result = upload.run_upload(plan, youtube, c, expect_channel=profile.expect_channel,
                                       force=False, media_factory=ctx.media_factory,
                                       sleep=ctx.sleep)
        except QuotaError as exc:
            item.note("kota doldu; yarın tekrar denenecek", now)
            c.warn(f"[{channel}] {item.episode}: {exc}")
            c.info(f"[{channel}] {item.episode} kuyrukta kaldı (queued); yarın tekrar.")
            return 0, True
        except (UploadError, ScheduleError) as exc:
            item.status = "failed"
            item.note(_short(exc, c), now)
            c.error(f"[{channel}] {item.episode}: {exc}")
            return 1, True
        except Exception as exc:  # noqa: BLE001 - never a traceback (could hold secrets)
            item.status = "failed"
            item.note(f"beklenmeyen hata: {type(exc).__name__}", now)
            c.error(f"[{channel}] {item.episode}: beklenmeyen hata: {_short(exc, c)}")
            return 1, True
    item.status = "scheduled"
    item.video_id = str(result["video_id"])
    item.publish_at = _iso(slot)
    item.title = str(result.get("title") or item.title or "") or None
    item.uploaded_at = _iso(now)
    extras = [f"{k}: {result.get(k)}" for k in upload.EXTRA_STEPS
              if not str(result.get(k, "")).startswith("ok")]
    item.note("zamanlandı" + (f" ({'; '.join(extras)})" if extras else ""), now)
    c.info(f"[{channel}] {item.episode} yüklendi → {item.studio_url} ; yayın {_tr_line(slot)}")
    add_to_playlist(ctx, youtube, queue, item)
    return 0, True


def cmd_hold(ctx: Context, episode: str, channel: str | None) -> int:
    queue = load_queue(ctx.queue_path)
    item = queue.find(episode, channel)
    now = ctx.now()
    if item.status == "held":
        ctx.console.info(f"{episode} zaten beklemede (held).")
        return 0
    if item.status == "published":
        raise ScheduleError(f"{episode} zaten yayınlandı; Studio'dan elle gizle: "
                            f"{item.studio_url}")
    if item.video_id and item.status == "scheduled":
        when = item.when()
        if when is not None and when <= now:
            raise ScheduleError(f"{episode} yayın saati geçti ({_tr_line(when)}); "
                                f"Studio'dan kontrol et: {item.studio_url}")
        youtube = ctx.connect(item.channel, ctx.console)
        upload.set_publish_at(youtube, item.video_id, None, ctx.console, sleep=ctx.sleep)
    previous = item.status
    item.status = "held"
    item.publish_at = None
    item.note(f"durduruldu ({previous} → held)", now)
    save_queue(ctx.queue_path, queue)
    ctx.console.info(f"{episode} durduruldu: gizli (private) kalacak, yayın zamanı kaldırıldı."
                     + (f" Studio: {item.studio_url}" if item.studio_url else ""))
    return 0


def cmd_release(ctx: Context, episode: str, channel: str | None, at: datetime | None) -> int:
    queue = load_queue(ctx.queue_path)
    item = queue.find(episode, channel)
    now = ctx.now()
    if item.status == "failed" or (item.status == "held" and not item.video_id):
        previous = item.status
        item.status = "queued"
        item.note(f"tekrar kuyrukta ({previous} → queued)", now)
        save_queue(ctx.queue_path, queue)
        ctx.console.info(f"{episode} tekrar kuyruğa alındı; sıradaki günlük çalışmada yüklenir.")
        return 0
    if item.status != "held":
        raise ScheduleError(f"{episode} durumu {item.status}; yalnızca held/failed serbest "
                            "bırakılabilir")
    assert item.video_id is not None
    slot = at.astimezone(UTC) if at is not None else next_slot(queue, item.channel, now)
    if slot <= now + timedelta(minutes=15):
        raise ScheduleError(f"yayın zamanı en az 15 dk sonrası olmalı: {_iso(slot)}")
    youtube = ctx.connect(item.channel, ctx.console)
    upload.set_publish_at(youtube, item.video_id, slot, ctx.console, sleep=ctx.sleep)
    item.status = "scheduled"
    item.publish_at = _iso(slot)
    item.note("tekrar zamanlandı", now)
    save_queue(ctx.queue_path, queue)
    ctx.console.info(f"{episode} tekrar zamanlandı: {_tr_line(slot)} — {item.studio_url}")
    return 0


MEDIA_VIDEO = "video.mp4"
MEDIA_THUMBNAILS: tuple[str, ...] = ("thumbnail.jpg", "thumbnail.png")
# Optional, used as is instead of what is generated from episode.json (e.g. image credits).
MEDIA_OVERRIDES: tuple[str, ...] = (
    upload.METADATA_FILE, upload.CAPTIONS_FILE,
    *(f"translations_{lang}.txt" for lang in upload.LOCALIZATION_LANGS))


def cmd_upload_file(ctx: Context, episode: str, media: Path, channel: str,
                    at: datetime | None, replace: bool = False) -> int:
    """Upload ``media/video.mp4`` (rendered outside the pipeline, ``"build": "external"``)
    with the title/description/tags/translations of ``episodes/<ep>/episode.json`` and record
    it in the queue (``published`` / ``scheduled``), so ``run`` never uploads it again.
    Without ``at``: public now; with ``at``: private + publishAt. ``replace`` re-uploads a
    ``held`` episode (a corrected cut): the old video stays private and its id is noted."""
    from omnifacts.episode import EpisodeError, load_episode
    from omnifacts.metadata import MetadataError, write_metadata, write_translations

    c = ctx.console
    profile = upload.get_profile(channel)
    if not _EP_RE.match(episode):
        raise ScheduleError(f"geçersiz bölüm adı: {episode!r}")
    queue = load_queue(ctx.queue_path)
    item = next((i for i in queue.items if i.episode == episode and i.channel == channel), None)
    old_id = None
    if item is not None and (item.video_id or item.status not in ("queued", "failed")):
        if replace and item.status == "held":
            old_id = item.video_id
        else:
            hint = "; önce hold, sonra --replace" if replace else ""
            raise ScheduleError(f"{episode} ({channel}) zaten kuyrukta: durum {item.status}, video "
                                f"{item.video_id or '-'}; tekrar yüklenmedi{hint}")
    video = media / MEDIA_VIDEO
    if not video.is_file():
        raise ScheduleError(f"{video} bulunamadı")
    now = ctx.now()
    if at is not None and at.astimezone(UTC) <= now + timedelta(minutes=15):
        raise ScheduleError(f"yayın zamanı en az 15 dk sonrası olmalı: {_iso(at)}")
    try:
        ep = load_episode(ctx.episodes_dir / episode)
    except EpisodeError as exc:
        raise ScheduleError(str(exc)) from None
    if uploads_today(queue, channel, now) >= MAX_DAILY_UPLOADS:
        c.warn(f"[{channel}] bugün zaten bir video yüklendi; yine de yükleniyor.")
    with tempfile.TemporaryDirectory(prefix=f"omnifacts-{episode}-file-") as tmp:
        work = Path(tmp)
        (work / f"omnifacts_{episode}_main.mp4").symlink_to(video.resolve())
        try:
            write_metadata(ep, work)  # no chapters / image credits: not our render
            write_translations(ep, work)
        except MetadataError as exc:
            raise ScheduleError(str(exc)) from None
        for name in MEDIA_OVERRIDES:
            if (media / name).is_file():
                shutil.copyfile(media / name, work / name)
                c.info(f"{name}: {media} içindeki dosya kullanılıyor")
        plan = upload.build_plan(work, privacy=None if at else "public", publish_at=at, now=now)
        plan.thumbnail = next((media / n for n in MEDIA_THUMBNAILS if (media / n).is_file()),
                              None)
        if plan.thumbnail is None:
            c.warn(f"{media}: {' / '.join(MEDIA_THUMBNAILS)} yok; küçük resim atlanacak")
        plan.raise_problems()
        youtube = ctx.connect(channel, c)
        if item is None:
            item = Item(channel, episode, added_at=_iso(now))
            queue.items.append(item)
        try:
            result = upload.run_upload(plan, youtube, c, expect_channel=profile.expect_channel,
                                       force=False, media_factory=ctx.media_factory,
                                       sleep=ctx.sleep)
        except Exception:
            partial = work / upload.RESULT_FILE
            if partial.is_file():  # the video exists: record it so it is never uploaded twice
                item.video_id = str(json.loads(partial.read_text(encoding="utf-8"))["video_id"])
                item.status = "held"
                item.uploaded_at = _iso(now)
                item.note("upload-file yarıda kaldı; Studio'dan kontrol et", now)
                save_queue(ctx.queue_path, queue)
            raise
    when = at.astimezone(UTC) if at is not None else now
    item.status = "scheduled" if at is not None else "published"
    item.video_id = str(result["video_id"])
    item.publish_at = _iso(when)
    item.title = str(result.get("title") or "") or episode_title(episode, ctx.episodes_dir)
    item.uploaded_at = _iso(now)
    extras = [f"{k}: {result.get(k)}" for k in upload.EXTRA_STEPS
              if not str(result.get(k, "")).startswith("ok")]
    item.note("dosyadan yüklendi (upload-file)" + (f" ({'; '.join(extras)})" if extras else ""),
              now)
    if old_id:
        item.note(f"düzeltilmiş sürümle değiştirildi; eski video {old_id} gizli kaldı, Studio'dan sil",
                  now)
    add_to_playlist(ctx, youtube, queue, item)
    save_queue(ctx.queue_path, queue)
    c.info(f"[{channel}] {episode} yüklendi → {item.studio_url} ; "
           + (f"yayın {_tr_line(when)}" if at is not None else "herkese açık (public)"))
    return 0


def add_to_playlist(ctx: Context, youtube: Any, queue: Queue, item: Item,
                    cache: dict[str, str] | None = None) -> None:
    """After a successful upload: the episode's ``"playlist"`` (omnifacts.playlist).
    Never raises; a failure is only a warning and a queue note."""
    from omnifacts import playlist

    if not item.video_id:
        return
    try:
        order = {i.video_id: i.episode for i in _uploaded(ctx, item.channel, queue) if i.video_id}
        note = playlist.add_episode(youtube, item.episode, item.video_id,
                                    episodes_dir=ctx.episodes_dir, order=order,
                                    console=ctx.console, sleep=ctx.sleep, cache=cache,
                                    descriptions=ctx.queue_path.parent / "playlists.json")
    except Exception as exc:  # noqa: BLE001 - the upload already succeeded
        ctx.console.warn(f"{item.episode}: oynatma listesi atlandı ({_short(exc, ctx.console)})")
        return
    if note:
        item.note(note, ctx.now())


def _uploaded(ctx: Context, channel: str, *extra: Queue) -> list[Item]:
    """Every upload of ``channel``: long queue, auto shorts, map ``videos``."""
    from omnifacts import playlist

    folder = ctx.queue_path.parent
    manual = playlist.load_map(folder / playlist.MAP_NAME).get("videos", {})
    items = [Item(channel, ep, "published", video_id=vid) for ep, vid in manual.items()]
    for queue in (load_queue(folder / "shorts.json"), load_queue(ctx.queue_path), *extra):
        items += queue.for_channel(channel)
    return list({i.video_id: i for i in items if i.video_id}.values())


_OLD_RE = re.compile(r"eski video ([A-Za-z0-9_-]{11}) gizli kaldı, Studio'dan sil")


def old_versions(item: Item) -> list[str]:
    """Ids of the replaced cuts of ``item`` (``upload-file --replace``) not deleted yet."""
    return _OLD_RE.findall(item.notes or "")


def cmd_delete_old(ctx: Context, episode: str, channel: str | None) -> int:
    """Permanently delete the replaced cut(s) of an episode. Only ids that ``--replace``
    noted; never a recorded video, a public / scheduled one, or while the new cut is missing."""
    queue = load_queue(ctx.queue_path)
    item = queue.find(episode, channel)
    ids = old_versions(item)
    if not ids:
        raise ScheduleError(f"{episode}: silinecek eski sürüm kaydı yok")
    used = {i.video_id for i in _uploaded(ctx, item.channel)}
    youtube = ctx.connect(item.channel, ctx.console)

    def status(vid: str) -> dict[str, Any] | None:
        resp = upload.execute(youtube.videos().list(part="status", id=vid), "videos.list",
                              ctx.console, ctx.sleep)
        found = (resp or {}).get("items") or []
        return dict(found[0].get("status") or {}) if found else None

    if not item.video_id or status(item.video_id) is None:
        raise ScheduleError(f"{episode}: yeni sürüm ({item.video_id or '-'}) kanalda yok; "
                            "eskisi silinmedi")
    for vid in ids:
        if vid in used:
            raise ScheduleError(f"{vid} kuyrukta kullanılıyor; silinmedi")
        state = status(vid)
        if state is None:
            result = "zaten silinmiş"
        elif state.get("privacyStatus") != "private" or state.get("publishAt"):
            raise ScheduleError(f"{vid} yayında ya da yayına planlı; silinmedi")
        else:
            upload.execute(youtube.videos().delete(id=vid), "videos.delete", ctx.console, ctx.sleep)
            result = "silindi"
        item.notes = item.notes.replace(f"eski video {vid} gizli kaldı, Studio'dan sil",
                                        f"eski video {vid} {result}")
        save_queue(ctx.queue_path, queue)
        ctx.console.info(f"{episode}: eski sürüm {vid} {result}; yeni sürüm {item.video_id} yerinde")
    return 0


def cmd_playlist_sync(ctx: Context, episodes: Sequence[str], channel: str) -> int:
    """Add already uploaded videos (long + shorts) to their playlists, in episode order, and
    apply the map's explicit ``remove`` list. Present videos are skipped. Queues unchanged."""
    bad = [e for e in episodes if not _EP_RE.match(e)]
    if bad:
        raise ScheduleError(f"geçersiz bölüm adı: {', '.join(bad)}")
    from omnifacts import playlist

    map_path = ctx.queue_path.parent / playlist.MAP_NAME
    removals = playlist.load_map(map_path).get("remove", {})
    items = sorted((i for i in _uploaded(ctx, channel)
                    if i.status in ("scheduled", "published")
                    and (not episodes or i.episode in episodes)
                    and playlist.episode_playlist(ctx.episodes_dir, i.episode, map_path)),
                   key=lambda i: i.episode)
    if not items and not removals:
        ctx.console.info("oynatma listesine eklenecek yüklenmiş bölüm yok.")
        return 0
    youtube = ctx.connect(channel, ctx.console)
    failed: list[str] = []
    for title, ids in removals.items():
        try:
            playlist.remove_videos(youtube, title, ids, ctx.console, ctx.sleep)
        except Exception as exc:  # noqa: BLE001 - report, keep adding
            ctx.console.warn(f"listeden çıkarılamadı: {title} ({_short(exc, ctx.console)})")
            failed.append(f"çıkarma: {title}")
    cache: dict[str, str] = {}
    for n, item in enumerate(items):
        item.notes = ""
        add_to_playlist(ctx, youtube, Queue(items), item, cache)
        if "playlist: hata" in item.notes:
            failed.append(item.episode)
            if "QuotaError" in item.notes:  # every further call would fail too
                failed += [i.episode for i in items[n + 1:]]
                ctx.console.warn("kota doldu; durduruldu")
                break
    ctx.console.info(f"playlist-sync: {len(items)} video, başarısız/kalan {len(failed)}"
                     + (f": {' '.join(failed)}" if failed else ""))
    return 1 if failed else 0


def cmd_preview(ctx: Context, days: int, markdown: bool) -> int:
    ctx.console.info(render_preview(load_queue(ctx.queue_path), ctx.now(), days=days,
                                    markdown=markdown))
    return 0


# --- preview (Turkish) ----------------------------------------------------------------------------

_TR_DAYS = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")
_TR_MONTHS = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos",
              "Eylül", "Ekim", "Kasım", "Aralık")


def _tr_date(day: date) -> str:
    return f"{day.day} {_TR_MONTHS[day.month - 1]} {_TR_DAYS[day.weekday()]}"


def _tr_line(when: datetime | None) -> str:
    """'20 Kasım Cuma 15:00 New York (23:00 TR)'."""
    if when is None:
        return "-"
    ny = when.astimezone(PUBLISH_TZ)
    tr = when.astimezone(TR_TZ)
    tr_text = tr.strftime("%H:%M") + ("" if tr.date() == ny.date() else f" {_tr_date(tr.date())}")
    return f"{_tr_date(ny.date())} {ny:%H:%M} New York ({tr_text} TR)"


def _projected(queue: Queue, channel: str, now: datetime) -> dict[str, datetime]:
    """Estimated slots of the queued items: a fixed ``publish_at`` as is, the others each to
    the next free long-form day (Wed/Sun)."""
    taken: set[date] = set()
    out: dict[str, datetime] = {}
    run_day = now
    if uploads_today(queue, channel, now) >= MAX_DAILY_UPLOADS:
        run_day = now + timedelta(days=1)
    for item in queue.for_channel(channel):
        if item.status != "queued":
            continue
        if item.publish_at:  # fixed slot (set by hand)
            out[item.episode] = _parse_utc(item.publish_at)
            continue
        slot = next_slot(queue, channel, run_day, skip=taken)
        out[item.episode] = slot
        taken.add(slot.astimezone(PUBLISH_TZ).date())
        run_day += timedelta(days=1)
    return out


_STATUS_TR = {"scheduled": "zamanlandı", "queued": "kuyrukta (henüz yüklenmedi, tahmini)",
              "held": "durduruldu", "published": "yayınlandı", "failed": "HATA"}


def render_preview(queue: Queue, now: datetime, *, days: int = 7, markdown: bool = False) -> str:
    start = now.astimezone(PUBLISH_TZ).date()
    end = start + timedelta(days=days)
    rows: list[tuple[datetime, Item, bool]] = []
    for channel in sorted({i.channel for i in queue.items}):
        projected = _projected(queue, channel, now)
        for item in queue.for_channel(channel):
            when = item.when() if item.status in ("scheduled", "published") \
                else projected.get(item.episode)
            if when is not None and start <= when.astimezone(PUBLISH_TZ).date() < end:
                rows.append((when, item, item.status == "queued"))
    rows.sort(key=lambda r: r[0])
    attention = [i for i in queue.items if i.status in ("held", "failed")]

    b = "**" if markdown else ""
    lines = [f"{'## ' if markdown else ''}OmniFacts yayın takvimi — {_tr_date(start)} → "
             f"{_tr_date(end - timedelta(days=1))}", ""]
    if not rows:
        lines.append("Önümüzdeki günlerde zamanlanmış video yok.")
    for when, item, estimated in rows:
        title = item.title or "(başlık henüz yok)"
        lines.append(f"{'- ' if markdown else '• '}{b}{_tr_line(when)}{b} — {item.episode} "
                     f"[{item.channel}] — {title} — {_STATUS_TR[item.status]}")
        if item.studio_url:
            lines.append(f"    Studio: {item.studio_url}")
    if attention:
        lines += ["", f"{b}Dikkat isteyenler:{b}"]
        for item in attention:
            lines.append(f"{'- ' if markdown else '• '}{item.episode} [{item.channel}] — "
                         f"{_STATUS_TR[item.status]}" + (f" — {item.notes}" if item.notes else ""))
    queued = sum(1 for i in queue.items if i.status == "queued")
    lines += [
        "",
        f"Kuyrukta bekleyen: {queued} bölüm. Uzun videolar haftada 2 gün (Çarşamba, "
        "Pazar) 15:00 New York saatinde (TR 22:00/23:00) kendiliğinden yayınlanır; "
        "her biri yayından 1–2 gün önce yüklenir.",
        "Durdurmak için: GitHub → Actions → Daily publish → Run workflow → mode: hold, "
        "episode: epNNN (ya da: gh workflow run daily-publish.yml -f mode=hold -f episode=epNNN). "
        "Geri almak için mode: release.",
    ]
    return "\n".join(lines)


def _short(exc: BaseException, console: Console) -> str:
    text = console.redact(str(exc)).strip().splitlines()
    return (text[0] if text else type(exc).__name__)[:200]


# --- command line ---------------------------------------------------------------------------------


def make_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="omnifacts schedule",
                                description="Günlük zamanlanmış yayın kuyruğu (publish/queue.json)")
    p.add_argument("--queue", type=Path, default=QUEUE_PATH, metavar="YOL",
                   help=f"kuyruk dosyası (varsayılan: {QUEUE_PATH})")
    sub = p.add_subparsers(dest="cmd", required=True)
    channels = sorted(upload.PROFILES)
    a = sub.add_parser("add", help="bölümü kuyruğun sonuna ekle")
    a.add_argument("episode", metavar="EP")
    a.add_argument("--channel", choices=channels, default=DEFAULT_CHANNEL)
    a.add_argument("--no-build-check", dest="check_build", action="store_false",
                   help="Modal build durumunu (build_info.json status: ok) kontrol etme")
    sub.add_parser("list", help="kuyruğu göster")
    n = sub.add_parser("next-slot", help="sıradaki boş gün, 15:00 New York")
    n.add_argument("--channel", choices=channels, default=DEFAULT_CHANNEL)
    r = sub.add_parser("run", help="sıradaki bölümü indir, zamanlı (private) yükle")
    r.add_argument("--channel", choices=channels, action="append", default=None,
                   help="yalnızca bu kanal(lar) (varsayılan: hepsi)")
    for name, text in (("hold", "zamanlanmış videoyu durdur (private, publishAt yok)"),
                       ("release", "durdurulan videoyu tekrar zamanla / hatalıyı kuyruğa al")):
        h = sub.add_parser(name, help=text)
        h.add_argument("episode", metavar="EP")
        h.add_argument("--channel", choices=channels, default=None)
        if name == "release":
            h.add_argument("--at", type=upload.parse_publish_at, default=None, metavar="ISO8601",
                           help="belirli bir zaman (varsayılan: sıradaki boş gün 15:00 NY)")
    f = sub.add_parser("upload-file", help="dışarıda render edilmiş videoyu hemen yükle")
    f.add_argument("episode", metavar="EP")
    f.add_argument("--media", type=Path, required=True, metavar="KLASÖR",
                   help=f"{MEDIA_VIDEO} + {MEDIA_THUMBNAILS[0]} (isteğe bağlı: "
                        f"{', '.join(MEDIA_OVERRIDES)})")
    f.add_argument("--channel", choices=channels, default=DEFAULT_CHANNEL)
    f.add_argument("--at", type=upload.parse_publish_at, default=None, metavar="ISO8601",
                   help="zamanlı (private + publishAt); boş: şimdi herkese açık")
    f.add_argument("--replace", action="store_true",
                   help="beklemedeki (held) bölümü düzeltilmiş videoyla yeniden yükle")
    do = sub.add_parser("delete-old", help="değiştirilmiş bölümün gizli kalan eski sürümünü sil")
    do.add_argument("episode", metavar="EP")
    do.add_argument("--channel", choices=channels, default=None)
    pl = sub.add_parser("playlist-sync",
                        help="yüklenmiş videoları oynatma listelerine ekle")
    pl.add_argument("episodes", nargs="*", metavar="EP", help="boş: kuyruktaki hepsi")
    pl.add_argument("--channel", choices=channels, default=DEFAULT_CHANNEL)
    v = sub.add_parser("preview", help="önümüzdeki günlerin listesi (Türkçe)")
    v.add_argument("--days", type=int, default=7)
    v.add_argument("--markdown", action="store_true", help="Markdown (GitHub issue / özet)")
    return p


def main(argv: Sequence[str] | None = None, *, context: Context | None = None) -> int:
    args = make_parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    ctx = context or Context(queue_path=args.queue, console=Console())
    if context is None or args.queue != QUEUE_PATH:
        ctx.queue_path = args.queue
    try:
        if args.cmd == "add":
            return cmd_add(ctx, args.episode, args.channel, check_build=args.check_build)
        if args.cmd == "list":
            return cmd_list(ctx)
        if args.cmd == "next-slot":
            return cmd_next_slot(ctx, args.channel)
        if args.cmd == "run":
            return cmd_run(ctx, args.channel or _queue_channels(ctx))
        if args.cmd == "hold":
            return cmd_hold(ctx, args.episode, args.channel)
        if args.cmd == "release":
            return cmd_release(ctx, args.episode, args.channel, args.at)
        if args.cmd == "upload-file":
            return cmd_upload_file(ctx, args.episode, args.media, args.channel, args.at,
                                   replace=args.replace)
        if args.cmd == "delete-old":
            return cmd_delete_old(ctx, args.episode, args.channel)
        if args.cmd == "playlist-sync":
            return cmd_playlist_sync(ctx, args.episodes, args.channel)
        if args.cmd == "preview":
            return cmd_preview(ctx, args.days, args.markdown)
    except (ScheduleError, UploadError) as exc:
        ctx.console.error(str(exc))
        return 1
    except Exception as exc:  # noqa: BLE001 - never a traceback (could hold secrets)
        ctx.console.error(f"beklenmeyen hata: {type(exc).__name__}: {exc}")
        return 1
    return 2  # pragma: no cover - argparse rejects unknown commands


def _queue_channels(ctx: Context) -> list[str]:
    found = sorted({i.channel for i in load_queue(ctx.queue_path).items})
    return found or [DEFAULT_CHANNEL]



if __name__ == "__main__":
    raise SystemExit(main())
