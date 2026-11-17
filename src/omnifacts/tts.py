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
import re
import shutil
import subprocess
import textwrap
import wave
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from omnifacts.episode import LANGS, Episode

VOICES: dict[str, str] = {
    "en": "en-US-AndrewNeural",
    "es": "es-MX-JorgeNeural",
    "pt": "pt-BR-AntonioNeural",
    "tr": "tr-TR-AhmetNeural",
}
SEGMENT_GAP: float = 0.6  # silence left after every segment (seconds)

Cue = tuple[float, float, str]  # (start_sec, end_sec, text), relative to file start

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


class Synthesizer(Protocol):
    async def __call__(self, text: str, voice: str, out_mp3: Path) -> list[Cue]: ...


@dataclass(frozen=True)
class Tracks:
    durations: dict[str, float]  # segment key -> seconds, shared by all languages
    audio: dict[str, Path]  # lang -> out_dir/audio_{lang}.m4a
    srt: dict[str, Path]  # lang -> out_dir/subs_{lang}.srt
    total: float  # sum(durations.values())


# --- default synthesizer (edge-tts) ----------------------------------------


async def edge_synthesize(text: str, voice: str, out_mp3: Path) -> list[Cue]:
    """Synthesize ``text`` with edge-tts; cues come from sentence boundaries."""
    import edge_tts

    communicate = edge_tts.Communicate(text, voice, boundary="SentenceBoundary")
    submaker = edge_tts.SubMaker()
    with out_mp3.open("wb") as fh:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                fh.write(chunk.get("data", b""))
            else:
                submaker.feed(chunk)
    return [
        (c.start.total_seconds(), c.end.total_seconds(), c.content) for c in submaker.cues
    ]


# --- public entry point ------------------------------------------------------


def build_tracks(
    episode: Episode,
    out_dir: Path,
    *,
    langs: Sequence[str] = LANGS,
    synth: Synthesizer | None = None,
) -> Tracks:
    """Synthesize all segments for ``langs`` and write audio + SRT per language."""
    langs = list(dict.fromkeys(langs))
    if not langs:
        raise ValueError("langs must not be empty")
    unknown = [lang for lang in langs if lang not in VOICES]
    if unknown:
        raise ValueError(f"unsupported language(s): {', '.join(unknown)}")
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            raise TTSError(f"{tool} not found on PATH")

    out_dir = Path(out_dir)
    work = out_dir / "tts"
    work.mkdir(parents=True, exist_ok=True)
    segments = episode.segments()
    synthesizer: Synthesizer = synth if synth is not None else edge_synthesize

    # 1. synthesize (cached) every segment x language
    jobs = [(seg.key, lang, seg.text[lang]) for seg in segments for lang in langs]
    results = asyncio.run(_synthesize_all(jobs, work, synthesizer))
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


def cache_key(text: str, voice: str) -> str:
    return hashlib.sha256(f"{_CACHE_VERSION}\0{voice}\0{text}".encode()).hexdigest()


async def _synthesize_all(
    jobs: list[tuple[str, str, str]], work: Path, synth: Synthesizer
) -> list[tuple[Path, list[Cue]]]:
    sem = asyncio.Semaphore(CONCURRENCY)

    async def one(key: str, lang: str, text: str) -> tuple[Path, list[Cue]]:
        async with sem:
            return await _synthesize_cached(text, VOICES[lang], work, f"{key}/{lang}", synth)

    return list(await asyncio.gather(*(one(*job) for job in jobs)))


async def _synthesize_cached(
    text: str, voice: str, work: Path, label: str, synth: Synthesizer
) -> tuple[Path, list[Cue]]:
    stem = f"{voice}-{cache_key(text, voice)[:20]}"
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
        json.dumps({"voice": voice, "text": text, "cues": cues}, ensure_ascii=False),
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


def _encode_loudnorm(wav: Path, out: Path, n_samples: int) -> None:
    """Two-pass EBU R128 loudnorm, encode AAC 48 kHz stereo .m4a.

    The output is forced to exactly ``n_samples``: loudnorm (dynamic mode) can
    otherwise change the stream length by tens of milliseconds.
    """
    base = f"loudnorm=I={LOUDNESS_TARGET}:TP={TRUE_PEAK}:LRA=11"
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
