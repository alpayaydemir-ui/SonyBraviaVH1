"""Items' own 3D clips in long videos ("clip": "local:<name>", tools/three3d)."""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from omnifacts.check import check_clips
from omnifacts.episode import EpisodeError, load_episode
from omnifacts.render import FPS, HEIGHT, WIDTH, chunk_job, plan_frames, plan_shots, render_video
from omnifacts.visuals import item_clip

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


def _clip(root: Path, name: str, seconds: float = 2.0, meta: bool = True) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    out = root / f"{name}.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"testsrc2=s=640x360:r={FPS}:d={seconds}", "-pix_fmt", "yuv420p", str(out)],
                   check=True)
    if meta:
        (root / f"{name}.json").write_text(json.dumps(
            {"author": "OmniFacts 3D", "license": "Public Domain",
             "source_url": "https://science.nasa.gov/"}), encoding="utf-8")
    return out


def test_episode_item_clip_parsed(episode_dict: dict[str, Any],
                                  write_episode: Callable[[Any], Path]) -> None:
    episode_dict["items"][0]["clip"] = "local:earth-shadow"
    ep = load_episode(write_episode(episode_dict))
    rank = episode_dict["items"][0]["rank"]
    assert next(it for it in ep.items if it.rank == rank).clip == "local:earth-shadow"
    assert sum(1 for it in ep.items if it.clip) == 1


@pytest.mark.parametrize("bad", ["File:x.webm", "local:Bad Name", "earth"])
def test_episode_item_clip_rejects_other_forms(
        episode_dict: dict[str, Any], write_episode: Callable[[Any], Path], bad: str) -> None:
    episode_dict["items"][0]["clip"] = bad
    with pytest.raises(EpisodeError, match="clip"):
        load_episode(write_episode(episode_dict))


@needs_ffmpeg
def test_check_clips_and_item_clip(episode_dict: dict[str, Any],
                                   write_episode: Callable[[Any], Path], tmp_path: Path) -> None:
    root = tmp_path / "clips"
    _clip(root, "ok-clip")
    _clip(root, "no-credit", meta=False)
    episode_dict["items"][0]["clip"] = "local:ok-clip"
    ep = load_episode(write_episode(episode_dict))
    assert [r.status for r in check_clips(ep, root)] == ["ok"]
    seg = next(s for s in ep.segments() if s.rank == episode_dict["items"][0]["rank"])
    assert item_clip(ep, seg, root) == root / "ok-clip.mp4"
    assert item_clip(ep, next(s for s in ep.segments() if s.kind == "intro"), root) is None

    episode_dict["items"][1]["clip"] = "local:no-credit"
    episode_dict["items"][2]["clip"] = "local:missing"
    results = check_clips(load_episode(write_episode(episode_dict)), root)
    assert results[0].status == "fail" and "no-credit" in results[0].message
    assert "missing" in results[0].message


@needs_ffmpeg
def test_check_clips_default_root_is_project_dir(episode_dict: dict[str, Any],
                                                 write_episode: Callable[[Any], Path],
                                                 tmp_path: Path,
                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    # CI pip-installs the package, so clips are found from the working directory
    _clip(tmp_path / "assets" / "clips", "cwd-clip")
    episode_dict["items"][0]["clip"] = "local:cwd-clip"
    ep = load_episode(write_episode(episode_dict))
    monkeypatch.chdir(tmp_path)
    assert [r.status for r in check_clips(ep)] == ["ok"]


def test_chunk_job_clip_input_is_seeked_video(tmp_path: Path) -> None:
    keys = ["intro", "item10"]
    plan = plan_frames(keys, {"intro": 2.0, "item10": 6.0})
    clip = tmp_path / "c.mp4"
    shots = plan_shots(plan, {"intro": [clip], "item10": [tmp_path / "a.png", clip]})
    job = chunk_job(plan, shots, 1)
    # the intro clip's tail continues under item10's first shot, seeked past its own frames
    assert job.inputs[:6] == ["-ss", f"{shots[0][-1].frames / FPS:.6f}", "-stream_loop", "-1",
                              "-i", str(clip)]
    assert job.inputs.count("-stream_loop") == 2
    assert "trim=end_frame=" in job.graph.split(";")[0]
    assert "perspective" not in job.graph.split(";")[0]
    # xfade needs a frame rate on every input: the clip chain ends with fps
    assert job.graph.split(";")[0].split("[")[-2].endswith(f"fps={FPS}")


@needs_ffmpeg
def test_render_video_with_clip_shot(episode_dict: dict[str, Any],
                                     write_episode: Callable[[Any], Path], tmp_path: Path) -> None:
    ep = load_episode(write_episode(episode_dict))
    keys = [s.key for s in ep.segments()]
    durations = {k: 0.5 for k in keys}
    durations[keys[1]] = 3.2  # longer than the 2 s clip: it loops
    still = tmp_path / "still.png"
    Image.new("RGB", (WIDTH, HEIGHT), (30, 30, 40)).save(still)
    clip = _clip(tmp_path / "clips", "loop", seconds=2.0)
    backgrounds = {k: [still] for k in keys}
    backgrounds[keys[1]] = [clip]
    out = render_video(ep, durations, tmp_path / "out", backgrounds=backgrounds)
    probe = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
                            "-show_entries", "stream=width,height,nb_read_frames", "-of", "json",
                            str(out)], capture_output=True, text=True, check=True)
    stream = json.loads(probe.stdout)["streams"][0]
    assert (stream["width"], stream["height"]) == (WIDTH, HEIGHT)
    assert int(stream["nb_read_frames"]) == round(sum(durations.values()) * FPS)
