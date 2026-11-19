"""Cloud batch builds on Modal: ``python -m omnifacts.cloud`` (or ``omnifacts cloud``).

The Modal app itself lives in :mod:`omnifacts.modal_app`; this module is the
local side and everything that must work without the ``modal`` package
(argument parsing, cost estimates, ``--dry-run``, the image file list and the
``build_info.json`` format), so the planning path never touches the network.

Commands::

    setup                         upload assets/voice/narrator_ref.wav to the volume
    build EP_DIR [EP_DIR ...]     build a batch in parallel (--style, --channel,
                                  --max-usd, --dry-run, --no-detach)
    status                        list the builds on the volume
    fetch EP [--out out/]         download one build folder

Each episode runs in two stages (see docs/CLOUD.md): narration on a GPU
container (:data:`TTS_RESOURCES`), then images + visuals + render on a cheaper
CPU container (:data:`RENDER_RESOURCES`), which reuses the narration through
the sentence cache in ``/builds/<channel>/<ep>/build/`` on the volume.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

ROOT_ENV = "OMNIFACTS_ROOT"  # checkout to build images from (overrides the search)
APP_NAME = "omnifacts"
VOLUME_NAME = "omnifacts-data"
DEFAULT_CHANNEL = "omnifacts"
DEFAULT_MAX_USD = 5.0
REFERENCE_REL = Path("assets") / "voice" / "narrator_ref.wav"  # relative to the project root

# --- volume layout (paths inside the volume; mounted at DATA_MOUNT) ----------------
DATA_MOUNT = "/data"
VOLUME_REFERENCE = "/voice/narrator_ref.wav"
VOLUME_CACHE = "/cache"  # HF_HOME (Chatterbox weights)
VOLUME_BUILDS = "/builds"
BUILD_INFO = "build_info.json"  # written when a build succeeded
BUILD_FAILED = "build_failed.json"  # same format, status "failed"
WORK_DIR = "build"  # intermediates (TTS sentence cache, layers); not fetched by default

# --- image layout ------------------------------------------------------------------
REMOTE_ROOT = "/app"  # project root inside the containers (voices/styles use parents[2])
# local directory (relative to the project root) -> remote directory; nothing else is added
IMAGE_DIRS: tuple[tuple[str, str], ...] = (
    ("src/omnifacts", f"{REMOTE_ROOT}/src/omnifacts"),
    ("assets/fonts", f"{REMOTE_ROOT}/assets/fonts"),
)
_IMAGE_SKIP_PARTS = frozenset({"voice", "__pycache__", ".mypy_cache", ".pytest_cache"})
_IMAGE_SKIP_SUFFIXES = frozenset({".wav", ".mp3", ".m4a", ".flac", ".pyc"})

# --- prices (Modal list prices, USD per second; check https://modal.com/pricing) ----
GPU_USD_PER_S: dict[str, float] = {
    "T4": 0.000164,
    "L4": 0.000222,
    "A10G": 0.000306,
    "L40S": 0.000542,
}
CPU_CORE_USD_PER_S = 0.0000131  # per physical core
MEMORY_GIB_USD_PER_S = 0.00000222
CONTAINER_OVERHEAD_S = 40.0  # cold start + scaledown window, billed per container


@dataclass(frozen=True)
class Resources:
    """What one Modal container reserves (Modal bills max(reserved, used))."""

    cpu: float  # physical cores
    memory_mib: int
    gpu: str | None = None

    def usd_per_s(self) -> float:
        gpu = GPU_USD_PER_S[self.gpu] if self.gpu else 0.0
        return (gpu + self.cpu * CPU_CORE_USD_PER_S
                + self.memory_mib / 1024 * MEMORY_GIB_USD_PER_S)

    def usd(self, seconds: float) -> float:
        return (max(seconds, 0.0) + CONTAINER_OVERHEAD_S) * self.usd_per_s()


GPU = "L4"  # see docs/CLOUD.md "GPU seçimi"
TTS_RESOURCES = Resources(cpu=2.0, memory_mib=8192, gpu=GPU)
RENDER_RESOURCES = Resources(cpu=4.0, memory_mib=8192)
ORCHESTRATOR_RESOURCES = Resources(cpu=0.25, memory_mib=512)
TTS_TIMEOUT_S = 2 * 3600
PREFLIGHT_TIMEOUT_S = 15 * 60
PREFLIGHT_S = 150.0  # estimate: model load + one sentence on the GPU
PREFLIGHT_TEXT = "Here is a quick check of the narrator voice."
RENDER_TIMEOUT_S = 2 * 3600
ORCHESTRATOR_TIMEOUT_S = TTS_TIMEOUT_S + RENDER_TIMEOUT_S + 600

# --- estimates (conservative guesses; compare with build_info.json after a batch) ----
WORDS_PER_SECOND = 2.5  # ~150 wpm narration
TTS_GPU_RTF = 1.0  # GPU seconds per second of narration (Chatterbox, batch 1)
TTS_FIXED_S = 120.0  # model load from the volume + reference conditioning
RENDER_RTF = 1.5  # CPU seconds per second of video (4 cores)
RENDER_FIXED_S = 90.0  # image search/download, thumbnail, metadata

_SAFE_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


# --- project root --------------------------------------------------------------------


class ProjectRootError(RuntimeError):
    """The omnifacts checkout (pyproject.toml + assets/ + src/omnifacts/) was not found."""


def is_project_root(path: Path) -> bool:
    return ((path / "pyproject.toml").is_file() and (path / "assets").is_dir()
            and (path / "src" / "omnifacts").is_dir())


def find_project_root(
    *, env: Mapping[str, str] | None = None, cwd: Path | None = None, here: Path | None = None,
) -> Path:
    """The checkout whose files go into the Modal image and whose reference voice
    ``setup`` uploads.

    Order: ``$OMNIFACTS_ROOT`` (must be a checkout), then the working directory and
    its parents, then the source tree of this module (editable installs).  With a
    regular ``pip install .`` the module lives in site-packages, which has no
    ``assets/``, so the search from the working directory is what finds the repo.
    """
    env = os.environ if env is None else env
    explicit = env.get(ROOT_ENV, "").strip()
    if explicit:
        root = Path(explicit).expanduser().resolve()
        if not is_project_root(root):
            raise ProjectRootError(
                f"{ROOT_ENV}={explicit} is not an omnifacts checkout "
                "(needs pyproject.toml, assets/ and src/omnifacts/)")
        return root
    start = (Path.cwd() if cwd is None else cwd).resolve()
    for candidate in (start, *start.parents):
        if is_project_root(candidate):
            return candidate
    fallback = (Path(__file__) if here is None else here).resolve().parents[2]
    if is_project_root(fallback):
        return fallback
    raise ProjectRootError(
        f"omnifacts checkout not found from {start} or {fallback}: run from the repository "
        f"root or set {ROOT_ENV}=/path/to/checkout")


# --- estimates ---------------------------------------------------------------------


@dataclass(frozen=True)
class Estimate:
    narration_s: float
    tts_s: float
    render_s: float

    @property
    def wall_s(self) -> float:
        return self.tts_s + self.render_s

    @property
    def breakdown(self) -> dict[str, float]:
        return cost_breakdown(self.tts_s, self.render_s, self.wall_s)

    @property
    def usd(self) -> float:
        return round(sum(self.breakdown.values()), 4)


def cost_breakdown(tts_s: float, render_s: float, wall_s: float) -> dict[str, float]:
    """USD per stage for measured (or estimated) container seconds."""
    return {
        "tts_gpu": round(TTS_RESOURCES.usd(tts_s), 4),
        "render_cpu": round(RENDER_RESOURCES.usd(render_s), 4),
        "orchestrator": round(ORCHESTRATOR_RESOURCES.usd(wall_s), 4),
    }


def count_words(text: str) -> int:
    return len(text.split())


def narration_words(episode: Any) -> int:
    """English words narrated in ``episode`` (an :class:`omnifacts.episode.Episode`)."""
    return sum(count_words(seg.text.get("en", "")) for seg in episode.segments())


def estimate(narration_s: float) -> Estimate:
    return Estimate(
        narration_s=narration_s,
        tts_s=TTS_FIXED_S + narration_s * TTS_GPU_RTF,
        render_s=RENDER_FIXED_S + narration_s * RENDER_RTF,
    )


def preflight_usd() -> float:
    """Cost of the GPU smoke test that runs before a batch."""
    return round(TTS_RESOURCES.usd(PREFLIGHT_S), 4)


class PreflightError(RuntimeError):
    """The GPU smoke test failed: the batch was not started."""


class BudgetError(Exception):
    """The estimated batch cost is above ``--max-usd``."""


def check_budget(total_usd: float, max_usd: float) -> None:
    if total_usd > max_usd:
        raise BudgetError(
            f"estimated cost ${total_usd:.2f} is above --max-usd {max_usd:.2f}; "
            "nothing was started (raise --max-usd or build fewer episodes)"
        )


# --- build_info.json ---------------------------------------------------------------

BUILD_INFO_SCHEMA = 1
BUILD_INFO_KEYS: tuple[str, ...] = (
    "schema", "channel", "episode", "status", "style", "gpu", "started_at",
    "finished_at", "duration_s", "narration_s", "gpu_seconds", "cpu_seconds",
    "estimated_usd", "cost_breakdown", "outputs", "warnings", "error",
)
STATUSES = ("ok", "failed")


def make_build_info(
    *,
    channel: str,
    episode: str,
    status: str,
    style: str | None,
    started_at: datetime,
    finished_at: datetime,
    gpu: str | None = None,
    narration_s: float | None = None,
    gpu_seconds: float = 0.0,
    cpu_seconds: float = 0.0,
    outputs: Sequence[str] = (),
    warnings: Sequence[str] = (),
    error: str | None = None,
) -> dict[str, Any]:
    """The ``build_info.json`` document (also used for ``build_failed.json``)."""
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}, got {status!r}")
    duration = (finished_at - started_at).total_seconds()
    breakdown = cost_breakdown(gpu_seconds, cpu_seconds, duration)
    return {
        "schema": BUILD_INFO_SCHEMA,
        "channel": channel,
        "episode": episode,
        "status": status,
        "style": style or "auto",
        "gpu": gpu or TTS_RESOURCES.gpu,
        "started_at": started_at.astimezone(UTC).isoformat(timespec="seconds"),
        "finished_at": finished_at.astimezone(UTC).isoformat(timespec="seconds"),
        "duration_s": round(duration, 1),
        "narration_s": None if narration_s is None else round(narration_s, 1),
        "gpu_seconds": round(gpu_seconds, 1),
        "cpu_seconds": round(cpu_seconds, 1),
        "estimated_usd": round(sum(breakdown.values()), 4),
        "cost_breakdown": breakdown,
        "outputs": sorted(outputs),
        "warnings": list(warnings),
        "error": error,
    }


def validate_build_info(info: Mapping[str, Any]) -> None:
    """Raise ``ValueError`` if ``info`` is not a ``build_info.json`` document."""
    missing = [k for k in BUILD_INFO_KEYS if k not in info]
    if missing:
        raise ValueError(f"build_info.json lacks {', '.join(missing)}")
    if info["status"] not in STATUSES:
        raise ValueError(f"bad status {info['status']!r}")
    for key in ("duration_s", "gpu_seconds", "cpu_seconds", "estimated_usd"):
        if not isinstance(info[key], int | float) or info[key] < 0:
            raise ValueError(f"{key} must be a non-negative number")


# --- image contents ----------------------------------------------------------------


def image_ignore(path: Path) -> bool:
    """True for files that must never go into a container image (voice, caches)."""
    if any(part in _IMAGE_SKIP_PARTS for part in path.parts):
        return True
    return path.suffix.lower() in _IMAGE_SKIP_SUFFIXES or path.name.startswith(".")


def image_dirs(root: Path | None = None) -> list[tuple[Path, str]]:
    """(local directory, remote directory) the image adds (filtered by :func:`image_ignore`)."""
    root = find_project_root() if root is None else root
    out = []
    for local_dir, remote_dir in IMAGE_DIRS:
        base = root / local_dir
        if not base.is_dir():
            raise ProjectRootError(f"{base} is missing (project root {root})")
        out.append((base, remote_dir))
    return out


def image_files(root: Path | None = None) -> list[tuple[Path, str]]:
    """(local file, remote path) for every file the image gets from the project."""
    out: list[tuple[Path, str]] = []
    for base, remote_dir in image_dirs(root):
        for path in sorted(base.rglob("*")):
            rel = path.relative_to(base)
            if path.is_file() and not image_ignore(rel):
                out.append((path, f"{remote_dir}/{rel.as_posix()}"))
    return out


# --- jobs --------------------------------------------------------------------------


@dataclass(frozen=True)
class Job:
    channel: str
    episode_id: str
    episode_json: str
    style: str  # a style name or "auto"
    estimate: Estimate

    def args(self) -> tuple[str, str, str, str]:
        """Positional arguments of ``modal_app.build_episode``."""
        return (self.channel, self.episode_json, self.style, self.episode_id)


def safe_name(value: str, what: str) -> str:
    if not _SAFE_NAME.match(value):
        raise ValueError(f"{what} {value!r}: use lowercase letters, digits, - and _")
    return value


def plan_jobs(ep_dirs: Sequence[Path], *, channel: str, style: str) -> list[Job]:
    """Validate the episodes locally (no network) and estimate each one."""
    from omnifacts.episode import EPISODE_FILENAME, load_episode

    safe_name(channel, "channel")
    if style != "auto":
        from omnifacts.styles import STYLES

        if style not in STYLES:
            raise ValueError(f"unknown style {style!r} (auto, {', '.join(sorted(STYLES))})")
    jobs: list[Job] = []
    seen: set[str] = set()
    for ep_dir in ep_dirs:
        episode = load_episode(ep_dir)
        ep_id = safe_name(episode.id, "episode id")
        if ep_id in seen:
            raise ValueError(f"episode {ep_id} is listed twice")
        seen.add(ep_id)
        text = (Path(ep_dir) / EPISODE_FILENAME).read_text(encoding="utf-8")
        narration = narration_words(episode) / WORDS_PER_SECOND
        jobs.append(Job(channel, ep_id, text, style, estimate(narration)))
    return jobs


# --- backend (Modal) ---------------------------------------------------------------


@dataclass(frozen=True)
class RemoteEntry:
    path: str  # relative to the volume root, no leading slash
    is_dir: bool
    size: int = 0


class Backend(Protocol):
    def upload_reference(self, local: Path) -> None: ...

    def run_batch(
        self, jobs: Sequence[Job], *, detach: bool,
        on_result: Callable[[dict[str, Any]], None], preflight: bool = True,
    ) -> None: ...

    def list_dir(self, path: str, *, recursive: bool = False) -> list[RemoteEntry]: ...

    def read_bytes(self, path: str) -> bytes | None: ...

    def download(self, path: str, dest: Path) -> int: ...


class ModalBackend:
    """:class:`Backend` on the real Modal app (needs ``pip install '.[cloud]'``)."""

    def __init__(self, volume: Any = None) -> None:
        try:
            import modal
            from modal.exception import NotFoundError
        except ImportError as exc:
            raise SystemExit("modal is not installed: pip install -e '.[cloud]'") from exc
        self.modal = modal
        # a missing path on the volume raises modal's NotFoundError (not FileNotFoundError)
        self.not_found: tuple[type[Exception], ...] = (FileNotFoundError, NotFoundError)
        self.volume = volume if volume is not None else \
            modal.Volume.from_name(VOLUME_NAME, create_if_missing=True)

    def upload_reference(self, local: Path) -> None:
        with self.volume.batch_upload(force=True) as batch:
            batch.put_file(str(local), VOLUME_REFERENCE)

    def run_batch(
        self, jobs: Sequence[Job], *, detach: bool,
        on_result: Callable[[dict[str, Any]], None], preflight: bool = True,
    ) -> None:
        """Prefetch the weights, run the GPU smoke test (unless ``preflight=False``),
        then the batch; raises :class:`PreflightError` before any episode starts."""
        from omnifacts import modal_app

        with self.modal.enable_output(), modal_app.app.run(detach=detach):
            ready = modal_app.prefetch_models.remote()
            if not ready.get("reference"):
                raise SystemExit(
                    f"no reference voice on the volume ({VOLUME_REFERENCE}); "
                    "run: python -m omnifacts.cloud setup"
                )
            if preflight:
                print("preflight: one sentence on the GPU ...", flush=True)
                try:
                    check = modal_app.preflight.remote()
                except Exception as exc:  # noqa: BLE001 - reported, batch not started
                    raise PreflightError(f"{type(exc).__name__}: {exc}") from exc
                print(f"preflight ok: {check.get('gpu')}, {check.get('audio_s', 0):.1f} s of "
                      f"speech in {check.get('seconds', 0):.0f} s", flush=True)
            for result in modal_app.build_episode.starmap(
                [job.args() for job in jobs], order_outputs=False, return_exceptions=True,
            ):
                on_result(result if isinstance(result, dict) else {"error": str(result)})

    def list_dir(self, path: str, *, recursive: bool = False) -> list[RemoteEntry]:
        from modal.types import FileEntryType

        try:
            entries = self.volume.listdir(path, recursive=recursive)
        except self.not_found:
            return []
        return [RemoteEntry(e.path.lstrip("/"), e.type == FileEntryType.DIRECTORY, e.size)
                for e in entries]

    def read_bytes(self, path: str) -> bytes | None:
        try:
            return b"".join(self.volume.read_file(path))
        except self.not_found:
            return None

    def download(self, path: str, dest: Path) -> int:
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".part")
        size = 0
        with tmp.open("wb") as fh:
            for chunk in self.volume.read_file(path):
                fh.write(chunk)
                size += len(chunk)
        tmp.replace(dest)
        return size


# --- commands ----------------------------------------------------------------------


def _fmt_s(seconds: float | None) -> str:
    if seconds is None:
        return "-"
    m, s = divmod(int(round(seconds)), 60)
    return f"{m // 60}h{m % 60:02d}m" if m >= 60 else f"{m}m{s:02d}s"


def _table(header: Sequence[str], rows: Iterable[Sequence[str]]) -> str:
    rows = [list(header), *(list(r) for r in rows)]
    widths = [max(len(r[i]) for r in rows) for i in range(len(header))]
    return "\n".join("  ".join(c.ljust(w) for c, w in zip(r, widths, strict=True)).rstrip()
                     for r in rows)


def print_plan(jobs: Sequence[Job], max_usd: float, *, preflight: bool = True) -> float:
    total = round(sum(j.estimate.usd for j in jobs) + (preflight_usd() if preflight else 0), 4)
    print(f"plan: {len(jobs)} episode(s), channel {jobs[0].channel if jobs else '-'}; "
          f"TTS on {TTS_RESOURCES.gpu} GPU, render on {RENDER_RESOURCES.cpu:g}-core CPU")
    print(_table(
        ("episode", "style", "narration", "tts (gpu)", "render (cpu)", "est. $"),
        ((j.episode_id, j.style, _fmt_s(j.estimate.narration_s), _fmt_s(j.estimate.tts_s),
          _fmt_s(j.estimate.render_s), f"{j.estimate.usd:.2f}") for j in jobs),
    ))
    if preflight:
        print(f"preflight (GPU smoke test, one sentence): ${preflight_usd():.2f} "
              "(--skip-preflight to skip)")
    print(f"total estimated: ${total:.2f} (limit --max-usd {max_usd:.2f})")
    return total


def cmd_build(args: argparse.Namespace, backend_factory: Callable[[], Backend]) -> int:
    try:
        jobs = plan_jobs(args.episode_dirs, channel=args.channel, style=args.style)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    total = print_plan(jobs, args.max_usd, preflight=not args.skip_preflight)
    try:
        check_budget(total, args.max_usd)
    except BudgetError as exc:
        print(f"stop: {exc}", file=sys.stderr)
        return 3
    if args.dry_run:
        print("dry run: nothing started, no network used")
        return 0
    backend = backend_factory()
    results: dict[str, dict[str, Any]] = {}
    done = 0

    def on_result(info: dict[str, Any]) -> None:
        nonlocal done
        done += 1
        ep = str(info.get("episode") or f"?{done}")
        results[ep] = info
        print(f"[{done}/{len(jobs)}] {ep}: {info.get('status', 'error')} "
              f"{_fmt_s(info.get('duration_s'))} ${float(info.get('estimated_usd') or 0):.2f}"
              + (f"  {info['error']}" if info.get("error") else ""), flush=True)

    print(f"starting {len(jobs)} build(s) on Modal "
          f"({'detached: they keep running if this machine goes offline' if args.detach else 'attached'})",
          flush=True)
    try:
        backend.run_batch(jobs, detach=args.detach, on_result=on_result,
                          preflight=not args.skip_preflight)
    except PreflightError as exc:
        print(f"stop: preflight failed, no episode was started: {exc}", file=sys.stderr)
        return 4
    return print_results(jobs, results)


def print_results(jobs: Sequence[Job], results: Mapping[str, Mapping[str, Any]]) -> int:
    rows = []
    total = 0.0
    failed = 0
    for job in jobs:
        info = results.get(job.episode_id, {})
        status = str(info.get("status", "error"))
        failed += status != "ok"
        usd = float(info.get("estimated_usd") or 0.0)
        total += usd
        rows.append((job.episode_id, status, _fmt_s(info.get("duration_s")), f"{usd:.2f}"))
    for ep, info in results.items():  # infrastructure errors without an episode id
        if ep not in {j.episode_id for j in jobs}:
            rows.append((ep, "error", "-", "0.00"))
    print(_table(("episode", "status", "time", "cost $"), rows))
    print(f"total estimated cost: ${total:.2f}")
    return 1 if failed else 0


def cmd_setup(args: argparse.Namespace, backend_factory: Callable[[], Backend]) -> int:
    ref = Path(args.ref) if args.ref is not None else find_project_root() / REFERENCE_REL
    if not ref.is_file():
        print(f"error: reference voice not found: {ref}", file=sys.stderr)
        return 2
    backend_factory().upload_reference(ref)
    print(f"uploaded reference voice ({ref.stat().st_size} bytes) -> "
          f"volume {VOLUME_NAME}:{VOLUME_REFERENCE}")
    return 0


def cmd_status(args: argparse.Namespace, backend_factory: Callable[[], Backend]) -> int:
    backend = backend_factory()
    base = f"{VOLUME_BUILDS}/{safe_name(args.channel, 'channel')}"
    eps = sorted(Path(e.path).name for e in backend.list_dir(base) if e.is_dir)
    if not eps:
        print(f"Henüz build yok. ({VOLUME_NAME}:{base})")
        return 0
    rows = []
    for ep in eps:
        info: dict[str, Any] = {}
        for name in (BUILD_INFO, BUILD_FAILED):
            raw = backend.read_bytes(f"{base}/{ep}/{name}")
            if raw is not None:
                info = json.loads(raw)
                break
        rows.append((ep, str(info.get("status", "running/incomplete")),
                     str(info.get("finished_at", "-")), _fmt_s(info.get("duration_s")),
                     f"{float(info.get('estimated_usd') or 0):.2f}"))
    print(_table(("episode", "status", "finished (UTC)", "time", "cost $"), rows))
    return 0


def cmd_fetch(args: argparse.Namespace, backend_factory: Callable[[], Backend]) -> int:
    backend = backend_factory()
    ep = safe_name(args.episode, "episode")
    base = f"{VOLUME_BUILDS}/{safe_name(args.channel, 'channel')}/{ep}"
    prefix = base.lstrip("/") + "/"
    dest_root = (Path(args.out) / ep).resolve()
    count = total = 0
    for entry in backend.list_dir(base, recursive=True):
        if entry.is_dir or not entry.path.startswith(prefix):
            continue
        rel = Path(entry.path[len(prefix):])
        if not args.all and rel.parts[:1] == (WORK_DIR,):
            continue
        dest = (dest_root / rel).resolve()
        if not dest.is_relative_to(dest_root):
            raise ValueError(f"refusing to write outside {dest_root}: {rel}")
        total += backend.download(entry.path, dest)
        count += 1
    if not count:
        print(f"error: build bulunamadı: {VOLUME_NAME}:{base} (henüz üretilmemiş olabilir; "
              "bkz. python -m omnifacts.cloud status)", file=sys.stderr)
        return 1
    print(f"fetched {count} file(s), {total / 1e6:.1f} MB -> {dest_root}")
    return 0


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="omnifacts cloud", description="build episodes on Modal (docs/CLOUD.md)")
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("setup", help="upload the reference voice to the Modal volume")
    s.add_argument("--ref", type=Path, default=None, help=argparse.SUPPRESS)
    b = sub.add_parser("build", help="build a batch of episodes in parallel")
    b.add_argument("episode_dirs", nargs="+", type=Path, metavar="EP_DIR")
    b.add_argument("--style", default="auto", help="visual style or auto (default: auto)")
    b.add_argument("--channel", default=DEFAULT_CHANNEL)
    b.add_argument("--max-usd", type=float, default=DEFAULT_MAX_USD,
                   help=f"stop before starting if the estimate is higher (default {DEFAULT_MAX_USD:g})")
    b.add_argument("--dry-run", action="store_true",
                   help="print the plan and the cost estimate, start nothing")
    b.add_argument("--skip-preflight", action="store_true",
                   help="do not narrate a test sentence on the GPU before the batch")
    b.add_argument("--detach", action=argparse.BooleanOptionalAction, default=True,
                   help="keep the builds running if this machine disconnects (default: on)")
    st = sub.add_parser("status", help="list the builds on the volume")
    st.add_argument("--channel", default=DEFAULT_CHANNEL)
    f = sub.add_parser("fetch", help="download one build folder")
    f.add_argument("episode", metavar="EP")
    f.add_argument("--out", type=Path, default=Path("out"))
    f.add_argument("--channel", default=DEFAULT_CHANNEL)
    f.add_argument("--all", action="store_true", help=f"also download {WORK_DIR}/ intermediates")
    return parser


_COMMANDS: dict[str, Callable[[argparse.Namespace, Callable[[], Backend]], int]] = {
    "setup": cmd_setup, "build": cmd_build, "status": cmd_status, "fetch": cmd_fetch,
}


def main(argv: Sequence[str] | None = None, *, backend: Backend | None = None) -> int:
    args = make_parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    if getattr(args, "max_usd", 1.0) < 0:
        print("error: --max-usd must not be negative", file=sys.stderr)
        return 2

    def factory() -> Backend:
        return backend if backend is not None else ModalBackend()

    try:
        return _COMMANDS[args.command](args, factory)
    except (ValueError, ProjectRootError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
