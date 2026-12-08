"""Voice-over: synthesize every segment in every language and build
length-matched audio tracks plus SRT subtitles.

All languages share one video, so each segment gets a common duration
(the longest language + ``SEGMENT_GAP``); every language's segment audio is
padded with silence to that duration.  The resulting ``audio_{lang}.m4a``
files therefore have the same length and stay in sync with the visuals.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import textwrap
import wave
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from omnifacts.episode import LANGS, Episode
from omnifacts.voices import (
    Cue,
    PermanentVoiceError,
    Synthesizer,
    VoiceConfig,
    edge_synthesize,
    make_synthesizer,
    resolve_voices,
)

__all__ = [
    "Cue", "Synthesizer", "Tracks", "TTSError", "VoiceConfig", "VOICES",
    "build_tracks", "cache_key", "edge_synthesize", "format_srt", "split_cues",
    "split_text", "probe_duration", "memory_capped_argv", "reexec_with_memory_cap",
]

# legacy voice ids, passed to a custom ``synth`` given to build_tracks();
# the default narrators live in omnifacts.voices.DEFAULT_VOICES
VOICES: dict[str, str] = {
    "en": "en-US-AndrewNeural",
    "es": "es-MX-JorgeNeural",
    "pt": "pt-BR-AntonioNeural",
    "tr": "tr-TR-AhmetNeural",
}
SEGMENT_GAP: float = 0.6  # silence left after every segment (seconds)

SAMPLE_RATE = 48_000
CHANNELS = 2
SUB_MAX_CHARS = 42  # max characters per subtitle line
LOUDNESS_TARGET = -16.0  # LUFS
TRUE_PEAK = -1.5  # dBTP
AAC_BITRATE = "192k"
RETRIES = 3  # extra attempts after a failed synthesis
RETRY_DELAY = 2.0  # seconds, doubled after each failure
CONCURRENCY = 4  # parallel synthesis requests
_CACHE_VERSION = "1"


class TTSError(RuntimeError):
    """Raised when synthesis or audio processing fails."""


@dataclass(frozen=True)
class Tracks:
    durations: dict[str, float]  # segment key -> seconds, shared by all languages
    audio: dict[str, Path]  # lang -> out_dir/audio_{lang}.m4a
    srt: dict[str, Path]  # lang -> out_dir/subs_{lang}.srt
    total: float  # sum(durations.values())


# --- public entry point ------------------------------------------------------


def build_tracks(
    episode: Episode,
    out_dir: Path,
    *,
    langs: Sequence[str] = LANGS,
    synth: Synthesizer | None = None,
    voices: Mapping[str, VoiceConfig] | None = None,
) -> Tracks:
    """Synthesize all segments for ``langs`` and write audio + SRT per language.

    Narrators come from ``voices`` (merged over ``voices.DEFAULT_VOICES``).
    A custom ``synth`` replaces the engine: it is called with the configured
    voice id, or with the legacy ``VOICES`` id when ``voices`` is not given.
    """
    langs = list(dict.fromkeys(langs))
    if not langs:
        raise ValueError("langs must not be empty")
    if synth is not None and voices is None:
        unknown = [lang for lang in langs if lang not in VOICES]
        if unknown:
            raise ValueError(f"unsupported language(s): {', '.join(unknown)}")
        plan = {lang: _Voice(VOICES[lang], "", synth) for lang in langs}
    else:
        configs = resolve_voices(voices, langs, episode.id)
        plan = {
            lang: _Voice(
                cfg.voice,
                cfg.cache_id(),
                synth if synth is not None else make_synthesizer(cfg, lang),
            )
            for lang, cfg in configs.items()
        }
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            raise TTSError(f"{tool} not found on PATH")

    out_dir = Path(out_dir)
    work = out_dir / "tts"
    work.mkdir(parents=True, exist_ok=True)
    segments = episode.segments()

    # 1. synthesize (cached) every segment x language
    jobs = [(seg.key, lang, seg.text[lang]) for seg in segments for lang in langs]
    results = asyncio.run(_synthesize_all(jobs, work, plan))
    clips: dict[tuple[str, str], tuple[Path, list[Cue]]] = {
        (key, lang): res for (key, lang, _), res in zip(jobs, results, strict=True)
    }

    # 2. measure; common segment length in whole samples (no drift)
    with ThreadPoolExecutor(max_workers=8) as pool:
        measured = list(pool.map(probe_duration, [mp3 for mp3, _ in clips.values()]))
    speech = dict(zip(clips, measured, strict=True))
    samples: dict[str, int] = {}
    for seg in segments:
        longest = max(speech[(seg.key, lang)] for lang in langs)
        samples[seg.key] = round((longest + SEGMENT_GAP) * SAMPLE_RATE)
    durations = {key: n / SAMPLE_RATE for key, n in samples.items()}
    total = sum(samples.values()) / SAMPLE_RATE

    # 3. per language (in parallel): padded PCM -> loudnorm AAC, cues -> SRT
    audio = {lang: out_dir / f"audio_{lang}.m4a" for lang in langs}
    srt = {lang: out_dir / f"subs_{lang}.srt" for lang in langs}

    def build_lang(lang: str) -> None:
        wav = work / f"concat_{lang}.wav"
        cues: list[Cue] = []
        offset = 0
        with wave.open(str(wav), "wb") as wf:
            wf.setnchannels(CHANNELS)
            wf.setsampwidth(2)
            wf.setframerate(SAMPLE_RATE)
            for seg in segments:
                mp3, seg_cues = clips[(seg.key, lang)]
                n = samples[seg.key]
                wf.writeframes(_decode_padded(mp3, n))
                start = offset / SAMPLE_RATE
                end = (offset + n) / SAMPLE_RATE
                for c0, c1, text in split_cues(seg_cues):
                    a = min(start + c0, end)
                    b = min(start + c1, end)
                    if b > a:
                        cues.append((a, b, text))
                offset += n
        srt[lang].write_text(format_srt(cues), encoding="utf-8")
        _encode_loudnorm(wav, audio[lang], offset)

    with ThreadPoolExecutor(max_workers=len(langs)) as pool:
        list(pool.map(build_lang, langs))

    return Tracks(durations=durations, audio=audio, srt=srt, total=total)


# --- synthesis with cache + retry -------------------------------------------

# exception types that no retry can fix (a programming or installation error)
PERMANENT_ERRORS: tuple[type[BaseException], ...] = (
    PermanentVoiceError, ImportError, TypeError, AttributeError, NameError,
    NotImplementedError,
)


def is_permanent(exc: BaseException) -> bool:
    """True if retrying ``exc`` is pointless (only network-ish failures are retried)."""
    return isinstance(exc, PERMANENT_ERRORS)



@dataclass(frozen=True)
class _Voice:
    voice: str  # id passed to the synthesizer
    engine_id: str  # VoiceConfig.cache_id(); "" for a legacy custom synth
    synth: Synthesizer


def cache_key(text: str, voice: str, engine_id: str = "") -> str:
    """Hash of everything that determines a clip: text, voice and engine settings.

    ``engine_id`` is :meth:`VoiceConfig.cache_id` (engine, voice, speed, ...).
    """
    extra = f"\0{engine_id}" if engine_id else ""
    return hashlib.sha256(f"{_CACHE_VERSION}\0{voice}\0{text}{extra}".encode()).hexdigest()


def _cache_stem(text: str, voice: str, engine_id: str = "") -> str:
    prefix = f"{engine_id.split('|', 1)[0]}-" if engine_id else ""
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", voice)
    return f"{prefix}{safe}-{cache_key(text, voice, engine_id)[:20]}"


async def _synthesize_all(
    jobs: list[tuple[str, str, str]], work: Path, plan: Mapping[str, _Voice]
) -> list[tuple[Path, list[Cue]]]:
    sem = asyncio.Semaphore(CONCURRENCY)

    async def one(key: str, lang: str, text: str) -> tuple[Path, list[Cue]]:
        v = plan[lang]
        async with sem:
            return await _synthesize_cached(
                text, v.voice, work, f"{key}/{lang}", v.synth, engine_id=v.engine_id
            )

    return list(await asyncio.gather(*(one(*job) for job in jobs)))


async def _synthesize_cached(
    text: str,
    voice: str,
    work: Path,
    label: str,
    synth: Synthesizer,
    *,
    engine_id: str = "",
) -> tuple[Path, list[Cue]]:
    stem = _cache_stem(text, voice, engine_id)
    mp3 = work / f"{stem}.mp3"
    meta = work / f"{stem}.json"
    if mp3.is_file() and mp3.stat().st_size > 0 and meta.is_file():
        try:
            raw = json.loads(meta.read_text(encoding="utf-8"))
            return mp3, [(float(a), float(b), str(t)) for a, b, t in raw["cues"]]
        except (ValueError, KeyError, TypeError):
            pass  # corrupt metadata: regenerate

    tmp = work / f"{stem}.part.mp3"
    delay = RETRY_DELAY
    last: BaseException | None = None
    for attempt in range(RETRIES + 1):
        try:
            cues = await synth(text, voice, tmp)
            if not tmp.is_file() or tmp.stat().st_size == 0:
                raise TTSError("synthesizer produced no audio")
            break
        except Exception as exc:  # network errors, service hiccups, ...
            last = exc
            tmp.unlink(missing_ok=True)
            if is_permanent(exc):  # retrying a broken install only wastes time
                raise TTSError(
                    f"speech synthesis failed for {label} (voice {voice}): "
                    f"{type(exc).__name__}: {exc}"
                ) from exc
            if attempt < RETRIES:
                await asyncio.sleep(delay)
                delay *= 2
    else:
        raise TTSError(
            f"speech synthesis failed for {label} (voice {voice}) after "
            f"{RETRIES + 1} attempts: {type(last).__name__}: {last}. "
            "Check the internet connection and try again."
        ) from last

    tmp.replace(mp3)
    meta.write_text(
        json.dumps(
            {"voice": voice, "engine": engine_id, "text": text, "cues": cues},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return mp3, list(cues)


# --- subtitles ---------------------------------------------------------------


def split_text(text: str, max_chars: int = SUB_MAX_CHARS) -> list[str]:
    """Split ``text`` into readable lines of at most ``max_chars``.

    Prefers clause boundaries (``, ; :``), then balanced word wrapping.
    """
    text = " ".join(text.split())
    if len(text) <= max_chars:
        return [text] if text else []
    lines: list[str] = []
    cur = ""
    for clause in re.split(r"(?<=[,;:])\s+", text):
        if len(clause) > max_chars:
            if cur:
                lines.append(cur)
                cur = ""
            lines.extend(_balanced_wrap(clause, max_chars))
        elif not cur:
            cur = clause
        elif len(cur) + 1 + len(clause) <= max_chars:
            cur = f"{cur} {clause}"
        else:
            lines.append(cur)
            cur = clause
    if cur:
        lines.append(cur)
    return lines


def _balanced_wrap(text: str, max_chars: int) -> list[str]:
    n = math.ceil(len(text) / max_chars)
    for width in range(math.ceil(len(text) / n), max_chars + 1):
        lines = textwrap.wrap(text, width, break_long_words=False)
        if len(lines) <= n and all(len(line) <= max_chars for line in lines):
            return lines
    return textwrap.wrap(text, max_chars)


def split_cues(cues: Sequence[Cue], max_chars: int = SUB_MAX_CHARS) -> list[Cue]:
    """Split long cues into one-line cues; time is shared by character count."""
    out: list[Cue] = []
    for start, end, text in cues:
        lines = split_text(text, max_chars)
        if not lines:
            continue
        weights = [len(line) + 1 for line in lines]
        span = max(end - start, 0.0)
        t = start
        for line, w in zip(lines, weights, strict=True):
            step = span * w / sum(weights)
            out.append((t, t + step, line))
            t += step
    return out


def _srt_time(sec: float) -> str:
    ms = max(round(sec * 1000), 0)
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def format_srt(cues: Sequence[Cue]) -> str:
    """Render cues as SRT; times are made non-overlapping and increasing."""
    blocks: list[str] = []
    prev_end = 0
    for start, end, text in sorted(cues, key=lambda c: c[0]):
        a = max(round(start * 1000), prev_end)
        b = round(end * 1000)
        if b <= a or not text.strip():
            continue
        blocks.append(
            f"{len(blocks) + 1}\n{_srt_time(a / 1000)} --> {_srt_time(b / 1000)}\n{text.strip()}\n"
        )
        prev_end = b
    return "\n".join(blocks)


# --- ffmpeg helpers ------------------------------------------------------------


def _run(cmd: list[str]) -> subprocess.CompletedProcess[bytes]:
    proc = subprocess.run(cmd, capture_output=True, check=False)
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace").strip().splitlines()[-5:]
        raise TTSError(f"{cmd[0]} failed ({proc.returncode}): " + " | ".join(err))
    return proc


def probe_duration(path: Path) -> float:
    """Duration of a media file in seconds, via ffprobe."""
    proc = _run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ]
    )
    try:
        return float(proc.stdout.decode().strip())
    except ValueError as exc:
        raise TTSError(f"ffprobe: cannot read duration of {path}") from exc


def _decode_padded(mp3: Path, n_samples: int) -> bytes:
    """Decode to s16le 48 kHz stereo, padded with silence / trimmed to n_samples."""
    proc = _run(
        [
            "ffmpeg", "-v", "error", "-i", str(mp3), "-vn",
            "-ar", str(SAMPLE_RATE), "-ac", str(CHANNELS), "-f", "s16le", "-",
        ]
    )
    frame = 2 * CHANNELS
    pcm = proc.stdout[: n_samples * frame]
    return pcm + b"\0" * (n_samples * frame - len(pcm))


def _encode_loudnorm(wav: Path, out: Path, n_samples: int, *,
                     target: float = LOUDNESS_TARGET, true_peak: float = TRUE_PEAK) -> None:
    """Two-pass EBU R128 loudnorm, encode AAC 48 kHz stereo .m4a.

    The output is forced to exactly ``n_samples``: loudnorm (dynamic mode) can
    otherwise change the stream length by tens of milliseconds.
    """
    base = f"loudnorm=I={target}:TP={true_peak}:LRA=11"
    probe = _run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(wav),
         "-af", f"{base}:print_format=json", "-f", "null", "-"]
    )
    stderr = probe.stderr.decode("utf-8", "replace")
    match = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", stderr)
    flt = base
    if match:
        m = json.loads(match.group(0))
        values = [m.get(k, "") for k in ("input_i", "input_tp", "input_lra", "input_thresh")]
        # silence-only input reports -inf; fall back to single-pass then
        if all(v and "inf" not in v for v in values):
            flt = (
                f"{base}:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
                f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}"
                f":offset={m['target_offset']}:linear=true"
            )
    flt += (
        f",aresample={SAMPLE_RATE},apad=whole_len={n_samples}"
        f",atrim=end_sample={n_samples},asetpts=N/SR/TB"
    )
    tmp = out.with_name(out.stem + ".part.m4a")
    _run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-af", flt,
         "-ar", str(SAMPLE_RATE), "-ac", str(CHANNELS),
         "-c:a", "aac", "-b:a", AAC_BITRATE, "-movflags", "+faststart", str(tmp)]
    )
    tmp.replace(out)


# --- memory cap + standalone runner ------------------------------------------------

MEMORY_MAX = "3500M"  # cgroup cap for chatterbox (weights are mmap-ed, ~3.2 GB)
MEMORY_SWAP_MAX = "500M"
_MEMCAP_ENV = "OMNIFACTS_MEMCAP"


def cgroup_memory_max() -> int | None:
    """Memory limit (bytes) of this process's cgroup v2, or None if unlimited."""
    try:
        line = next(
            ln for ln in Path("/proc/self/cgroup").read_text().splitlines()
            if ln.startswith("0::")
        )
        value = (Path("/sys/fs/cgroup") / line[3:].lstrip("/") / "memory.max").read_text()
    except (OSError, StopIteration):
        return None
    value = value.strip()
    return None if value == "max" else int(value)


def memory_capped_argv(
    argv: Sequence[str], memory_max: str = MEMORY_MAX, swap_max: str = MEMORY_SWAP_MAX
) -> list[str]:
    """``argv`` wrapped in a transient systemd user scope with a memory cap.

    The kernel then kills only this process (not the desktop) if chatterbox
    outgrows ``memory_max``; no root needed.
    """
    return [
        "systemd-run", "--user", "--scope", "--quiet", "--collect",
        "-p", f"MemoryMax={memory_max}", "-p", f"MemorySwapMax={swap_max}",
        "--", *argv,
    ]


def reexec_with_memory_cap(
    argv: Sequence[str], memory_max: str = MEMORY_MAX, swap_max: str = MEMORY_SWAP_MAX
) -> None:
    """Re-run ``argv`` (a full command line) under :func:`memory_capped_argv`.

    Does nothing if this process already runs capped (re-exec marker or a
    cgroup ``memory.max``) or ``systemd-run`` is missing (then it only warns).
    Otherwise it never returns: the process image is replaced.
    """
    if os.environ.get(_MEMCAP_ENV) or cgroup_memory_max() is not None:
        return
    if shutil.which("systemd-run") is None:
        print("warning: systemd-run not found, running without a memory cap", file=sys.stderr)
        return
    os.environ[_MEMCAP_ENV] = memory_max
    cmd = memory_capped_argv(argv, memory_max, swap_max)
    os.execvp(cmd[0], cmd)


def main(argv: Sequence[str] | None = None) -> int:
    """``python -m omnifacts.tts EPISODE_DIR OUT_DIR``: narration only.

    Runs itself in a memory-capped systemd scope unless ``--no-mem-cap``.
    """
    import argparse
    import logging
    import time

    from omnifacts.episode import load_episode

    parser = argparse.ArgumentParser(prog="python -m omnifacts.tts")
    parser.add_argument("episode_dir", type=Path)
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--langs", default="en", help="comma-separated (default: en)")
    parser.add_argument("--mem", default=MEMORY_MAX, help=f"memory cap (default {MEMORY_MAX})")
    parser.add_argument("--no-mem-cap", action="store_true")
    args = parser.parse_args(argv)
    if not args.no_mem_cap:
        reexec_with_memory_cap(
            [sys.executable, "-m", "omnifacts.tts", *(sys.argv[1:] if argv is None else argv)],
            args.mem,
        )
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    t0 = time.monotonic()
    langs = [x.strip() for x in args.langs.split(",") if x.strip()]
    tracks = build_tracks(load_episode(args.episode_dir), args.out_dir, langs=langs)
    print(f"{tracks.total:.1f} s of narration in {time.monotonic() - t0:.0f} s")
    for lang, path in tracks.audio.items():
        print(f"{lang}: {path}  {tracks.srt[lang]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
