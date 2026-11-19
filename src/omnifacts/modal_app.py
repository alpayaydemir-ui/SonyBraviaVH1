"""Modal app ``omnifacts``: batch episode builds in the cloud (docs/CLOUD.md).

Started from the local side (:mod:`omnifacts.cloud`); never run by hand.

Per episode :func:`build_episode` (a tiny orchestrator) runs two stages:

1. :func:`synthesize_narration` on a GPU (:data:`cloud.TTS_RESOURCES`): the
   Chatterbox narration, written with its sentence cache to
   ``/builds/<channel>/<ep>/build/`` on the volume.
2. :func:`render_episode` on CPU only (:data:`cloud.RENDER_RESOURCES`): the
   normal ``omnifacts build`` (images, music, visuals, render, thumbnail,
   metadata).  Its TTS step finds every chunk in the sentence cache, so the
   model is never loaded there (the CPU image has no Chatterbox: a cache miss
   fails loudly instead of synthesizing for hours on a CPU).

The GPU is billed only for the narration; ffmpeg/Pillow run on cheap cores.

Volume ``omnifacts-data`` (mounted at ``/data``)::

    /voice/narrator_ref.wav          private reference clip (cloud setup)
    /cache/hf/                       HF_HOME: Chatterbox weights
    /builds/<channel>/<ep>/          upload folder (+ build_info.json)
    /builds/<channel>/<ep>/build/    intermediates, TTS sentence cache

The image gets ``src/omnifacts`` and ``assets/fonts`` only
(:data:`cloud.IMAGE_DIRS` under :func:`cloud.find_project_root`, filtered by
:func:`cloud.image_ignore`); the reference voice never goes into an image layer.
"""

from __future__ import annotations

import json
import shutil
import time
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

import modal

from omnifacts import cloud

# Kept in sync with pyproject.toml by tests/test_cloud.py (the container has no
# pyproject.toml).  Python 3.12: kokoro 0.9.x and chatterbox 0.1.7 resolve there
# without --no-deps (they pin torch 2.6 / python < 3.13).
PYTHON_VERSION = "3.12"
BASE_DEPS: tuple[str, ...] = ("edge-tts>=7", "Pillow>=10", "kokoro>=0.9.4", "numpy")
CLONE_DEPS: tuple[str, ...] = ("chatterbox-tts==0.1.7",)
CPU_TORCH = ("torch==2.6.0", "torchaudio==2.6.0")
# resemble-perth (Chatterbox's PerTh watermark) imports pkg_resources, which
# setuptools 81 removed; without it perth.PerthImplicitWatermarker is None and
# ChatterboxMultilingualTTS() fails with "'NoneType' object is not callable".
# torch 2.6 pulls setuptools on Python 3.12, so pin it below 81 (watermark stays on).
PERTH_DEPS: tuple[str, ...] = ("setuptools<81",)
CPU_TORCH_INDEX = "https://download.pytorch.org/whl/cpu"
APT_PACKAGES: tuple[str, ...] = (
    "ffmpeg", "fontconfig", "fonts-dejavu-core", "fonts-liberation", "fonts-noto-core",
)

DATA = cloud.DATA_MOUNT
ENV = {
    "PYTHONPATH": f"{cloud.REMOTE_ROOT}/src",
    "PYTHONUNBUFFERED": "1",
    "OMNIFACTS_NARRATOR_REF": f"{DATA}{cloud.VOLUME_REFERENCE}",
    "HF_HOME": f"{DATA}{cloud.VOLUME_CACHE}/hf",
}


def _with_source(image: modal.Image) -> modal.Image:
    """Add the project files (last layer, mounted at start: no rebuild on code edits).

    The local checkout comes from :func:`cloud.find_project_root` ($OMNIFACTS_ROOT,
    else the working directory, else this file's tree): with a non-editable install
    this module sits in site-packages, next to no ``assets/``.  Inside a container
    the image is already built, so nothing is looked up there.
    """
    if not modal.is_local():
        return image
    for local_dir, remote_dir in cloud.image_dirs():
        image = image.add_local_dir(local_dir, remote_dir, ignore=cloud.image_ignore)
    return image


_base = modal.Image.debian_slim(python_version=PYTHON_VERSION).apt_install(*APT_PACKAGES).env(ENV)
cpu_image = _with_source(
    _base.pip_install(*CPU_TORCH, index_url=CPU_TORCH_INDEX).pip_install(*BASE_DEPS)
)
gpu_image = _with_source(
    _base.pip_install(*BASE_DEPS, *CLONE_DEPS, *PERTH_DEPS).env({"OMNIFACTS_DEVICE": "cuda"})
)

app = modal.App(cloud.APP_NAME, include_source=False)  # source comes from _with_source
volume = modal.Volume.from_name(cloud.VOLUME_NAME, create_if_missing=True)
VOLUMES: dict[str | PurePosixPath, modal.Volume | modal.CloudBucketMount] = {DATA: volume}
SCALEDOWN_S = 10  # idle containers are billed; batch work never reuses them for long


def _ep_out(channel: str, episode_id: str) -> Path:
    return Path(f"{DATA}{cloud.VOLUME_BUILDS}") / cloud.safe_name(channel, "channel") \
        / cloud.safe_name(episode_id, "episode id")


def _write_episode(episode_json_text: str, episode_id: str) -> Path:
    data = json.loads(episode_json_text)
    if data.get("id") != episode_id:
        raise ValueError(f"episode.json id {data.get('id')!r} != {episode_id!r}")
    ep_dir = Path("/tmp/omnifacts/episodes") / episode_id
    ep_dir.mkdir(parents=True, exist_ok=True)
    (ep_dir / "episode.json").write_text(episode_json_text, encoding="utf-8")
    return ep_dir


def _keep_on_volume(rel: Path) -> bool:
    """Files copied back after the render: everything but the big render layers."""
    if rel.parts[:1] != (cloud.WORK_DIR,):
        return True
    return rel.suffix.lower() in {".f32", ".json", ".mp3", ".srt", ".txt", ".wav", ".m4a"}


def _copy_tree(src: Path, dst: Path, keep: Any = None) -> None:
    for path in sorted(src.rglob("*")):
        rel = path.relative_to(src)
        if path.is_file() and (keep is None or keep(rel)):
            target = dst / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)


@app.function(image=cpu_image, volumes=VOLUMES, cpu=1.0, memory=1024, timeout=1800,
              scaledown_window=SCALEDOWN_S)
def prefetch_models() -> dict[str, bool]:
    """Download the Chatterbox weights into the volume once (before the GPUs start)."""
    from huggingface_hub import snapshot_download

    from omnifacts import voices

    volume.reload()
    snapshot_download(repo_id=voices._CHATTERBOX_REPO, allow_patterns=voices._CHATTERBOX_FILES)
    volume.commit()
    return {"reference": Path(ENV["OMNIFACTS_NARRATOR_REF"]).is_file()}


@app.function(image=gpu_image, gpu=cloud.TTS_RESOURCES.gpu, cpu=cloud.TTS_RESOURCES.cpu,
              memory=cloud.TTS_RESOURCES.memory_mib, volumes=VOLUMES,
              timeout=cloud.PREFLIGHT_TIMEOUT_S, scaledown_window=SCALEDOWN_S,
              env={"HF_HUB_OFFLINE": "1"})
def preflight() -> dict[str, Any]:
    """Smoke test before a batch: load Chatterbox on the GPU (watermarker included)
    and narrate one short sentence with the real narrator settings."""
    t0 = time.monotonic()
    import asyncio

    import perth  # type: ignore[import-not-found,import-untyped,unused-ignore]
    import torch

    from omnifacts import voices

    if perth.PerthImplicitWatermarker is None:  # see PERTH_DEPS
        raise voices.ModelLoadError(
            "perth.PerthImplicitWatermarker is None (pkg_resources missing; "
            "the image needs setuptools<81)")
    if not torch.cuda.is_available():
        raise RuntimeError("no CUDA device in the GPU container")
    cfg = voices.DEFAULT_VOICES["en"]
    synth = voices.make_synthesizer(cfg, "en")
    out = Path("/tmp/omnifacts/preflight/check.mp3")
    out.parent.mkdir(parents=True, exist_ok=True)
    cues = asyncio.run(synth(cloud.PREFLIGHT_TEXT, cfg.voice, out))
    if not out.is_file() or out.stat().st_size == 0 or not cues:
        raise RuntimeError("preflight produced no audio")
    return {"seconds": time.monotonic() - t0, "gpu": torch.cuda.get_device_name(0),
            "audio_s": float(cues[-1][1])}


@app.function(image=gpu_image, gpu=cloud.TTS_RESOURCES.gpu, cpu=cloud.TTS_RESOURCES.cpu,
              memory=cloud.TTS_RESOURCES.memory_mib, volumes=VOLUMES,
              timeout=cloud.TTS_TIMEOUT_S, scaledown_window=SCALEDOWN_S, max_containers=8,
              env={"HF_HUB_OFFLINE": "1"})  # weights come from prefetch_models
def synthesize_narration(channel: str, episode_json_text: str, episode_id: str) -> dict[str, Any]:
    """Stage 1 (GPU): narration + sentence cache -> ``/builds/<ch>/<ep>/build/``."""
    t0 = time.monotonic()
    import torch

    from omnifacts import cli, tts
    from omnifacts.episode import load_episode

    volume.reload()
    ep_dir = _write_episode(episode_json_text, episode_id)
    out_vol = _ep_out(channel, episode_id)
    work = Path("/tmp/omnifacts/out") / episode_id / cloud.WORK_DIR
    if (out_vol / cloud.WORK_DIR).is_dir():  # resume: reuse an earlier sentence cache
        _copy_tree(out_vol / cloud.WORK_DIR, work)
    tracks = tts.build_tracks(load_episode(ep_dir), work, langs=cli.DEFAULT_LANGS)
    shutil.copy2(ep_dir / "episode.json", work / "episode.json")
    _copy_tree(work, out_vol / cloud.WORK_DIR)
    volume.commit()
    return {
        "seconds": time.monotonic() - t0,
        "narration_s": float(tracks.total),
        "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "none",
    }


@app.function(image=cpu_image, cpu=cloud.RENDER_RESOURCES.cpu,
              memory=cloud.RENDER_RESOURCES.memory_mib, volumes=VOLUMES,
              timeout=cloud.RENDER_TIMEOUT_S, scaledown_window=SCALEDOWN_S)
def render_episode(
    channel: str, episode_json_text: str, style: str, episode_id: str
) -> dict[str, Any]:
    """Stage 2 (CPU): ``omnifacts build`` with the cached narration."""
    t0 = time.monotonic()
    from omnifacts import cli

    volume.reload()
    ep_dir = _write_episode(episode_json_text, episode_id)
    out_vol = _ep_out(channel, episode_id)
    out = Path("/tmp/omnifacts/out") / episode_id
    _copy_tree(out_vol, out)
    for name in (cloud.BUILD_INFO, cloud.BUILD_FAILED):
        (out / name).unlink(missing_ok=True)
    result = cli.build(ep_dir, out=out, style=None if style == "auto" else style)
    _copy_tree(out, out_vol, keep=_keep_on_volume)
    volume.commit()
    outputs = sorted(p.relative_to(out).as_posix() for p in out.rglob("*")
                     if p.is_file() and p.relative_to(out).parts[0] != cloud.WORK_DIR)
    return {"seconds": time.monotonic() - t0, "outputs": outputs,
            "warnings": list(result.warnings)}


@app.function(image=cpu_image, cpu=cloud.ORCHESTRATOR_RESOURCES.cpu,
              memory=cloud.ORCHESTRATOR_RESOURCES.memory_mib, volumes=VOLUMES,
              timeout=cloud.ORCHESTRATOR_TIMEOUT_S, scaledown_window=SCALEDOWN_S)
def build_episode(
    channel: str, episode_json_text: str, style: str, episode_id: str
) -> dict[str, Any]:
    """One episode: GPU narration, then CPU render; writes ``build_info.json``
    (or ``build_failed.json``) and returns the same document."""
    started = datetime.now(UTC)
    tts_info: dict[str, Any] = {}
    render_info: dict[str, Any] = {}
    error: str | None = None
    try:
        tts_info = synthesize_narration.remote(channel, episode_json_text, episode_id)
        render_info = render_episode.remote(channel, episode_json_text, style, episode_id)
    except Exception as exc:  # noqa: BLE001 - reported in build_failed.json
        error = f"{type(exc).__name__}: {exc}"[:2000]
    info = cloud.make_build_info(
        channel=channel, episode=episode_id, status="failed" if error else "ok",
        style=style, started_at=started, finished_at=datetime.now(UTC),
        gpu=tts_info.get("gpu"), narration_s=tts_info.get("narration_s"),
        gpu_seconds=float(tts_info.get("seconds", 0.0)),
        cpu_seconds=float(render_info.get("seconds", 0.0)),
        outputs=render_info.get("outputs", ()), warnings=render_info.get("warnings", ()),
        error=error,
    )
    volume.reload()
    out_vol = _ep_out(channel, episode_id)
    out_vol.mkdir(parents=True, exist_ok=True)
    name, stale = (cloud.BUILD_FAILED, cloud.BUILD_INFO) if error else \
        (cloud.BUILD_INFO, cloud.BUILD_FAILED)
    (out_vol / stale).unlink(missing_ok=True)
    (out_vol / name).write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    volume.commit()
    return info
