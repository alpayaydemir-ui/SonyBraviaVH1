"""Music bed synthesis and ducking mix (ffmpeg only, no network)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from omnifacts import music
from omnifacts.episode import load_episode

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None, reason="ffmpeg not installed"
)


def _ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


def _voice(path: Path, *, seconds: float = 4.0, speech: tuple[float, float] = (0.5, 2.5)) -> Path:
    """A 'narration' near -16 LUFS: a tone between ``speech`` seconds, silence
    elsewhere, AAC like the tts tracks."""
    a, b = speech
    _ffmpeg("-f", "lavfi", "-i", f"sine=frequency=1000:sample_rate=48000:duration={seconds}",
            "-af", f"volume=1.5,volume=enable='not(between(t,{a},{b}))':volume=0",
            "-ac", "2", "-c:a", "aac", "-b:a", "128k", str(path))
    return path


def _mean_volume(path: Path, start: float, end: float) -> float:
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
         "-af", f"atrim={start}:{end},volumedetect", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    line = next(ln for ln in proc.stderr.splitlines() if "mean_volume" in ln)
    return float(line.split("mean_volume:")[1].split("dB")[0])


@pytest.fixture(scope="module")
def bed(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return music.make_ambient(6.0, tmp_path_factory.mktemp("m") / "bed.wav", mood="space")


def test_make_ambient_duration_and_format(bed: Path) -> None:
    assert music.count_samples(bed) == 6 * music.SAMPLE_RATE
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=sample_rate,channels",
         "-of", "csv=p=0", str(bed)],
        capture_output=True, text=True, check=True,
    )
    assert proc.stdout.strip() == "48000,2"
    assert -40 < music.measure_loudness(bed) < -10  # audible, not clipping-loud


@pytest.mark.parametrize("mood", music.MOODS)
def test_moods_are_deterministic_and_distinct(mood: Any, tmp_path: Path) -> None:
    g1 = music.ambient_filtergraph(10, mood, seed=1)
    assert g1 == music.ambient_filtergraph(10, mood, seed=1)
    assert g1 != music.ambient_filtergraph(10, mood, seed=2)
    out = music.make_ambient(1.5, tmp_path / "x.flac", mood=mood, seed=3)
    assert music.count_samples(out) == 72_000


def test_bad_arguments(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        music.make_ambient(0, tmp_path / "x.wav")
    with pytest.raises(ValueError):
        music.ambient_filtergraph(5, "jungle")  # type: ignore[arg-type]


def test_mix_is_sample_exact(bed: Path, tmp_path: Path) -> None:
    voice = _voice(tmp_path / "voice.m4a", seconds=9.3)  # longer than the bed: it loops
    n = music.count_samples(voice)
    out = music.mix_music(voice, bed, tmp_path / "mix.m4a")
    assert music.count_samples(out) == n
    wav = music.mix_music(voice, bed, tmp_path / "mix.wav", duck=False)
    assert music.count_samples(wav) == n


def test_mix_ducks_music_under_speech(bed: Path, tmp_path: Path) -> None:
    voice = _voice(tmp_path / "voice.m4a", seconds=6.0, speech=(0.0, 3.0))
    ducked = music.mix_music(voice, bed, tmp_path / "d.wav", music_db=-20)
    flat = music.mix_music(voice, bed, tmp_path / "f.wav", music_db=-20, duck=False)
    # in the pause the music is clearly there, but well below the speech
    pause, speech = _mean_volume(ducked, 4.5, 5.5), _mean_volume(ducked, 1.0, 2.5)
    assert speech - pause > 6
    assert pause > -60
    # ducking = music rises in the pause relative to the un-ducked mix
    assert _mean_volume(ducked, 4.5, 5.5) > _mean_volume(flat, 4.5, 5.5) + 3


def test_mix_keeps_loudness_near_voice(bed: Path, tmp_path: Path) -> None:
    voice = _voice(tmp_path / "voice.m4a", seconds=6.0, speech=(0.0, 5.0))
    out = music.mix_music(voice, bed, tmp_path / "m.wav")
    assert abs(music.measure_loudness(out) - music.measure_loudness(voice)) < 1.0


def test_silent_music_is_rejected(tmp_path: Path) -> None:
    silent = tmp_path / "s.wav"
    _ffmpeg("-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "1", str(silent))
    with pytest.raises(music.MusicError):
        music.mix_music(_voice(tmp_path / "v.m4a"), silent, tmp_path / "o.m4a")


def test_mood_for_episodes(episode_dict: dict[str, Any], write_episode: Any) -> None:
    root = Path(__file__).resolve().parent.parent
    assert music.mood_for(load_episode(root / "episodes" / "ep002")) == "space"
    assert music.mood_for(load_episode(root / "tests" / "fixtures" / "ep001")) == "ocean"
    assert music.mood_for(load_episode(write_episode(episode_dict))) == "neutral"
