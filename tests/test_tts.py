"""Tests for omnifacts.tts. A fake synthesizer (ffmpeg sine) keeps them offline."""

from __future__ import annotations

import asyncio
import json
import re
import subprocess
from pathlib import Path
import pytest
from conftest import make_episode_dict

from omnifacts import tts
from omnifacts.episode import LANGS, Episode, load_episode
from omnifacts.tts import Cue, Tracks, build_tracks, format_srt, split_cues, split_text

SRT_TIME = r"(\d{2}):(\d{2}):(\d{2}),(\d{3})"
SRT_BLOCK = re.compile(rf"^(\d+)\n{SRT_TIME} --> {SRT_TIME}\n(.+)$")

# per-language speech length factor so languages differ per segment
_LANG_FACTOR = {"en": 1.0, "es": 1.15, "pt": 1.1, "tr": 0.95}


class FakeSynth:
    """Writes a sine mp3 whose length depends on text and voice."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    async def __call__(self, text: str, voice: str, out_mp3: Path) -> list[Cue]:
        self.calls.append((text, voice))
        lang = next(k for k, v in tts.VOICES.items() if v == voice)
        dur = round(0.3 + 0.02 * len(text) * _LANG_FACTOR[lang], 3)
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg", "-v", "error", "-y", "-f", "lavfi",
            "-i", f"sine=frequency=440:sample_rate=24000:duration={dur}",
            "-c:a", "libmp3lame", "-b:a", "48k", str(out_mp3),
        )
        assert await proc.wait() == 0
        return [(0.05, dur - 0.05, text)]


def _probe(path: Path) -> float:
    return tts.probe_duration(path)


def _parse_srt(text: str) -> list[tuple[int, float, float, str]]:
    out = []
    for block in text.strip().split("\n\n"):
        m = SRT_BLOCK.match(block)
        assert m, f"invalid SRT block: {block!r}"
        g = m.groups()
        start = int(g[1]) * 3600 + int(g[2]) * 60 + int(g[3]) + int(g[4]) / 1000
        end = int(g[5]) * 3600 + int(g[6]) * 60 + int(g[7]) + int(g[8]) / 1000
        out.append((int(g[0]), start, end, g[9]))
    return out


def _make_episode(folder: Path) -> Episode:
    data = make_episode_dict()
    # make texts long enough that subtitles must be split
    data["items"][0]["text"] = {
        lang: f"This is a rather long narrated sentence for {lang}, with a clause, "
        "and it keeps going for a while so that wrapping is needed." for lang in LANGS
    }
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "episode.json").write_text(json.dumps(data), encoding="utf-8")
    return load_episode(folder)


@pytest.fixture(scope="module")
def module_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("tts")


@pytest.fixture(scope="module")
def episode(module_dir: Path) -> Episode:
    return _make_episode(module_dir / "ep")


@pytest.fixture(scope="module")
def built(episode: Episode, module_dir: Path) -> tuple[Tracks, FakeSynth]:
    synth = FakeSynth()
    return build_tracks(episode, module_dir / "out", synth=synth), synth


def test_tracks_same_length_and_total(built: tuple[Tracks, FakeSynth], episode: Episode) -> None:
    tracks, _ = built
    assert list(tracks.durations) == [s.key for s in episode.segments()]
    assert tracks.total == pytest.approx(sum(tracks.durations.values()))
    assert set(tracks.audio) == set(LANGS) == set(tracks.srt)
    lengths = [_probe(tracks.audio[lang]) for lang in LANGS]
    assert max(lengths) - min(lengths) <= 0.05
    for length in lengths:
        assert abs(length - tracks.total) <= 0.05
    for lang in LANGS:
        assert tracks.audio[lang].name == f"audio_{lang}.m4a"
        assert tracks.srt[lang].name == f"subs_{lang}.srt"


def test_audio_format(built: tuple[Tracks, FakeSynth]) -> None:
    tracks, _ = built
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0",
         "-show_entries", "stream=codec_name,sample_rate,channels",
         "-of", "default=noprint_wrappers=1", str(tracks.audio["en"])],
        capture_output=True, text=True, check=True,
    ).stdout
    assert "codec_name=aac" in out
    assert "sample_rate=48000" in out
    assert "channels=2" in out


def test_segment_duration_is_longest_plus_gap(
    built: tuple[Tracks, FakeSynth], module_dir: Path, episode: Episode
) -> None:
    tracks, _ = built
    work = module_dir / "out" / "tts"
    for seg in episode.segments():
        longest = max(
            _probe(next(work.glob(f"{tts.VOICES[lang]}-{tts.cache_key(seg.text[lang], tts.VOICES[lang])[:20]}.mp3")))
            for lang in LANGS
        )
        assert tracks.durations[seg.key] == pytest.approx(longest + tts.SEGMENT_GAP, abs=1e-3)


def test_srt_valid(built: tuple[Tracks, FakeSynth], episode: Episode) -> None:
    tracks, _ = built
    for lang in LANGS:
        cues = _parse_srt(tracks.srt[lang].read_text(encoding="utf-8"))
        assert [c[0] for c in cues] == list(range(1, len(cues) + 1))
        prev_end = 0.0
        for _, start, end, text in cues:
            assert start >= prev_end
            assert end > start
            assert len(text) <= tts.SUB_MAX_CHARS
            prev_end = end
        assert prev_end <= tracks.total
        assert len(cues) > len(episode.segments())  # long text was split
    # first cue of each segment starts at that segment's offset
    en = _parse_srt(tracks.srt["en"].read_text(encoding="utf-8"))
    assert en[0][1] == pytest.approx(0.05, abs=2e-3)
    intro = tracks.durations["intro"]
    assert any(abs(c[1] - (intro + 0.05)) < 2e-3 for c in en)


def test_cache_reuses_mp3(episode: Episode, tmp_path: Path) -> None:
    out = tmp_path / "out"
    first = FakeSynth()
    t1 = build_tracks(episode, out, synth=first)
    assert len(first.calls) == len(episode.segments()) * len(LANGS)
    second = FakeSynth()
    t2 = build_tracks(episode, out, synth=second)
    assert second.calls == []
    assert t1.durations == t2.durations


def test_langs_subset(episode: Episode, tmp_path: Path) -> None:
    synth = FakeSynth()
    tracks = build_tracks(episode, tmp_path / "out", langs=["en", "tr"], synth=synth)
    assert set(tracks.audio) == {"en", "tr"} == set(tracks.srt)
    assert not (tmp_path / "out" / "audio_es.m4a").exists()
    assert {v for _, v in synth.calls} == {tts.VOICES["en"], tts.VOICES["tr"]}
    assert list(tracks.durations) == [s.key for s in episode.segments()]


def test_unknown_lang(episode: Episode, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="xx"):
        build_tracks(episode, tmp_path, langs=["xx"], synth=FakeSynth())


def test_retry_then_success(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tts, "RETRY_DELAY", 0.0)
    fake = FakeSynth()
    failures = {"left": 2}

    async def flaky(text: str, voice: str, out_mp3: Path) -> list[Cue]:
        if failures["left"]:
            failures["left"] -= 1
            raise ConnectionError("boom")
        return await fake(text, voice, out_mp3)

    mp3, cues = asyncio.run(
        tts._synthesize_cached("Hello there", tts.VOICES["en"], tmp_path, "intro/en", flaky)
    )
    assert mp3.is_file() and cues
    assert len(fake.calls) == 1


def test_retry_gives_up(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tts, "RETRY_DELAY", 0.0)
    attempts = []

    async def broken(text: str, voice: str, out_mp3: Path) -> list[Cue]:
        attempts.append(1)
        raise ConnectionError("network down")

    with pytest.raises(tts.TTSError, match=r"intro/en.*4 attempts.*network down"):
        asyncio.run(
            tts._synthesize_cached("Hello", tts.VOICES["en"], tmp_path, "intro/en", broken)
        )
    assert len(attempts) == tts.RETRIES + 1
    assert not list(tmp_path.glob("*.mp3"))


def test_split_text() -> None:
    assert split_text("Short one.") == ["Short one."]
    text = ("The Pacific Ocean is huge, deep and old, "
            "and it holds more than half of the planet's free water.")
    lines = split_text(text)
    assert all(len(line) <= 42 for line in lines)
    assert " ".join(lines) == text
    assert lines[0].endswith(",")


def test_split_cues_timing() -> None:
    cues = split_cues([(1.0, 5.0, "word " * 30)])
    assert len(cues) > 1
    assert cues[0][0] == 1.0
    assert cues[-1][1] == pytest.approx(5.0)
    for a, b in zip(cues, cues[1:]):
        assert a[1] == pytest.approx(b[0])


def test_format_srt() -> None:
    srt = format_srt([(0.0, 1.5, "a"), (1.2, 3661.0005, "b"), (4000, 4000, "empty")])
    assert srt == "1\n00:00:00,000 --> 00:00:01,500\na\n\n2\n00:00:01,500 --> 01:01:01,000\nb\n"


@pytest.mark.network
def test_edge_tts_smoke(tmp_path: Path) -> None:
    out = tmp_path / "smoke.mp3"
    cues = asyncio.run(tts.edge_synthesize("Hello! This is a test.", tts.VOICES["en"], out))
    assert out.stat().st_size > 1000
    assert cues and cues[0][1] > cues[0][0]
    assert _probe(out) > 0.5


def test_single_language(episode: Episode, tmp_path: Path) -> None:
    synth = FakeSynth()
    tracks = build_tracks(episode, tmp_path / "out", langs=["en"], synth=synth)
    assert set(tracks.audio) == {"en"}
    assert abs(_probe(tracks.audio["en"]) - tracks.total) <= 0.05
    work = tmp_path / "out" / "tts"
    for seg in episode.segments():
        mp3 = next(work.glob(f"*-{tts.cache_key(seg.text['en'], tts.VOICES['en'])[:20]}.mp3"))
        assert tracks.durations[seg.key] == pytest.approx(_probe(mp3) + tts.SEGMENT_GAP, abs=1e-3)


def test_memory_capped_argv() -> None:
    cmd = tts.memory_capped_argv(["python", "-m", "x"], "3G", "100M")
    assert cmd[:3] == ["systemd-run", "--user", "--scope"]
    assert "MemoryMax=3G" in cmd and "MemorySwapMax=100M" in cmd
    assert cmd[-4:] == ["--", "python", "-m", "x"]


def test_reexec_skipped_when_already_capped(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_exec(*args: object) -> None:
        raise AssertionError("must not exec")

    monkeypatch.setattr("os.execvp", no_exec)
    monkeypatch.setenv("OMNIFACTS_MEMCAP", "3500M")
    tts.reexec_with_memory_cap(["python"])
    monkeypatch.delenv("OMNIFACTS_MEMCAP")
    monkeypatch.setattr(tts, "cgroup_memory_max", lambda: 3_500_000_000)
    tts.reexec_with_memory_cap(["python"])
    monkeypatch.setattr(tts, "cgroup_memory_max", lambda: None)
    monkeypatch.setattr("shutil.which", lambda name: None)
    tts.reexec_with_memory_cap(["python"])  # no systemd-run: warn, keep going
