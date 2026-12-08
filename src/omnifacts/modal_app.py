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

import hashlib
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
IMAGES_DIRNAME = "images"  # assets.IMAGES_DIRNAME (kept here: no omnifacts.assets import locally)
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


def _ep_images(channel: str, episode_id: str) -> Path:
    """Volume copy of the episode's ``images/`` folder (cache + gate.json)."""
    return Path(f"{DATA}{cloud.VOLUME_IMAGES}") / cloud.safe_name(channel, "channel") \
        / cloud.safe_name(episode_id, "episode id")


def narration_fingerprint(episode: Any) -> str:
    """Everything the narration depends on: segment texts, languages and the
    narrator settings (incl. a hash of the reference clip, see VoiceConfig.cache_id)."""
    from omnifacts import cli, voices

    cfg = voices.resolve_voices(None, cli.DEFAULT_LANGS, episode.id)
    data = {
        "langs": list(cli.DEFAULT_LANGS),
        "voices": {lang: c.cache_id() for lang, c in cfg.items()},
        "segments": [[seg.key, {lang: seg.text.get(lang, "") for lang in cli.DEFAULT_LANGS}]
                     for seg in episode.segments()],
    }
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def _cached_narration(out_vol: Path, fingerprint: str) -> dict[str, Any] | None:
    """The narration mark of an earlier complete TTS run with the same inputs."""
    try:
        mark = json.loads((out_vol / cloud.WORK_DIR / cloud.NARRATION_MARK).read_text())
    except (OSError, ValueError):
        return None
    return mark if isinstance(mark, dict) and mark.get("fingerprint") == fingerprint else None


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


@app.function(image=cpu_image, volumes=VOLUMES, cpu=cloud.IMAGES_RESOURCES.cpu,
              memory=cloud.IMAGES_RESOURCES.memory_mib, timeout=cloud.IMAGES_TIMEOUT_S,
              scaledown_window=SCALEDOWN_S, max_containers=1)
def fetch_images(channel: str, episodes: list[tuple[str, str]]) -> dict[str, dict[str, Any]]:
    """Images of every episode of a batch, strictly one episode after another.

    Seven parallel builds hitting Wikimedia at once got HTTP 429, so the search and
    downloads live here, in one container.  Each episode's ``images/`` folder is
    kept on the volume (``/images/<channel>/<ep>/``) and is the cache of the next
    run (``assets.fetch_image_sets`` reuses it).  The image gate
    (:func:`cloud.image_gate`) is stored as ``gate.json`` next to it; the render
    later reads exactly these images offline.
    """
    from omnifacts import cli
    from omnifacts.assets import fetch_image_sets
    from omnifacts.episode import load_episode

    volume.reload()
    gates: dict[str, dict[str, Any]] = {}
    for episode_id, episode_json_text in episodes:
        t0 = time.monotonic()
        vol_images = _ep_images(channel, episode_id)
        gate: dict[str, Any]
        try:
            ep_dir = _write_episode(episode_json_text, episode_id)
            episode = load_episode(ep_dir)
            out = Path("/tmp/omnifacts/images") / episode_id
            shutil.rmtree(out, ignore_errors=True)
            if vol_images.is_dir():
                _copy_tree(vol_images, out / IMAGES_DIRNAME)
            found = fetch_image_sets(episode, out, per_segment=cli.IMAGES_PER_SEGMENT)
            counts = {key: len(found.get(key, [])) for key in
                      (seg.key for seg in episode.segments() if seg.kind != "outro")
                      if key != "hook"}
            missing = cloud.image_gate(counts, list(counts), has_hook=episode.hook is not None)
            gate = {"counts": counts, "missing": missing,
                    "warnings": cloud.image_warnings(counts, list(counts)), "error": None}
            _copy_tree(out / IMAGES_DIRNAME, vol_images,
                       keep=lambda rel: rel.name != cloud.GATE_FILE)
        except Exception as exc:  # noqa: BLE001 - this episode needs review, others go on
            gate = {"counts": {}, "missing": [], "warnings": [],
                    "error": f"{type(exc).__name__}: {exc}"[:500]}
        gate["seconds"] = round(time.monotonic() - t0, 1)
        gate["checked_at"] = datetime.now(UTC).isoformat(timespec="seconds")
        vol_images.mkdir(parents=True, exist_ok=True)
        (vol_images / cloud.GATE_FILE).write_text(json.dumps(gate, indent=2) + "\n",
                                                  encoding="utf-8")
        volume.commit()
        gates[episode_id] = gate
        print(f"{episode_id}: {sum(gate['counts'].values())} image(s)"
              + (f", needs review: {cloud.missing_text(gate['missing'])}" if gate["missing"]
                 else "") + (f", error: {gate['error']}" if gate["error"] else ""), flush=True)
    return gates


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
    episode = load_episode(ep_dir)
    tracks = tts.build_tracks(episode, work, langs=cli.DEFAULT_LANGS)
    shutil.copy2(ep_dir / "episode.json", work / "episode.json")
    (work / cloud.NARRATION_MARK).write_text(json.dumps({  # lets a rebuild skip the GPU
        "fingerprint": narration_fingerprint(episode), "narration_s": float(tracks.total),
    }), encoding="utf-8")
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
    """Stage 2 (CPU): ``omnifacts build`` with the cached narration and the images
    :func:`fetch_images` stored (read offline: no image host is contacted here)."""
    t0 = time.monotonic()
    import dataclasses

    from omnifacts import cli
    from omnifacts.assets import ImageAsset, fetch_image_sets

    def offline_sets(episode: Any, out_dir: Path, *,
                     per_segment: int = cli.IMAGES_PER_SEGMENT) -> dict[str, list[ImageAsset]]:
        return fetch_image_sets(episode, out_dir, per_segment=per_segment, offline=True)

    volume.reload()
    ep_dir = _write_episode(episode_json_text, episode_id)
    out_vol = _ep_out(channel, episode_id)
    out = Path("/tmp/omnifacts/out") / episode_id
    _copy_tree(out_vol, out)
    for name in (cloud.BUILD_INFO, cloud.BUILD_FAILED):
        (out / name).unlink(missing_ok=True)
    shutil.rmtree(out / IMAGES_DIRNAME, ignore_errors=True)
    _copy_tree(_ep_images(channel, episode_id), out / IMAGES_DIRNAME,
               keep=lambda rel: rel.name != cloud.GATE_FILE)
    steps = dataclasses.replace(cli.default_steps(), fetch_image_sets=offline_sets)
    result = cli.build(ep_dir, out=out, style=None if style == "auto" else style, steps=steps)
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
    """One episode after :func:`fetch_images`: the image gate, GPU narration (skipped
    when the volume already holds it for the same text and narrator), CPU render.

    Writes ``build_info.json`` (status ``ok``, or ``needs_review`` when the gate
    failed: nothing rendered, no GPU) or ``build_failed.json`` and returns it."""
    from omnifacts.episode import load_episode

    started = datetime.now(UTC)
    tts_info: dict[str, Any] = {}
    render_info: dict[str, Any] = {}
    error: str | None = None
    status = "ok"
    cached = False
    volume.reload()
    out_vol = _ep_out(channel, episode_id)
    try:
        gate = json.loads((_ep_images(channel, episode_id) / cloud.GATE_FILE).read_text())
    except (OSError, ValueError):
        gate = {"counts": {}, "missing": [], "error": "no image check (gate.json) found"}
    missing = list(gate.get("missing") or [])
    if gate.get("error") and not missing:
        missing = [{"segment": "images", "have": 0, "need": 1, "error": gate["error"]}]
    if missing:
        status = "needs_review"
    else:
        try:
            episode = load_episode(_write_episode(episode_json_text, episode_id))
            mark = _cached_narration(out_vol, narration_fingerprint(episode))
            if mark is not None:
                cached = True
                tts_info = {"narration_s": mark.get("narration_s"), "gpu": "none (cached)"}
                try:
                    render_info = render_episode.remote(channel, episode_json_text, style,
                                                        episode_id)
                except Exception:  # noqa: BLE001 - cache incomplete after all: use the GPU
                    cached = False
            if not render_info:
                tts_info = synthesize_narration.remote(channel, episode_json_text, episode_id)
                render_info = render_episode.remote(channel, episode_json_text, style,
                                                    episode_id)
        except Exception as exc:  # noqa: BLE001 - reported in build_failed.json
            error = f"{type(exc).__name__}: {exc}"[:2000]
            status = "failed"
    info = cloud.make_build_info(
        channel=channel, episode=episode_id, status=status,
        style=style, started_at=started, finished_at=datetime.now(UTC),
        gpu=tts_info.get("gpu"), narration_s=tts_info.get("narration_s"),
        gpu_seconds=float(tts_info.get("seconds", 0.0)),
        cpu_seconds=float(render_info.get("seconds", 0.0)),
        outputs=render_info.get("outputs", ()),
        warnings=[*(gate.get("warnings") or ()), *render_info.get("warnings", ())],
        error=error, images_seconds=float(gate.get("seconds", 0.0)),
        narration_cached=cached, image_counts=gate.get("counts") or {},
        missing_images=missing,
    )
    volume.reload()
    out_vol.mkdir(parents=True, exist_ok=True)
    name, stale = (cloud.BUILD_FAILED, cloud.BUILD_INFO) if error else \
        (cloud.BUILD_INFO, cloud.BUILD_FAILED)
    (out_vol / stale).unlink(missing_ok=True)
    (out_vol / name).write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    volume.commit()
    return info


# --- Shorts (omnifacts.shorts, docs/PUBLISH.md "Uzun bölümlerden kesilen Shorts") ------------------------------------


def _shorts_lines(channel: str) -> Path:
    from omnifacts import shorts

    return shorts.lines_dir(DATA, cloud.safe_name(channel, "channel"))


@app.function(image=cpu_image, volumes=VOLUMES, cpu=0.25, memory=512, timeout=300,
              scaledown_window=SCALEDOWN_S)
def short_lines_missing(channel: str, texts: list[str], style: str | None = None,
                        episode: str | None = None) -> list[str]:
    """Hook / CTA lines not yet in the Shorts line cache (no GPU when none).
    ``episode`` picks the narrator preset (voices.preset_for)."""
    from omnifacts import shorts

    volume.reload()
    return shorts.missing_lines(texts, _shorts_lines(channel), style, episode)


@app.function(image=gpu_image, gpu=cloud.TTS_RESOURCES.gpu, cpu=cloud.TTS_RESOURCES.cpu,
              memory=cloud.TTS_RESOURCES.memory_mib, volumes=VOLUMES,
              timeout=cloud.PREFLIGHT_TIMEOUT_S, scaledown_window=SCALEDOWN_S,
              env={"HF_HUB_OFFLINE": "1"})
def synthesize_short_lines(channel: str, texts: list[str], style: str | None = None,
                           episode: str | None = None) -> int:
    """GPU: only the new hook / CTA lines (the item narration comes from the long video)."""
    from omnifacts import shorts

    volume.reload()
    count = shorts.synthesize_lines(texts, _shorts_lines(channel), style, episode)
    volume.commit()
    return count


@app.function(image=gpu_image, gpu=cloud.TTS_RESOURCES.gpu, cpu=cloud.TTS_RESOURCES.cpu,
              memory=cloud.TTS_RESOURCES.memory_mib, volumes=VOLUMES,
              timeout=cloud.PREFLIGHT_TIMEOUT_S, scaledown_window=SCALEDOWN_S,
              env={"HF_HUB_OFFLINE": "1"})
def voice_ab_samples(text: str, variants: list[dict[str, Any]],
                     extra_ref: bytes | None = None) -> dict[str, bytes]:
    """GPU: the same ``text`` with several narrator settings, for an A/B listening test.

    Each variant: ``name``, ``ref`` ("narrator" = the volume clip, "extra" =
    ``extra_ref``, "builtin" = Chatterbox's own default voice, no clone),
    ``exaggeration``, ``cfg_weight``, ``temperature``.  Production code path
    (multilingual model, language_id "en", seed, phrasing, post-FX); nothing is
    cached or written to the volume.  Returns ``{name: mp3 bytes}``.
    """
    import asyncio
    import dataclasses

    from huggingface_hub import snapshot_download

    from omnifacts import voices

    volume.reload()
    tmp = Path("/tmp/omnifacts/voice_ab")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    extra = tmp / "extra_ref.wav"
    if extra_ref:
        extra.write_bytes(extra_ref)

    class BuiltinVoice(voices.ChatterboxSynth):  # the conds.pt that ships with the model
        def _conditioned_model(self) -> Any:
            from chatterbox.mtl_tts import Conditionals  # type: ignore[import-not-found]

            model = voices._chatterbox()
            ckpt = Path(snapshot_download(repo_id=voices._CHATTERBOX_REPO,
                                          allow_patterns=voices._CHATTERBOX_FILES))
            model.conds = Conditionals.load(ckpt / "conds.pt", map_location="cpu").to(model.device)
            voices._chatterbox_conds_key = None  # the next clone variant re-embeds its clip
            return model

    out: dict[str, bytes] = {}
    for v in variants:
        name = cloud.safe_name(str(v["name"]), "variant")
        ref = {"narrator": Path(ENV["OMNIFACTS_NARRATOR_REF"]), "extra": extra,
               "builtin": Path(ENV["OMNIFACTS_NARRATOR_REF"])}[v["ref"]]
        cfg = dataclasses.replace(
            voices.narrator_config(), reference_wav=ref,
            exaggeration=float(v["exaggeration"]), cfg_weight=float(v["cfg_weight"]),
            temperature=float(v.get("temperature", 0.8)))
        voices.check_reference(ref)
        cls = BuiltinVoice if v["ref"] == "builtin" else voices.ChatterboxSynth
        synth = cls("en", ref, exaggeration=cfg.exaggeration, cfg_weight=cfg.cfg_weight,
                    temperature=cfg.temperature, seed=cfg.seed, phrasing=cfg.phrasing)
        mp3 = tmp / f"{name}.mp3"
        asyncio.run(synth(text, cfg.voice, mp3))  # no engine_id: no sentence cache
        out[name] = mp3.read_bytes()
        print(f"{name}: {len(out[name])} bytes", flush=True)
    return out


@app.function(image=cpu_image, cpu=2.0, memory=4096, volumes=VOLUMES, timeout=1800,
              scaledown_window=SCALEDOWN_S)
def render_short(channel: str, episode_json_text: str, spec: dict[str, Any]) -> dict[str, Any]:
    """CPU: one vertical Short from the parent's cached narration and images."""
    from omnifacts import shorts
    from omnifacts.episode import load_episode

    volume.reload()
    sid = cloud.safe_name(str(spec["id"]).lower(), "short id")
    parent = str(spec["parent"])
    ep_dir = _write_episode(episode_json_text, parent)
    tmp = Path("/tmp/omnifacts/shorts") / sid
    root = tmp / "imgroot"
    _copy_tree(_ep_images(channel, parent), root / IMAGES_DIRNAME,
               keep=lambda rel: rel.name != cloud.GATE_FILE)
    out = Path(f"{DATA}{shorts.VOLUME_SHORTS}") / cloud.safe_name(channel, "channel") / sid
    try:
        info = shorts.render_short(
            spec, load_episode(ep_dir), parent_tts=_ep_out(channel, parent) / cloud.WORK_DIR
            / "tts", lines=_shorts_lines(channel), images_root=root, out=tmp / "out",
            tmp=tmp / "work", clips_dir=Path(f"{DATA}{shorts.VOLUME_SHORTS}")
            / cloud.safe_name(channel, "channel") / "clips")
    except Exception as exc:  # noqa: BLE001 - reported in short_info.json
        info = {"id": spec["id"], "status": "failed", "error": f"{type(exc).__name__}: {exc}"[:1500],
                "spec": spec}
        (tmp / "out").mkdir(parents=True, exist_ok=True)
        (tmp / "out" / shorts.INFO_FILE).write_text(json.dumps(info, indent=2), encoding="utf-8")
    volume.commit()  # keep downloaded clips (cache) before the reload
    volume.reload()
    shutil.rmtree(out, ignore_errors=True)
    _copy_tree(tmp / "out", out)
    volume.commit()
    return info
