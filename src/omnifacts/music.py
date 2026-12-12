"""Royalty-free background music: synthesized ambient beds and voice ducking.

* :func:`make_ambient` synthesizes a calm pad/drone bed with ffmpeg only
  (``aevalsrc`` sines + slow amplitude LFOs, lowpass, ``aecho``); no external
  audio files, so there is nothing to license.
* :func:`mix_music` lays a music bed (synthesized or a user-supplied
  royalty-free file, looped) under a narration track. The music ducks under
  speech (``sidechaincompress``) and rises a little in pauses. The output has
  exactly as many samples as the narration, so all language tracks stay the
  same length.

Levels: the narration is already loudness-normalized to -16 LUFS by
:mod:`omnifacts.tts`. The music is measured (EBU R128) and set to
``-16 + music_db`` LUFS under speech and ``DUCK_DB`` higher in pauses, so the
mix stays at about -16 LUFS.
"""

from __future__ import annotations

import random
import re
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from omnifacts.episode import Episode

Mood = Literal["space", "ocean", "neutral", "gothic"]
MOODS: tuple[Mood, ...] = ("space", "ocean", "neutral", "gothic")

SAMPLE_RATE = 48_000
CHANNELS = 2
SYNTH_RATE = 16_000  # pads are lowpassed < 2 kHz; synthesize cheaply, upsample after
VOICE_LOUDNESS = -16.0  # LUFS of the narration tracks (see tts.LOUDNESS_TARGET)
DUCK_DB = 8.0  # how much louder the music is in speech pauses than under speech
FADE_IN = 3.0
FADE_OUT = 5.0
AAC_BITRATE = "192k"
SILENCE_LUFS = -69.0  # ebur128 reports -70 LUFS for digital silence
_STDERR_TAIL = 10


class MusicError(RuntimeError):
    """ffmpeg failed or produced unusable audio."""


# --- mood --------------------------------------------------------------------

_MOOD_WORDS: dict[Mood, tuple[str, ...]] = {
    "space": ("space", "planet", "star", "galax", "universe", "cosmo", "nasa", "black hole",
              "astronaut", "moon", "sun", "orbit", "asteroid", "comet", "nebula", "mars",
              "venus", "jupiter", "saturn", "rocket"),
    "ocean": ("ocean", "sea", "marine", "underwater", "deep-sea", "whale", "shark", "coral",
              "reef", "fish", "octopus", "jellyfish", "tide", "wave"),
}


def mood_for(episode: Episode) -> Mood:
    """Pick a mood from the episode topic (then its English tags)."""
    for text in (episode.topic, " ".join(episode.tags.get("en", []))):
        low = text.lower()
        scores = {m: sum(low.count(w) for w in words) for m, words in _MOOD_WORDS.items()}
        best = max(scores, key=lambda m: scores[m])
        if scores[best] > 0:
            return best
    return "neutral"


# --- synthesis -------------------------------------------------------------------


@dataclass(frozen=True)
class _Palette:
    notes: tuple[float, ...]  # Hz; every note is one slowly breathing voice
    shimmer: tuple[float, ...]  # quiet high partials
    lowpass: float  # Hz
    echo: str  # aecho delays|decays
    noise: float  # brown-noise "surf" amplitude (0 = none)


_PALETTES: dict[Mood, _Palette] = {
    # D minor add9 / sus colours, dark and wide
    "space": _Palette(
        notes=(73.42, 110.00, 146.83, 174.61, 220.00, 261.63, 329.63),
        shimmer=(659.26, 880.00, 987.77),
        lowpass=900.0,
        echo="0.8:0.6:180|370|730:0.35|0.25|0.15",
        noise=0.0,
    ),
    # A major 9, a bit brighter, with a slow surf swell
    "ocean": _Palette(
        notes=(110.00, 164.81, 220.00, 277.18, 329.63, 415.30, 493.88),
        shimmer=(659.26, 830.61),
        lowpass=1400.0,
        echo="0.8:0.5:120|260|510:0.3|0.2|0.1",
        noise=0.05,
    ),
    # E minor 7 drone, low and dusty (story videos: gothic / western); chosen explicitly, never auto
    "gothic": _Palette(
        notes=(41.20, 82.41, 123.47, 164.81, 196.00, 246.94, 293.66),
        shimmer=(739.99, 987.77),
        lowpass=650.0,
        echo="0.8:0.6:220|450|900:0.35|0.25|0.15",
        noise=0.035,
    ),
    # C major 7 / add9, warm and neutral
    "neutral": _Palette(
        notes=(65.41, 130.81, 196.00, 246.94, 293.66, 329.63, 392.00),
        shimmer=(587.33, 783.99),
        lowpass=1200.0,
        echo="0.8:0.5:140|300|560:0.3|0.2|0.1",
        noise=0.0,
    ),
}


def _voice_expr(freq: float, amp: float, rng: random.Random) -> str:
    """One breathing pad voice: two detuned triangle-ish sines under a slow LFO.

    LFO periods are random and mutually incommensurate (23-71 s), so the
    texture keeps changing instead of looping audibly.
    """
    period = rng.uniform(23.0, 71.0)
    phase = rng.uniform(0.0, 6.2832)
    detune = 1.0 + rng.uniform(0.0015, 0.004)
    p1, p2 = rng.uniform(0, 6.2832), rng.uniform(0, 6.2832)
    env = f"(0.5+0.5*sin(2*PI*t/{period:.3f}+{phase:.3f}))"
    env = f"{env}*{env}"  # spend more time quiet -> chords fade in and out
    tone = (
        f"sin(2*PI*{freq:.3f}*t+{p1:.3f})"
        f"+sin(2*PI*{freq * detune:.3f}*t+{p2:.3f})"
        f"+0.11*sin(6*PI*{freq:.3f}*t+{p1:.3f})"
    )
    return f"{amp:.4f}*{env}*({tone})"


def _channel_expr(pal: _Palette, rng: random.Random) -> str:
    parts = [_voice_expr(f, 0.11 if f < 200 else 0.08, rng) for f in pal.notes]
    parts += [_voice_expr(f, 0.025, rng) for f in pal.shimmer]
    return "+".join(parts)


def ambient_filtergraph(duration: float, mood: Mood = "neutral", seed: int = 0) -> str:
    """The ``-filter_complex`` graph used by :func:`make_ambient` (output ``[out]``)."""
    if mood not in _PALETTES:
        raise ValueError(f"unknown mood {mood!r} (choose from {', '.join(MOODS)})")
    pal = _PALETTES[mood]
    rng = random.Random(f"{mood}:{seed}")
    left, right = _channel_expr(pal, rng), _channel_expr(pal, rng)
    d = f"{duration:.3f}"
    fade_in = min(FADE_IN, duration / 4)
    fade_out = min(FADE_OUT, duration / 4)
    graph = [
        f"aevalsrc=exprs='{left}|{right}':s={SYNTH_RATE}:d={d}[pad]",
    ]
    src = "[pad]"
    if pal.noise > 0:
        swell = rng.uniform(7.0, 11.0)
        graph.append(
            f"anoisesrc=color=brown:amplitude={pal.noise}:sample_rate={SYNTH_RATE}"
            f":duration={d}:seed={seed},"
            f"volume=eval=frame:volume='0.35+0.65*(0.5+0.5*sin(2*PI*t/{swell:.2f}))',"
            "aformat=channel_layouts=mono,pan=stereo|c0=c0|c1=c0[surf]"
        )
        graph.append("[pad][surf]amix=inputs=2:duration=first:normalize=0[pn]")
        src = "[pn]"
    graph.append(
        f"{src}lowpass=f={pal.lowpass:.0f}:p=2,highpass=f=40,"
        f"aresample={SAMPLE_RATE},aecho={pal.echo},"
        f"afade=t=in:d={fade_in:.3f},afade=t=out:st={duration - fade_out:.3f}:d={fade_out:.3f},"
        f"atrim=end_sample={round(duration * SAMPLE_RATE)},asetpts=N/SR/TB[out]"
    )
    return ";".join(graph)


def make_ambient(
    duration: float, out: Path, *, mood: Mood = "neutral", seed: int = 0
) -> Path:
    """Synthesize a calm ``duration``-second pad bed (48 kHz stereo) to ``out``.

    The format follows ``out``'s suffix (``.wav``, ``.flac``, ``.m4a``).
    Same ``mood`` + ``seed`` -> same audio.
    """
    if duration <= 0:
        raise ValueError(f"duration must be positive, got {duration}")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.stem + ".part" + out.suffix)
    _ffmpeg(
        ["-filter_complex", ambient_filtergraph(duration, mood, seed), "-map", "[out]",
         "-ar", str(SAMPLE_RATE), "-ac", str(CHANNELS), *_codec_args(out), str(tmp)],
        what="synthesizing the music bed",
    )
    tmp.replace(out)
    return out


# --- mixing ----------------------------------------------------------------------


def count_samples(path: Path, sample_rate: int = SAMPLE_RATE) -> int:
    """Number of decoded samples (per channel) of ``path`` at ``sample_rate``."""
    cmd = [_tool("ffmpeg"), "-v", "error", "-i", str(path), "-map", "0:a:0",
           "-ac", "1", "-ar", str(sample_rate), "-f", "s16le", "-"]
    total = 0
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        assert proc.stdout is not None
        while chunk := proc.stdout.read(1 << 20):
            total += len(chunk)
        err = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
    if proc.returncode != 0:
        raise MusicError(f"cannot decode {path}: {_tail(err)}")
    return total // 2


def measure_loudness(path: Path, *, loop_samples: int | None = None) -> float:
    """Integrated loudness (LUFS) of ``path``; with ``loop_samples`` the file is
    looped/trimmed to that many samples first (what the mix will hear)."""
    path = Path(path)
    loop = ["-stream_loop", "-1"] if loop_samples is not None else []
    trim = f"atrim=end_sample={loop_samples}," if loop_samples is not None else ""
    proc = _ffmpeg(
        [*loop, "-i", str(path), "-map", "0:a:0",
         "-af", f"aresample={SAMPLE_RATE},{trim}ebur128=framelog=quiet", "-f", "null", "-"],
        what=f"measuring loudness of {path.name}",
        quiet=False,
    )
    found = re.findall(r"I:\s*(-?\d+(?:\.\d+)?|-inf)\s*LUFS", proc.stderr)
    if not found or found[-1] == "-inf" or float(found[-1]) <= SILENCE_LUFS:
        raise MusicError(f"{path.name}: music is silent or unreadable")
    return float(found[-1])


def mix_filtergraph(n_samples: int, music_gain_db: float, *, duck: bool = True) -> str:
    """Graph for :func:`mix_music`: input 0 = voice, input 1 = looped music."""
    n = n_samples
    dur = n / SAMPLE_RATE
    fade_in = min(FADE_IN, dur / 4)
    fade_out = min(FADE_OUT, dur / 4)
    fmt = f"aresample={SAMPLE_RATE},aformat=sample_fmts=fltp:channel_layouts=stereo"
    exact = f"apad=whole_len={n},atrim=end_sample={n},asetpts=N/SR/TB"
    music = (
        f"[1:a]{fmt},atrim=end_sample={n},asetpts=N/SR/TB,volume={music_gain_db:.2f}dB,"
        f"afade=t=in:d={fade_in:.3f},afade=t=out:st={dur - fade_out:.3f}:d={fade_out:.3f}"
    )
    if not duck:
        return f"[0:a]{fmt},{exact}[v];{music}[m];[v][m]amix=inputs=2:duration=first:" \
               f"normalize=0,{exact}[out]"
    # Heavy compression keyed on the voice, blended with the dry music via
    # ``mix``: the dry share (1 - mix) is the floor, so the music is never
    # ducked by more than DUCK_DB however loud the voice gets.
    mix = 1.0 - 10 ** (-DUCK_DB / 20)
    return (
        f"[0:a]{fmt},{exact},asplit=2[v][sc];{music}[m];"
        f"[m][sc]sidechaincompress=threshold=0.003:ratio=20:attack=40:release=700:"
        f"knee=2:link=maximum:detection=rms:mix={mix:.4f}[md];"
        f"[v][md]amix=inputs=2:duration=first:normalize=0,{exact}[out]"
    )


def mix_music(
    voice: Path,
    music: Path,
    out: Path,
    *,
    music_db: float = -20.0,
    duck: bool = True,
) -> Path:
    """Mix ``music`` (looped as needed) under ``voice`` into ``out`` (AAC .m4a).

    ``music_db`` is the music level under speech relative to the narration
    loudness (-16 LUFS); with ``duck`` the music sits ``DUCK_DB`` higher in
    pauses and is pulled down by the voice. ``out`` decodes to exactly as many
    samples as ``voice`` (for an AAC ``voice`` such as the tts tracks; an
    arbitrary-length ``voice`` is rounded up to a whole 1024-sample AAC frame
    unless ``out`` is ``.wav``/``.flac``).
    """
    voice, music, out = Path(voice), Path(music), Path(out)
    n = count_samples(voice)
    if n == 0:
        raise MusicError(f"{voice.name}: no audio")
    pause_level = VOICE_LOUDNESS + music_db + (DUCK_DB if duck else 0.0)
    gain = pause_level - measure_loudness(music, loop_samples=n)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.stem + ".part" + out.suffix)
    _ffmpeg(
        ["-i", str(voice), "-stream_loop", "-1", "-i", str(music),
         "-filter_complex", mix_filtergraph(n, gain, duck=duck), "-map", "[out]",
         "-ar", str(SAMPLE_RATE), "-ac", str(CHANNELS), *_codec_args(out), str(tmp)],
        what=f"mixing music under {voice.name}",
    )
    tmp.replace(out)
    return out


# --- ffmpeg ----------------------------------------------------------------------


def _tool(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        raise MusicError(f"{name} not found on PATH")
    return path


def _codec_args(out: Path) -> list[str]:
    if out.suffix.lower() in (".m4a", ".mp4", ".aac"):
        return ["-c:a", "aac", "-b:a", AAC_BITRATE, "-movflags", "+faststart"]
    return []  # wav / flac / ...: ffmpeg's default codec for the container


def _tail(text: str) -> str:
    return "\n".join(text.strip().splitlines()[-_STDERR_TAIL:])


def _ffmpeg(args: Sequence[str], *, what: str,
            quiet: bool = True) -> subprocess.CompletedProcess[str]:
    level = ["-loglevel", "error"] if quiet else ["-nostats"]
    cmd = [_tool("ffmpeg"), "-hide_banner", *level, "-y", *args]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise MusicError(f"{what}: ffmpeg exited with {proc.returncode}: {_tail(proc.stderr)}")
    return proc
