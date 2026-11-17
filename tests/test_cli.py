"""CLI tests with fake TTS/visuals/render steps that produce real (short) media files."""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from omnifacts import cli
from omnifacts.cli import Steps, main
from omnifacts.episode import LANGS, Episode

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg/ffprobe not installed",
)

CLIP_SECONDS = 2
SEGMENT_SECONDS = 15.0  # what the fake TTS reports; only used for chapters


@dataclass(frozen=True)
class FakeTracks:
    durations: dict[str, float]
    audio: dict[str, Path]
    srt: dict[str, Path]
    total: float


def _run(*args: str) -> None:
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


def fake_build_tracks(
    episode: Episode, out_dir: Path, *, langs: tuple[str, ...] = LANGS
) -> FakeTracks:
    out_dir.mkdir(parents=True, exist_ok=True)
    audio: dict[str, Path] = {}
    srt: dict[str, Path] = {}
    for i, lang in enumerate(langs):
        a = out_dir / f"audio_{lang}.m4a"
        _run("-f", "lavfi", "-i", f"sine=frequency={300 + 100 * i}:duration={CLIP_SECONDS}",
             "-c:a", "aac", "-b:a", "64k", str(a))
        audio[lang] = a
        s = out_dir / f"subs_{lang}.srt"
        s.write_text(f"1\n00:00:00,000 --> 00:00:01,000\n{episode.intro[lang]}\n",
                     encoding="utf-8")
        srt[lang] = s
    durations = {seg.key: SEGMENT_SECONDS for seg in episode.segments()}
    return FakeTracks(durations, audio, srt, sum(durations.values()))


def fake_render_cards(episode: Episode, out_dir: Path) -> dict[str, Path]:
    cards = {}
    for seg in episode.segments():
        p = out_dir / f"card_{seg.key}.png"
        p.write_bytes(b"png")
        cards[seg.key] = p
    return cards


def fake_render_video(episode: Episode, durations: dict[str, float], out_dir: Path) -> Path:
    assert (out_dir / "card_intro.png").exists()  # cards were rendered into the same dir
    out = out_dir / "video_silent.mp4"
    _run("-f", "lavfi", "-i", f"color=c=navy:s=320x180:r=25:d={CLIP_SECONDS}",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out))
    return out


def fake_make_thumbnail(episode: Episode, out_dir: Path, *, lang: str = "en") -> Path:
    p = out_dir / f"thumbnail_{lang}.png"
    p.write_bytes(b"png")
    return p


FAKE_STEPS = Steps(fake_build_tracks, fake_render_cards, fake_render_video, fake_make_thumbnail)


def probe_audio(path: Path) -> list[dict[str, Any]]:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
         "stream=index,codec_name:stream_tags=language:stream_disposition=default",
         "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    )
    streams: list[dict[str, Any]] = json.loads(proc.stdout)["streams"]
    return streams


def probe_video_codecs(path: Path) -> list[str]:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
         "stream=codec_name", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    )
    return proc.stdout.split()


@pytest.fixture
def ep_dir(episode_dict: dict[str, Any], write_episode: Callable[[Any], Path]) -> Path:
    return write_episode(episode_dict)


def test_build_end_to_end(ep_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    assert main(["build", str(ep_dir), "--out", str(out)], steps=FAKE_STEPS) == 0

    expected = {
        "omnifacts_test001_main.mp4",
        "UPLOAD.md",
        "thumbnail_en.png",
        *(f"omnifacts_test001_{lang}.mp4" for lang in LANGS),
        *(f"audio_{lang}.m4a" for lang in LANGS),
        *(f"subs_{lang}.srt" for lang in LANGS),
        *(f"metadata_{lang}.txt" for lang in LANGS),
    }
    present = {p.name for p in out.iterdir() if p.is_file()}
    assert expected <= present, expected - present
    assert (out / "build" / "video_silent.mp4").exists()

    main_streams = probe_audio(out / "omnifacts_test001_main.mp4")
    assert [s["tags"]["language"] for s in main_streams] == ["eng", "spa", "por", "tur"]
    assert [s["disposition"]["default"] for s in main_streams] == [1, 0, 0, 0]
    assert probe_video_codecs(out / "omnifacts_test001_main.mp4") == ["h264"]

    for lang, code in zip(LANGS, ["eng", "spa", "por", "tur"], strict=True):
        streams = probe_audio(out / f"omnifacts_test001_{lang}.mp4")
        assert len(streams) == 1
        assert streams[0]["tags"]["language"] == code

    meta = (out / "metadata_en.txt").read_text(encoding="utf-8")
    assert "0:00 Intro\n0:15 #10 Headline 10 (en)" in meta
    guide = (out / "UPLOAD.md").read_text(encoding="utf-8")
    assert "`omnifacts_test001_main.mp4`" in guide and "`audio_tr.m4a`" in guide

    stdout = capsys.readouterr().out
    for i, name in enumerate(cli.STEP_NAMES, start=1):
        assert f"[{i}/7] {name}" in stdout


def test_build_no_per_lang_and_subset(ep_dir: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    rc = main(
        ["build", str(ep_dir), "--out", str(out), "--langs", "en,tr", "--no-per-lang"],
        steps=FAKE_STEPS,
    )
    assert rc == 0
    assert not list(out.glob("omnifacts_test001_??.mp4"))
    streams = probe_audio(out / "omnifacts_test001_main.mp4")
    assert [s["tags"]["language"] for s in streams] == ["eng", "tur"]
    assert sorted(p.name for p in out.glob("metadata_*.txt")) == [
        "metadata_en.txt", "metadata_tr.txt"
    ]
    assert "--no-per-lang" in (out / "UPLOAD.md").read_text(encoding="utf-8")


def test_default_out_dir(ep_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(["build", str(ep_dir), "--no-per-lang"], steps=FAKE_STEPS) == 0
    assert (tmp_path / "out" / "test001" / "omnifacts_test001_main.mp4").exists()


def test_failing_step_is_reported(
    ep_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken_video(episode: Episode, durations: dict[str, float], out_dir: Path) -> Path:
        raise RuntimeError("boom")

    steps = Steps(fake_build_tracks, fake_render_cards, broken_video, fake_make_thumbnail)
    rc = main(["build", str(ep_dir), "--out", str(tmp_path / "o")], steps=steps)
    assert rc == 1
    err = capsys.readouterr().err
    assert "step 4/7 (render video)" in err and "boom" in err


def test_bad_episode_is_reported(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rc = main(["build", str(tmp_path / "missing")], steps=FAKE_STEPS)
    assert rc == 1
    assert "step 1/7 (load episode)" in capsys.readouterr().err


def test_mux_error_is_reported(
    ep_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def no_video(episode: Episode, durations: dict[str, float], out_dir: Path) -> Path:
        return out_dir / "does-not-exist.mp4"

    steps = Steps(fake_build_tracks, fake_render_cards, no_video, fake_make_thumbnail)
    rc = main(["build", str(ep_dir), "--out", str(tmp_path / "o")], steps=steps)
    assert rc == 1
    assert "step 6/7 (mux)" in capsys.readouterr().err


def test_missing_modules_are_reported(
    ep_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def missing() -> Steps:
        raise ImportError("No module named 'omnifacts.render'")

    monkeypatch.setattr(cli, "default_steps", missing)
    assert main(["build", str(ep_dir), "--out", str(tmp_path / "o")]) == 1
    assert "omnifacts.render" in capsys.readouterr().err


@pytest.mark.parametrize("langs", ["es,tr", "en,xx"])
def test_bad_langs_rejected(ep_dir: Path, langs: str) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["build", str(ep_dir), "--langs", langs], steps=FAKE_STEPS)
    assert exc.value.code == 2


def test_python_dash_m_help() -> None:
    import sys

    proc = subprocess.run(
        [sys.executable, "-m", "omnifacts", "build", "--help"],
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0
    assert "--no-per-lang" in proc.stdout
