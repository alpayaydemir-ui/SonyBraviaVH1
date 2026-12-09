"""Selectable speech engines for the voice-over.

Every engine implements the ``Synthesizer`` protocol used by
:mod:`omnifacts.tts`: ``async (text, voice, out_mp3) -> list[Cue]``.

* ``edge``       – Microsoft Edge online voices (edge-tts); fallback only.
* ``kokoro``     – Kokoro-82M, local, Apache-2.0 (en / es / pt).
* ``chatterbox`` – Chatterbox Multilingual, local, MIT, zero-shot voice
  cloning from ``reference_wav``.  Heavy; install with ``pip install
  'omnifacts[clone]'``.  Imported lazily.  This is the default English
  narrator: a clone of the processed reference clip
  ``assets/voice/narrator_ref.wav`` (see :func:`prepare_reference`), with a
  light voice-polish filter (:data:`CHATTERBOX_POSTFX`) on its output.

Local engines have no word timing.  How they cut the script is their
:class:`Phrasing`:

* ``SENTENCE_PHRASING`` (kokoro): every sentence is rendered alone and the
  pieces are joined with an even :data:`SENTENCE_PAUSE`.
* ``PARAGRAPH_PHRASING`` (chatterbox default): 2-3 sentences (<= 220 chars)
  are rendered in one call, so the model carries intonation across sentence
  borders instead of restarting its prosody for every sentence.  The chunk's
  audio is cut back into sentences (see :func:`split_chunk`), and the pauses
  between sentences follow the punctuation with a small seeded jitter (see
  :func:`pause_bounds`).  A chunk that looks truncated or hallucinated is
  re-rendered sentence by sentence.

Every sentence still becomes one cue.  Rendered chunks are cached (key: text
+ language + every engine setting + reference hash + phrasing), so editing
one sentence of a script only re-renders its chunk.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import random
import re
import subprocess
import textwrap
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Protocol

import numpy as np
from numpy.typing import NDArray

Cue = tuple[float, float, str]  # (start_sec, end_sec, text), relative to file start

ENGINES: tuple[str, ...] = ("edge", "kokoro", "chatterbox")
SENTENCE_PAUSE: float = 0.3  # silence between sentences of local engines (s)
MP3_BITRATE = "160k"

log = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
# processed narrator clip (not in git); build it with prepare_reference()
# (``$OMNIFACTS_NARRATOR_REF`` overrides it, e.g. the Modal volume copy)
NARRATOR_REF = Path(
    os.environ.get("OMNIFACTS_NARRATOR_REF")
    or PROJECT_ROOT / "assets" / "voice" / "narrator_ref.wav"
)
# the raw recording it is made from
NARRATOR_SOURCE = Path.home() / "Masaüstü" / "BelgeselSesi.wav"
FALLBACK_HINT = "--voice en=edge:en-US-AndrewMultilingualNeural"

# Voice polish for cloned speech (ffmpeg -af): remove rumble, a little
# presence around 3 kHz, tame sibilants, gentle 2.5:1 compression, then a
# limiter against inter-sample clipping.  Loudness is normalized later in tts.
CHATTERBOX_POSTFX = (
    "highpass=f=80:poles=2,"
    "equalizer=f=3000:t=q:w=1.2:g=2.5,"
    "deesser=i=0.35:m=0.5:f=0.5:s=o,"
    "acompressor=threshold=0.125:ratio=2.5:attack=10:release=180:knee=4:makeup=1.5,"
    "alimiter=limit=0.95:level=false"
)
_POSTFX_VERSION = "1"  # bump when CHATTERBOX_POSTFX changes (cache key)
_SENTENCE_CACHE_VERSION = "2"  # 2: raw (untrimmed) chunk PCM


class Synthesizer(Protocol):
    async def __call__(self, text: str, voice: str, out_mp3: Path) -> list[Cue]: ...


class VoiceError(RuntimeError):
    """Raised for unusable voice configurations or failing engines."""


class PermanentVoiceError(VoiceError):
    """A failure that retrying cannot fix (broken install, missing file, bad model)."""


class ModelLoadError(PermanentVoiceError):
    """A local TTS model could not be loaded (the cause is chained)."""


# --- phrasing: how a local engine cuts and re-joins the script ---------------------

CHATTERBOX_MAX_CHARS = 300  # longest text sent to chatterbox in one call
PAUSE_STYLES: tuple[str, ...] = ("even", "varied", "story")
# silence (s) after a piece, by the punctuation that ends it ("varied" style)
PAUSE_RANGES: dict[str, tuple[float, float]] = {
    "clause": (0.15, 0.25),  # , ; : (a long sentence cut at a clause)
    "period": (0.35, 0.50),  # .
    "question": (0.45, 0.60),  # ? ! …
    "paragraph": (0.70, 0.90),  # blank line in the script
}
# "story" style: a novel being read aloud, unhurried (guest stories, docs/PUBLISH.md)
STORY_PAUSE_RANGES: dict[str, tuple[float, float]] = {
    "clause": (0.30, 0.45),
    "period": (0.75, 1.00),
    "question": (0.90, 1.20),
    "paragraph": (1.30, 1.60),
}
# The end of a segment has no pause of its own: BREATH + tts.SEGMENT_GAP
# (0.1 + 0.6 s) follow it, longer than any pause inside a segment.
BREATH = 0.1  # natural breath / room tone kept around speech (s)
NATURAL_SLACK = 0.2  # a pause the model made itself may exceed the range by this


@dataclass(frozen=True)
class Phrasing:
    """How a sentence-based engine groups text into model calls and pauses it.

    ``max_chars`` = 0 renders every sentence alone; otherwise consecutive
    sentences of one paragraph are rendered together while the chunk stays
    within ``max_chars`` characters and ``max_sentences`` sentences (a single
    longer sentence is cut at clause boundaries).  ``pauses`` is ``even``
    (always :data:`SENTENCE_PAUSE`) or ``varied`` (:data:`PAUSE_RANGES` by
    punctuation, with a reproducible seeded jitter).
    """

    max_chars: int = 220
    max_sentences: int = 3
    pauses: str = "varied"

    def __post_init__(self) -> None:
        if not 0 <= self.max_chars <= CHATTERBOX_MAX_CHARS:
            raise ValueError(
                f"max_chars must be between 0 and {CHATTERBOX_MAX_CHARS}, got {self.max_chars}"
            )
        if 0 < self.max_chars < 40:
            raise ValueError(f"max_chars must be 0 or >= 40, got {self.max_chars}")
        if self.max_sentences < 1:
            raise ValueError(f"max_sentences must be >= 1, got {self.max_sentences}")
        if self.pauses not in PAUSE_STYLES:
            raise ValueError(f"pauses must be one of {', '.join(PAUSE_STYLES)}")

    def tag(self) -> str:
        """Short id for cache keys, e.g. ``ph220x3-varied``."""
        return f"ph{self.max_chars}x{self.max_sentences}-{self.pauses}"


SENTENCE_PHRASING = Phrasing(max_chars=0, max_sentences=1, pauses="even")  # pre-P14 behaviour
STORY_PHRASING = Phrasing(max_chars=0, max_sentences=1, pauses="story")  # one sentence per call
PARAGRAPH_PHRASING = Phrasing()


@dataclass(frozen=True)
class VoiceConfig:
    """Which engine and voice narrate one language.

    ``voice`` is the engine's voice id (edge: ``en-US-AndrewNeural``; kokoro:
    ``am_michael``; chatterbox: a free label such as ``clone``).  ``speed`` is
    a tempo factor (1.0 = engine default).  The remaining fields only matter
    for ``chatterbox``: ``reference_wav`` is the clip to clone,
    ``exaggeration`` (0-2) the emotion intensity, ``cfg_weight`` (0-1) how
    strongly the output follows the reference (lower = less accent transfer
    from a non-English reference, slightly faster speech), ``temperature``
    the sampling temperature and ``seed`` makes every chunk (and the pause
    jitter) reproducible.  ``phrasing`` is how the script is cut into model
    calls and re-joined (see :class:`Phrasing`).
    """

    engine: str
    voice: str
    speed: float = 1.0
    reference_wav: Path | None = None
    exaggeration: float = 0.5
    cfg_weight: float = 0.5
    temperature: float = 0.8
    seed: int | None = None
    phrasing: Phrasing = field(default=PARAGRAPH_PHRASING)

    def __post_init__(self) -> None:
        if self.engine not in ENGINES:
            raise ValueError(f"unknown engine {self.engine!r} (choose from {', '.join(ENGINES)})")
        if not self.voice:
            raise ValueError("voice must not be empty")
        if not 0.5 <= self.speed <= 2.0:
            raise ValueError(f"speed must be between 0.5 and 2.0, got {self.speed}")
        if self.engine == "chatterbox" and self.reference_wav is None:
            raise ValueError("chatterbox needs reference_wav")
        if not 0.0 <= self.exaggeration <= 2.0:
            raise ValueError(f"exaggeration must be between 0 and 2, got {self.exaggeration}")
        if not 0.0 <= self.cfg_weight <= 1.0:
            raise ValueError(f"cfg_weight must be between 0 and 1, got {self.cfg_weight}")
        if not 0.0 < self.temperature <= 2.0:
            raise ValueError(f"temperature must be in (0, 2], got {self.temperature}")

    def cache_id(self) -> str:
        """Everything that changes the produced audio (except the text)."""
        parts = [self.engine, self.voice, f"{self.speed:g}"]
        if self.engine == "chatterbox":
            ref = self.reference_wav
            digest = (
                hashlib.sha256(ref.read_bytes()).hexdigest()[:16]
                if ref is not None and ref.is_file()
                else str(ref)
            )
            parts += [
                digest,
                f"{self.exaggeration:g}",
                f"{self.cfg_weight:g}",
                f"t{self.temperature:g}",
                f"s{self.seed}",
                f"fx{_POSTFX_VERSION}",
                self.phrasing.tag(),
            ]
        return "|".join(parts)


@dataclass(frozen=True)
class NarratorPreset:
    """Chatterbox generation settings of one narrator candidate."""

    exaggeration: float
    cfg_weight: float
    temperature: float


# P14 listening test (samples/p14/): P = the P11 "B" settings, Q = more
# expressive, R = in between with more sampling variety.
NARRATOR_PRESETS: dict[str, NarratorPreset] = {
    "P": NarratorPreset(exaggeration=0.65, cfg_weight=0.3, temperature=0.8),
    "Q": NarratorPreset(exaggeration=0.8, cfg_weight=0.4, temperature=0.85),
    "R": NarratorPreset(exaggeration=0.75, cfg_weight=0.3, temperature=0.9),
    # Accent A/B 08.12.2026 (research/voice-accent-2026-12-08.md, sample "b2_cfg0"):
    # same reference clip, CFG off = no accent transfer from it -> neutral US English.
    "N": NarratorPreset(exaggeration=0.6, cfg_weight=0.0, temperature=0.8),
}
# Story-reading presets (a novel read aloud): lower cfg_weight = slower, more deliberate
# delivery; exaggeration = how much feeling. Used with STORY_PHRASING via narrate.yml.
STORY_PRESETS: dict[str, NarratorPreset] = {
    "S1": NarratorPreset(exaggeration=0.6, cfg_weight=0.25, temperature=0.8),  # quiet, intimate
    "S2": NarratorPreset(exaggeration=0.9, cfg_weight=0.3, temperature=0.8),  # warm, emotional
    "S3": NarratorPreset(exaggeration=1.15, cfg_weight=0.2, temperature=0.85),  # dramatic
}
NARRATOR_PRESETS.update(STORY_PRESETS)
NARRATOR_PRESET = "N"  # the English default (picked by ear in the 08.12.2026 accent A/B)
# Episodes up to ep064 were built (and their Shorts cut) with "Q": they keep it, so their
# narration fingerprints and line caches stay valid and nothing is re-synthesised.
LEGACY_PRESET = "Q"
LEGACY_LAST_EPISODE = 64
# Never-published episodes rewritten as new videos after the A/B: "N" despite their number.
NEW_VOICE_EPISODES = frozenset({1})  # ep001, rewritten 09.12.2026
NARRATOR_SEED = 1907


def preset_for(episode_id: str | None) -> str:
    """The narrator preset of an episode (or a Short ``epNNN-rNN``): :data:`LEGACY_PRESET`
    up to ep:data:`LEGACY_LAST_EPISODE` (except :data:`NEW_VOICE_EPISODES`), :data:`NARRATOR_PRESET`
    after it and for ``None``."""
    m = re.match(r"ep(\d+)", episode_id or "")
    n = int(m.group(1)) if m else None
    legacy = n is not None and n <= LEGACY_LAST_EPISODE and n not in NEW_VOICE_EPISODES
    return LEGACY_PRESET if legacy else NARRATOR_PRESET


def preset_marker(preset: str) -> str:
    """The part of a narrator ``cache_id`` naming ``preset`` (no reference-file hash)."""
    p = NARRATOR_PRESETS[preset]
    return f"|{p.exaggeration:g}|{p.cfg_weight:g}|t{p.temperature:g}|"


def narrator_config(
    preset: str = NARRATOR_PRESET, phrasing: Phrasing = PARAGRAPH_PHRASING
) -> VoiceConfig:
    """The cloned English narrator with one of :data:`NARRATOR_PRESETS`."""
    p = NARRATOR_PRESETS[preset]
    return VoiceConfig(
        "chatterbox",
        "narrator",
        reference_wav=NARRATOR_REF,
        exaggeration=p.exaggeration,
        cfg_weight=p.cfg_weight,
        temperature=p.temperature,
        seed=NARRATOR_SEED,
        phrasing=phrasing,
    )


def story_config(preset: str) -> VoiceConfig:
    """The narrator reading a story: a :data:`STORY_PRESETS` entry + :data:`STORY_PHRASING`."""
    if preset not in STORY_PRESETS:
        raise ValueError(f"unknown story preset {preset!r} (choose from {', '.join(STORY_PRESETS)})")
    return narrator_config(preset, STORY_PHRASING)


def story_engine_marker(preset: str) -> str:
    """The part of a story voice's ``cache_id`` that identifies the preset and phrasing
    (no reference-file hash, so it can be matched where the reference is absent)."""
    STORY_PRESETS[preset]  # KeyError for an unknown story preset
    return preset_marker(preset)


# English is the only language produced by default (YouTube auto-dubbing does
# the rest); the other entries stay usable with --langs / --voice.
DEFAULT_VOICES: dict[str, VoiceConfig] = {
    "en": narrator_config(),
    "es": VoiceConfig("edge", "es-MX-JorgeNeural"),
    "pt": VoiceConfig("edge", "pt-BR-AntonioNeural"),
    "tr": VoiceConfig("edge", "tr-TR-AhmetNeural"),
}


# --- engine factory ----------------------------------------------------------


def make_synthesizer(config: VoiceConfig, lang: str) -> Synthesizer:
    """Return a synthesizer for ``config``; ``lang`` is an omnifacts language code."""
    factory = _FACTORIES.get(config.engine)
    if factory is None:
        raise ValueError(f"unknown engine {config.engine!r}")
    return factory(config, lang)


def _make_edge(config: VoiceConfig, lang: str) -> Synthesizer:
    pct = round((config.speed - 1.0) * 100)
    rate = f"{pct:+d}%"

    async def synth(text: str, voice: str, out_mp3: Path) -> list[Cue]:
        return await edge_synthesize(text, voice, out_mp3, rate=rate)

    return synth


def _make_kokoro(config: VoiceConfig, lang: str) -> Synthesizer:
    return KokoroSynth(lang, speed=config.speed)


class MissingReferenceError(PermanentVoiceError):
    """The chatterbox reference clip does not exist."""


def check_reference(ref: Path) -> None:
    """Raise :class:`MissingReferenceError` with a fix-it hint if ``ref`` is missing."""
    if ref.is_file():
        return
    raise MissingReferenceError(
        f"reference voice clip not found: {ref}\n"
        "  Create it from the raw recording with:\n"
        "    python -c 'from omnifacts.voices import prepare_reference as p; p()'\n"
        f"  (reads {NARRATOR_SOURCE}), or narrate with the online fallback voice:\n"
        f"    {FALLBACK_HINT}"
    )


def _make_chatterbox(config: VoiceConfig, lang: str) -> Synthesizer:
    assert config.reference_wav is not None  # checked in VoiceConfig
    check_reference(config.reference_wav)  # never fall back silently
    return ChatterboxSynth(
        lang,
        config.reference_wav,
        exaggeration=config.exaggeration,
        cfg_weight=config.cfg_weight,
        temperature=config.temperature,
        seed=config.seed,
        engine_id=config.cache_id(),
        phrasing=config.phrasing,
    )


_FACTORIES: dict[str, Callable[[VoiceConfig, str], Synthesizer]] = {
    "edge": _make_edge,
    "kokoro": _make_kokoro,
    "chatterbox": _make_chatterbox,
}


# --- edge ---------------------------------------------------------------------


async def edge_synthesize(
    text: str, voice: str, out_mp3: Path, *, rate: str = "+0%"
) -> list[Cue]:
    """Synthesize ``text`` with edge-tts; cues come from sentence boundaries."""
    import edge_tts

    communicate = edge_tts.Communicate(text, voice, rate=rate, boundary="SentenceBoundary")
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


# --- sentence-based local engines -------------------------------------------------

_SENTENCE_END = re.compile(
    r"(?:(?<=[.!?…])|(?<=[.!?…][\"'”»)]))\s+(?=[\"'“«(¡¿]*[A-ZÀ-ÖØ-Þİ0-9])"
)


def split_sentences(text: str) -> list[str]:
    """Split narration into sentences (keeps decimal numbers like 3.5 intact)."""
    text = " ".join(text.split())
    return [s.strip() for s in _SENTENCE_END.split(text) if s.strip()]


def join_sentences(
    sentences: Sequence[str],
    pcm: Sequence[bytes],
    sample_rate: int,
    pause: float = SENTENCE_PAUSE,
) -> tuple[bytes, list[Cue]]:
    """Concatenate mono float32 PCM pieces with ``pause`` seconds of silence.

    Returns the joined PCM and one cue per sentence, timed from the measured
    length of every piece.
    """
    if len(sentences) != len(pcm):
        raise ValueError("sentences and pcm must have the same length")
    frame = 4  # float32 mono
    gap = b"\0" * (round(pause * sample_rate) * frame)
    out = bytearray()
    cues: list[Cue] = []
    for i, (sentence, piece) in enumerate(zip(sentences, pcm, strict=True)):
        if len(piece) % frame:
            raise ValueError("pcm pieces must be float32 mono")
        if i and gap:
            out += gap
        start = len(out) // frame / sample_rate
        out += piece
        end = len(out) // frame / sample_rate
        if end > start:
            cues.append((start, end, sentence))
    return bytes(out), cues


async def encode_mp3(pcm: bytes, sample_rate: int, out_mp3: Path, af: str = "") -> None:
    """Encode mono float32 PCM to mp3 with ffmpeg (``af``: optional filter chain).

    The filters used here never change the length, so cue times stay valid.
    """
    filt = ["-af", af] if af else []
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(sample_rate), "-ac", "1",
        "-i", "-", *filt, "-c:a", "libmp3lame", "-b:a", MP3_BITRATE, str(out_mp3),
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    _, err = await proc.communicate(pcm)
    if proc.returncode != 0:
        tail = err.decode("utf-8", "replace").strip().splitlines()[-3:]
        raise VoiceError("ffmpeg mp3 encode failed: " + " | ".join(tail))


def sentence_cache_key(
    sentence: str, voice: str, lang: str, engine_id: str, mode: str = ""
) -> str:
    """Cache key of one rendered text (a sentence or a chunk of sentences).

    ``engine_id`` is :meth:`VoiceConfig.cache_id`: engine, voice, speed and,
    for chatterbox, the reference clip hash, every generation setting and the
    phrasing.  ``mode`` is the synthesizer's :meth:`Phrasing.tag`, so a cache
    written with another chunking / pause mode is never picked up.
    """
    raw = "\0".join((_SENTENCE_CACHE_VERSION, lang, voice, engine_id, mode, sentence))
    return hashlib.sha256(raw.encode()).hexdigest()


# --- phrasing: pieces, chunks and pauses ----------------------------------------------


@dataclass(frozen=True)
class Piece:
    """One cue-able unit of the script: a sentence, or a clause of a long one.

    ``sentence`` numbers the sentence it belongs to (cues are per sentence);
    ``boundary`` is the kind of pause after it: ``clause``, ``period``,
    ``question``, ``paragraph`` or ``end`` (last piece of the text).
    """

    text: str
    sentence: int
    boundary: str


_CLOSERS = "\"'”’»)]"


def boundary_kind(text: str) -> str:
    """Pause kind after ``text`` from its final punctuation (closing quotes ignored)."""
    t = text.rstrip().rstrip(_CLOSERS)
    if not t:
        return "period"
    last = t[-1]
    if last in ",;:—–-":
        return "clause"
    if last in "?!…":
        return "question"
    return "period"


def _split_long(sentence: str, max_chars: int) -> list[str]:
    """Cut a sentence longer than ``max_chars`` at clause boundaries (then words)."""
    out: list[str] = []
    cur = ""
    for clause in re.split(r"(?<=[,;:—])\s+", sentence):
        for part in textwrap.wrap(clause, max_chars, break_long_words=False) or [clause]:
            if cur and len(cur) + 1 + len(part) <= max_chars:
                cur = f"{cur} {part}"
            else:
                if cur:
                    out.append(cur)
                cur = part
    if cur:
        out.append(cur)
    return out


def split_pieces(text: str, max_chars: int = 0) -> list[Piece]:
    """Script -> pieces.  Blank lines separate paragraphs (longer pause).

    With ``max_chars`` > 0 a sentence longer than that is cut at its commas /
    semicolons / colons into several pieces of the same ``sentence``.
    """
    pieces: list[Piece] = []
    n = 0
    for para in re.split(r"\n\s*\n", text):
        sentences = split_sentences(para)
        for j, sentence in enumerate(sentences):
            parts = (
                _split_long(sentence, max_chars)
                if max_chars and len(sentence) > max_chars
                else [sentence]
            )
            for k, part in enumerate(parts):
                if k < len(parts) - 1:
                    kind = "clause"
                elif j < len(sentences) - 1:
                    kind = boundary_kind(part)
                else:
                    kind = "paragraph"
                pieces.append(Piece(part, n, kind))
            n += 1
    if pieces:
        pieces[-1] = replace(pieces[-1], boundary="end")
    return pieces


def group_pieces(
    pieces: Sequence[Piece], max_chars: int, max_sentences: int
) -> list[list[Piece]]:
    """Group consecutive pieces into model calls.

    A chunk never crosses a paragraph, stays within ``max_chars`` characters
    and touches at most ``max_sentences`` sentences.  ``max_chars`` = 0: one
    piece per chunk.
    """
    if max_chars <= 0:
        return [[p] for p in pieces]
    chunks: list[list[Piece]] = []
    cur: list[Piece] = []
    for p in pieces:
        if cur:
            length = sum(len(x.text) + 1 for x in cur) + len(p.text)
            sentences = {x.sentence for x in cur} | {p.sentence}
            if (
                cur[-1].boundary == "paragraph"
                or length > max_chars
                or len(sentences) > max_sentences
            ):
                chunks.append(cur)
                cur = []
        cur.append(p)
    if cur:
        chunks.append(cur)
    return chunks


def pause_bounds(
    piece: Piece, style: str, seed: int = 0, even: float = SENTENCE_PAUSE
) -> tuple[float, float, float]:
    """``(low, high, target)`` seconds of silence after ``piece``.

    ``even``: always ``even`` s (:data:`SENTENCE_PAUSE`).  ``varied``: the
    :data:`PAUSE_RANGES` entry of its punctuation; ``target`` is a point in
    that range picked by an RNG seeded from ``seed`` + the piece's text, so
    it is reproducible and does not depend on where the sentence appears.
    The end of the text gets no pause.
    """
    if piece.boundary == "end":
        return 0.0, 0.0, 0.0
    if style == "even":
        return even, even, even
    lo, hi = (STORY_PAUSE_RANGES if style == "story" else PAUSE_RANGES)[piece.boundary]
    u = random.Random(f"{seed}\0{piece.boundary}\0{piece.text}").random()
    return lo, hi, round(lo + u * (hi - lo), 3)


# --- audio analysis: speech bounds, gaps, chunk splitting ------------------------------

F32 = NDArray[np.float32]
_WIN_S = 0.01  # analysis window (s)
SPEECH_DB = -40.0  # quieter than this below the peak window = silence (edges)
GAP_DB = -35.0  # ... for pauses inside a chunk (breaths count as silence)
MIN_GAP = 0.06  # shortest silence that can separate two sentences (s)
# spoken_weight per second of a normal narration pace is ~12; outside these
# bounds a rendered piece is too fast (truncated) or too slow (hallucinated)
MIN_RATE = 6.0
MAX_RATE = 22.0
_RATE_MIN_WEIGHT = 20.0  # shorter pieces are too noisy to judge
_PAUSE_WEIGHT = 6.0  # a sentence pause counts like this many spoken letters


def _window_rms(x: F32, sample_rate: int) -> tuple[NDArray[np.float64], int]:
    win = max(round(sample_rate * _WIN_S), 1)
    n = len(x) // win
    frames = x[: n * win].reshape(n, win).astype(np.float64)
    return np.sqrt(np.mean(frames**2, axis=1)), win


def speech_bounds(x: F32, sample_rate: int, threshold_db: float = SPEECH_DB) -> tuple[int, int]:
    """First and last sample of speech (10 ms RMS windows above the threshold)."""
    rms, win = _window_rms(x, sample_rate)
    if len(rms) < 2 or float(rms.max()) <= 0.0:
        return 0, len(x)
    loud = np.flatnonzero(rms >= float(rms.max()) * 10 ** (threshold_db / 20))
    return int(loud[0]) * win, min((int(loud[-1]) + 1) * win, len(x))


def silent_gaps(
    x: F32, sample_rate: int, lo: int, hi: int, *, threshold_db: float = GAP_DB,
    min_gap: float = MIN_GAP,
) -> list[tuple[int, int]]:
    """Silent runs (sample ranges) of at least ``min_gap`` s strictly inside ``lo..hi``."""
    rms, win = _window_rms(x, sample_rate)
    if len(rms) < 2 or float(rms.max()) <= 0.0:
        return []
    quiet = rms < float(rms.max()) * 10 ** (threshold_db / 20)
    gaps: list[tuple[int, int]] = []
    start: int | None = None
    for i, q in enumerate([*quiet.tolist(), False]):
        if q and start is None:
            start = i
        elif not q and start is not None:
            a, b = start * win, i * win
            if a > lo and b < hi and (b - a) >= min_gap * sample_rate:
                gaps.append((a, b))
            start = None
    return gaps


def spoken_weight(text: str) -> float:
    """Rough spoken length of ``text``: letters, digits as ~4 letters, % as 7."""
    w = 0.0
    for c in text:
        if c.isdigit():
            w += 4.0
        elif c.isalpha():
            w += 1.0
        elif c == "%":
            w += 7.0
        elif c == " ":
            w += 0.3
    return w


def split_chunk(
    x: F32, sample_rate: int, texts: Sequence[str], *, trim: bool = True
) -> list[tuple[int, int]]:
    """Cut a chunk's audio into the ``(start, end)`` speech span of every text.

    Method: every text gets a share of the speech time proportional to its
    :func:`spoken_weight` (plus a fixed allowance per pause), which gives an
    expected time for every sentence border.  The border is then snapped to
    the silent gap that best matches it: score = gap length - 0.3 x distance
    from the expected time, within ±max(1 s, 50 % of the shorter
    neighbour; short emphatic sentences are spoken slower than their share).  The speech ends where the gap starts and the next sentence
    begins where it ends.  When no gap qualifies, both spans meet at the
    expected time (the audio is not cut there, only the cue).
    """
    lo, hi = speech_bounds(x, sample_rate) if trim else (0, len(x))
    n = len(texts)
    if n <= 1:
        return [(lo, hi)]
    weights = [max(spoken_weight(t), 1.0) for t in texts]
    total = sum(weights) + _PAUSE_WEIGHT * (n - 1)
    scale = (hi - lo) / total  # samples per weight unit
    gaps = silent_gaps(x, sample_rate, lo, hi)
    edges: list[tuple[int, int]] = []  # (end of piece k, start of piece k+1)
    acc = 0.0
    floor = lo
    for k in range(n - 1):
        acc += weights[k] + (_PAUSE_WEIGHT if k else _PAUSE_WEIGHT / 2)
        expected = lo + acc * scale
        reach = max(1.0 * sample_rate, 0.5 * min(weights[k], weights[k + 1]) * scale)
        best: tuple[int, int] | None = None
        best_score = -1e9
        for a, b in gaps:
            centre = (a + b) / 2
            if a < floor or abs(centre - expected) > reach:
                continue
            score = (b - a - 0.3 * abs(centre - expected)) / sample_rate
            if score > best_score:
                best, best_score = (a, b), score
        if best is None:
            cut = int(min(max(round(expected), floor), hi))
            best = (cut, cut)
        edges.append(best)
        floor = best[1]
    starts = [lo] + [b for _, b in edges]
    ends = [a for a, _ in edges] + [hi]
    return list(zip(starts, ends, strict=True))


def implausible(text: str, n_samples: int, sample_rate: int) -> bool:
    """True if ``n_samples`` of speech is far too short or long for ``text``."""
    weight = spoken_weight(text)
    if weight < _RATE_MIN_WEIGHT:
        return False
    if n_samples <= 0:
        return True
    rate = weight / (n_samples / sample_rate)
    return not MIN_RATE <= rate <= MAX_RATE


@dataclass
class _Part:
    """A piece's speech inside a rendered buffer (parts may share a buffer)."""

    piece: Piece
    audio: F32
    start: int
    end: int


def assemble(
    parts: Sequence[_Part], sample_rate: int, style: str, seed: int = 0,
    *, breath: float = BREATH, even_pause: float = SENTENCE_PAUSE,
) -> tuple[bytes, list[Cue]]:
    """Join speech parts with punctuation-aware pauses; one cue per sentence.

    * Parts of the same rendered chunk keep the pause the model made, only
      clamped to the punctuation range (+ :data:`NATURAL_SLACK`): long
      silences are shortened from the middle, short ones padded in the middle,
      so the breath on both sides stays.
    * Parts from different renders keep up to ``breath`` s of their own
      lead-in / tail and are padded with silence to the seeded target pause.
    * The output starts and ends with up to ``breath`` s of the original audio.
    """
    if not parts:
        return b"", []
    sr = sample_rate
    br = round(breath * sr)
    out: list[F32] = []
    pos = 0
    spans: dict[int, list[float]] = {}
    order: list[int] = []
    sentence_text: dict[int, list[str]] = {}

    def add(chunk: F32) -> None:
        nonlocal pos
        if len(chunk):
            out.append(chunk)
            pos += len(chunk)

    def zeros(n: int) -> F32:
        return np.zeros(max(n, 0), dtype=np.float32)

    first = parts[0]
    add(first.audio[max(first.start - br, 0) : first.start])
    for i, p in enumerate(parts):
        t0 = pos / sr
        add(p.audio[p.start : p.end])
        t1 = pos / sr
        s = p.piece.sentence
        if s not in spans:
            spans[s] = [t0, t1]
            order.append(s)
            sentence_text[s] = []
        spans[s][1] = t1
        sentence_text[s].append(p.piece.text)
        if i == len(parts) - 1:
            add(p.audio[p.end : p.end + br])
            break
        q = parts[i + 1]
        lo, hi, target = pause_bounds(p.piece, style, seed, even_pause)
        if q.audio is p.audio:
            gap = q.start - p.end
            if gap <= 0:
                continue  # no silence found: the audio was not cut
            want = round(min(max(gap / sr, lo), hi + NATURAL_SLACK) * sr)
            if want <= gap:
                head = want // 2
                add(p.audio[p.end : p.end + head])
                add(q.audio[q.start - (want - head) : q.start])
            else:
                mid = p.end + gap // 2
                add(p.audio[p.end : mid])
                add(zeros(want - gap))
                add(q.audio[mid : q.start])
        else:
            tail = p.audio[p.end : p.end + br]
            lead = q.audio[max(q.start - br, 0) : q.start]
            add(tail)
            add(zeros(round(target * sr) - len(tail) - len(lead)))
            add(lead)
    pcm = np.concatenate(out) if out else zeros(0)
    cues: list[Cue] = []
    for s in order:
        a, b = spans[s]
        if b > a:
            cues.append((a, b, " ".join(sentence_text[s])))
    return bytes(pcm.astype(np.float32).tobytes()), cues


class SentenceSynth:
    """Base for local engines: render text, cut into sentences, join, encode.

    Subclasses implement :meth:`render` (blocking; returns mono float32 PCM at
    :attr:`sample_rate`).  Rendering runs in a worker thread and is serialized
    per engine class, so one model instance is never used concurrently.
    :attr:`phrasing` decides what one :meth:`render` call gets (a sentence or
    a chunk of sentences) and how the pieces are paused; with :attr:`trim`
    the silence around speech is cut down to :data:`BREATH` and replaced by
    the pause.  A multi-sentence chunk whose sentences come out implausibly
    short or long (:func:`implausible`, or :meth:`suspicious`) is rendered
    again sentence by sentence.

    With a non-empty :attr:`engine_id`, every rendered text is cached as raw
    PCM in :attr:`cache_dir` (default: ``sentences/`` next to the output
    mp3), so unchanged chunks are reused when a script is edited.
    :attr:`post_filter` is an ffmpeg filter chain applied to the joined audio.
    """

    sample_rate: int = 24_000
    pause: float = SENTENCE_PAUSE  # the pause of the "even" style
    post_filter: str = ""
    engine_id: str = ""
    lang: str = ""
    cache_dir: Path | None = None
    phrasing: Phrasing = SENTENCE_PHRASING
    trim: bool = False
    pause_seed: int = 0
    _lock: threading.Lock = threading.Lock()

    def render(self, sentence: str, voice: str) -> bytes:
        raise NotImplementedError

    def render_flags(self) -> dict[str, bool]:
        """Diagnostics of the last :meth:`render` call (stored with the cache)."""
        return {}

    def suspicious(self, parts: Sequence[_Part], flags: Mapping[str, bool]) -> bool:
        """Should this multi-sentence chunk be re-rendered sentence by sentence?

        Yes if a sentence is implausibly fast / slow (:func:`implausible`), or
        if no silence was found at a sentence border: a model always pauses
        at a full stop, so a missing pause means a sentence was dropped or
        two were run together.
        """
        if any(implausible(p.piece.text, p.end - p.start, self.sample_rate) for p in parts):
            return True
        return any(
            p.end >= q.start and p.piece.boundary != "clause"
            for p, q in zip(parts, parts[1:])
        )

    def sentence_path(self, sentence: str, voice: str, cache: Path) -> Path:
        key = sentence_cache_key(sentence, voice, self.lang, self.engine_id, self.phrasing.tag())
        return cache / f"{key[:32]}-{self.sample_rate}.f32"

    def _render_cached(
        self, sentence: str, voice: str, cache: Path | None
    ) -> tuple[bytes, dict[str, bool]]:
        if cache is None:
            pcm = self.render(sentence, voice)
            return pcm, self.render_flags()
        path = self.sentence_path(sentence, voice, cache)
        meta = path.with_suffix(".json")
        if path.is_file() and path.stat().st_size > 0 and path.stat().st_size % 4 == 0:
            flags: dict[str, bool] = {}
            try:
                flags = dict(json.loads(meta.read_text(encoding="utf-8")).get("flags", {}))
            except (OSError, ValueError, TypeError, AttributeError):
                pass
            return path.read_bytes(), flags
        t0 = time.monotonic()
        pcm = self.render(sentence, voice)
        flags = self.render_flags()
        if pcm:
            cache.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".part")
            tmp.write_bytes(pcm)
            tmp.replace(path)
            meta.write_text(
                json.dumps(
                    {"lang": self.lang, "voice": voice, "engine": self.engine_id,
                     "mode": self.phrasing.tag(), "text": sentence, "flags": flags},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        log.info(
            "rendered %.1f s of speech in %.1f s: %s",
            len(pcm) / 4 / self.sample_rate, time.monotonic() - t0, sentence[:60],
        )
        return pcm, flags

    def _render_chunk(self, chunk: Sequence[Piece], voice: str, cache: Path | None) -> list[_Part]:
        text = " ".join(p.text for p in chunk)
        pcm, flags = self._render_cached(text, voice, cache)
        if len(pcm) % 4:
            raise VoiceError("engine returned PCM that is not float32 mono")
        x: F32 = np.frombuffer(pcm, dtype=np.float32)
        spans = split_chunk(x, self.sample_rate, [p.text for p in chunk], trim=self.trim)
        parts = [_Part(p, x, a, b) for p, (a, b) in zip(chunk, spans, strict=True)]
        if len(chunk) > 1 and self.suspicious(parts, flags):
            log.warning("chunk looks truncated or hallucinated, rendering it sentence "
                        "by sentence: %s", text[:80])
            return [part for p in chunk for part in self._render_chunk([p], voice, cache)]
        return parts

    async def __call__(self, text: str, voice: str, out_mp3: Path) -> list[Cue]:
        ph = self.phrasing
        pieces = split_pieces(text, ph.max_chars)
        if not pieces:
            raise VoiceError("nothing to synthesize")
        chunks = group_pieces(pieces, ph.max_chars, ph.max_sentences)
        cache: Path | None = None
        if self.engine_id:
            cache = self.cache_dir if self.cache_dir is not None else out_mp3.parent / "sentences"

        def work() -> tuple[bytes, list[Cue]]:
            with self._lock:
                parts = [part for c in chunks for part in self._render_chunk(c, voice, cache)]
            return assemble(
                parts, self.sample_rate, ph.pauses, self.pause_seed, even_pause=self.pause
            )

        pcm, cues = await asyncio.to_thread(work)
        await encode_mp3(pcm, self.sample_rate, out_mp3, self.post_filter)
        return cues


def _to_f32_bytes(audio: Any) -> bytes:
    """Torch tensor / numpy array (any shape with one channel) -> float32 bytes."""
    if hasattr(audio, "detach"):
        audio = audio.detach().cpu().numpy()
    import numpy as np

    arr = np.asarray(audio, dtype=np.float32).reshape(-1)
    return bytes(arr.tobytes())


# --- kokoro ---------------------------------------------------------------------

# kokoro lang_code per omnifacts language; voice prefixes a/b select US/UK English
_KOKORO_LANG = {"en": "a", "es": "e", "pt": "p"}
_KOKORO_REPO = "hexgrad/Kokoro-82M"
_kokoro_model: Any = None
_kokoro_pipelines: dict[str, Any] = {}
_kokoro_init = threading.Lock()


def kokoro_lang_code(lang: str, voice: str) -> str:
    """Kokoro pipeline code for a language/voice (``bm_george`` -> ``b``)."""
    if lang not in _KOKORO_LANG:
        raise VoiceError(f"kokoro does not support language {lang!r}")
    code = _KOKORO_LANG[lang]
    if lang == "en" and voice[:1] in ("a", "b"):
        code = voice[0]
    return code


def _kokoro_pipeline(code: str) -> Any:
    global _kokoro_model
    with _kokoro_init:
        if code not in _kokoro_pipelines:
            try:
                from kokoro import KModel, KPipeline  # type: ignore[import-not-found,import-untyped,unused-ignore]
            except ImportError as exc:  # pragma: no cover - depends on install
                raise VoiceError("kokoro is not installed: pip install kokoro") from exc
            if _kokoro_model is None:
                _kokoro_model = KModel(repo_id=_KOKORO_REPO).eval()
            _kokoro_pipelines[code] = KPipeline(
                lang_code=code, repo_id=_KOKORO_REPO, model=_kokoro_model
            )
        return _kokoro_pipelines[code]


class KokoroSynth(SentenceSynth):
    sample_rate = 24_000
    _lock = threading.Lock()

    def __init__(self, lang: str, *, speed: float = 1.0) -> None:
        self.lang = lang
        self.speed = speed

    def render(self, sentence: str, voice: str) -> bytes:
        pipeline = _kokoro_pipeline(kokoro_lang_code(self.lang, voice))
        chunks = [
            _to_f32_bytes(result.audio)
            for result in pipeline(sentence, voice=voice, speed=self.speed)
            if result.audio is not None
        ]
        if not chunks:
            raise VoiceError(f"kokoro produced no audio for {sentence!r}")
        return b"".join(chunks)


# --- chatterbox -------------------------------------------------------------------

_chatterbox_model: Any = None
_chatterbox_error: ModelLoadError | None = None
_chatterbox_init = threading.Lock()
# errors while loading that may go away on a second try (downloads, flaky disks)
TRANSIENT_LOAD_ERRORS: tuple[type[BaseException], ...] = (
    ConnectionError, TimeoutError, OSError,
)
_RERAISED_LOAD_ERRORS: tuple[type[BaseException], ...] = (VoiceError, *TRANSIENT_LOAD_ERRORS)


def _chatterbox() -> Any:
    """The shared Chatterbox model.

    A permanent load failure (ImportError, TypeError, ...: a broken install) becomes
    :class:`ModelLoadError` and is remembered, so later calls fail at once instead of
    loading the 3 GB model again for every segment.
    """
    global _chatterbox_model, _chatterbox_error
    with _chatterbox_init:
        if _chatterbox_error is not None:
            raise _chatterbox_error
        if _chatterbox_model is None:
            _quiet_cangjie_warning()
            try:
                _chatterbox_model = _load_chatterbox_lowmem()
            except ModelLoadError as exc:
                _chatterbox_error = exc
                raise
            except _RERAISED_LOAD_ERRORS:
                raise
            except Exception as exc:  # noqa: BLE001 - classified as permanent
                _chatterbox_error = ModelLoadError(
                    f"loading Chatterbox failed: {type(exc).__name__}: {exc}")
                raise _chatterbox_error from exc
        return _chatterbox_model


_CANGJIE_LOGGER = "chatterbox.models.tokenizers.tokenizer"


class _DropCangjie(logging.Filter):
    """Drops chatterbox's "Could not load Cangjie mapping" warning (Chinese only)."""

    def filter(self, record: logging.LogRecord) -> bool:
        if "Cangjie mapping" not in record.getMessage():
            return True
        log.debug("chatterbox: Cangjie mapping not loaded (needed for Chinese only)")
        return False


def _quiet_cangjie_warning() -> None:
    logger = logging.getLogger(_CANGJIE_LOGGER)
    if not any(isinstance(f, _DropCangjie) for f in logger.filters):
        logger.addFilter(_DropCangjie())


_CHATTERBOX_REPO = "ResembleAI/chatterbox"
_CHATTERBOX_FILES = [
    "ve.pt", "t3_mtl23ls_v2.safetensors", "s3gen.pt",
    "grapheme_mtl_merged_expanded_v1.json", "conds.pt", "Cangjie5_TC.json",
]


def chatterbox_device() -> str:
    """Torch device for Chatterbox: ``$OMNIFACTS_DEVICE`` (``cpu``, ``cuda``, ``auto``).

    Default ``cpu`` (the local machine); the Modal GPU image sets ``cuda``.
    """
    want = os.environ.get("OMNIFACTS_DEVICE", "").strip().lower() or "cpu"
    if want == "auto":
        import torch

        return "cuda" if torch.cuda.is_available() else "cpu"
    return want


def check_watermarker() -> None:
    """Chatterbox stamps its output with resemble-perth's PerTh watermark.  perth
    hides a failed import (``PerthImplicitWatermarker = None``; it needs
    ``pkg_resources``, gone in setuptools >= 81), and the model then dies with
    "'NoneType' object is not callable".  Say what is wrong instead."""
    try:
        import perth  # type: ignore[import-not-found,import-untyped,unused-ignore]
    except ImportError as exc:
        raise ModelLoadError(f"resemble-perth is not installed ({exc})") from exc
    if getattr(perth, "PerthImplicitWatermarker", None) is None:
        cause = ""
        try:
            import perth.perth_net  # type: ignore[import-not-found,import-untyped,unused-ignore]  # noqa: F401,E501 - re-raises the hidden ImportError
        except ImportError as exc:
            cause = f": {exc}"
        raise ModelLoadError(
            f"perth.PerthImplicitWatermarker is unavailable{cause} "
            "(resemble-perth needs pkg_resources: pip install 'setuptools<81')")


def _load_chatterbox_lowmem() -> Any:  # pragma: no cover - needs the real model
    """CPU loader for Chatterbox Multilingual that keeps RAM low.

    Mirrors ``ChatterboxMultilingualTTS.from_local`` but memory-maps the
    weights (``assign=True``): the 3.2 GB of parameters live in the page cache
    instead of anonymous memory, so a 7.6 GB machine does not have to hold the
    random-init weights and the checkpoint at the same time.
    """
    try:
        import torch
        from chatterbox.mtl_tts import (  # type: ignore[import-not-found,import-untyped,unused-ignore]
            ChatterboxMultilingualTTS,
            Conditionals,
            MTLTokenizer,
            S3Gen,
            T3,
            T3Config,
            VoiceEncoder,
        )
        from huggingface_hub import snapshot_download
        from safetensors.torch import load_file
    except ImportError as exc:
        raise ModelLoadError(
            f"chatterbox could not be imported ({type(exc).__name__}: {exc}); "
            "pip install 'omnifacts[clone]'") from exc

    check_watermarker()
    ckpt = Path(snapshot_download(repo_id=_CHATTERBOX_REPO, allow_patterns=_CHATTERBOX_FILES))
    cpu = torch.device("cpu")

    def mmap_pt(name: str) -> Any:
        return torch.load(ckpt / name, map_location=cpu, weights_only=True, mmap=True)

    ve = VoiceEncoder()
    ve.load_state_dict(mmap_pt("ve.pt"))
    ve.eval()

    t3 = T3(T3Config.multilingual())
    state: Any = load_file(ckpt / "t3_mtl23ls_v2.safetensors")  # mmap-backed tensors
    if "model" in state:
        state = state["model"][0]
    t3.load_state_dict(state, assign=True)
    del state
    t3.eval()

    s3gen = S3Gen()
    s3gen.load_state_dict(mmap_pt("s3gen.pt"), assign=True)
    s3gen.eval()

    tokenizer = MTLTokenizer(str(ckpt / "grapheme_mtl_merged_expanded_v1.json"))
    conds = None
    if (ckpt / "conds.pt").exists():
        conds = Conditionals.load(ckpt / "conds.pt", map_location=cpu).to("cpu")
    device = chatterbox_device()
    if device != "cpu":  # loaded memory-mapped on the CPU first, then moved
        ve.to(device)
        t3.to(device)
        s3gen.to(device)
        if conds is not None:
            conds = conds.to(device)
    return ChatterboxMultilingualTTS(t3, s3gen, ve, tokenizer, device, conds=conds)


_chatterbox_conds_key: tuple[str, int, int] | None = None


_CHATTERBOX_ALIGN_LOGGER = "chatterbox.models.t3.inference.alignment_stream_analyzer"


class _EOSWatch(logging.Handler):
    """Counts chatterbox's "forcing EOS" warnings (generation cut short)."""

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.forced = 0

    def emit(self, record: logging.LogRecord) -> None:
        if "forcing EOS" in record.getMessage():
            self.forced += 1


@contextmanager
def _watch_forced_eos() -> Iterator[_EOSWatch]:
    logger = logging.getLogger(_CHATTERBOX_ALIGN_LOGGER)
    watch = _EOSWatch()
    logger.addHandler(watch)
    try:
        yield watch
    finally:
        logger.removeHandler(watch)


class ChatterboxSynth(SentenceSynth):
    """Chatterbox Multilingual clone of ``reference_wav``.

    The model is loaded once per process; the reference clip is embedded once
    and reused for every call (stock ``generate`` re-embeds it each call).
    With a ``seed`` every call is sampled from the same RNG state, so a chunk
    sounds the same no matter where it appears.  ``phrasing`` (default
    :data:`PARAGRAPH_PHRASING`) renders 2-3 sentences per call; silence
    around speech is cut to :data:`BREATH` and replaced by punctuation-aware
    pauses, and :data:`CHATTERBOX_POSTFX` polishes the joined audio.  A chunk
    whose generation was force-stopped ("forcing EOS") and whose last
    sentence came out much faster than the others is treated as truncated.
    """

    sample_rate = 24_000  # chatterbox S3GEN_SR
    post_filter = CHATTERBOX_POSTFX
    trim = True
    _lock = threading.Lock()

    def __init__(
        self,
        lang: str,
        reference_wav: Path,
        *,
        exaggeration: float = 0.5,
        cfg_weight: float = 0.5,
        temperature: float = 0.8,
        seed: int | None = None,
        engine_id: str = "",
        phrasing: Phrasing = PARAGRAPH_PHRASING,
    ) -> None:
        self.lang = lang
        self.reference_wav = reference_wav
        self.exaggeration = exaggeration
        self.cfg_weight = cfg_weight
        self.temperature = temperature
        self.seed = seed
        self.engine_id = engine_id
        self.phrasing = phrasing
        self.pause_seed = seed or 0
        self._forced_eos = False

    def _conditioned_model(self) -> Any:  # pragma: no cover - needs the real model
        global _chatterbox_conds_key
        model = _chatterbox()
        if int(model.sr) != self.sample_rate:
            raise VoiceError(f"unexpected chatterbox sample rate {model.sr}")
        st = self.reference_wav.stat()
        key = (str(self.reference_wav.resolve()), st.st_size, st.st_mtime_ns)
        if _chatterbox_conds_key != key or model.conds is None:
            model.prepare_conditionals(str(self.reference_wav), exaggeration=self.exaggeration)
            _chatterbox_conds_key = key
        return model

    def render(self, sentence: str, voice: str) -> bytes:  # pragma: no cover - real model
        import torch

        model = self._conditioned_model()
        if self.seed is not None:
            torch.manual_seed(self.seed)
        with _watch_forced_eos() as watch:
            wav = model.generate(
                sentence,
                language_id=self.lang,
                exaggeration=self.exaggeration,  # generate() swaps it into the conds
                cfg_weight=self.cfg_weight,
                temperature=self.temperature,
            )
        self._forced_eos = watch.forced > 0
        return _to_f32_bytes(wav)  # raw: the silence is handled by assemble()

    def render_flags(self) -> dict[str, bool]:
        return {"forced_eos": self._forced_eos}

    def suspicious(self, parts: Sequence[_Part], flags: Mapping[str, bool]) -> bool:
        if super().suspicious(parts, flags):
            return True
        if not flags.get("forced_eos") or len(parts) < 2:
            return False
        return last_part_rushed(parts, self.sample_rate)


def last_part_rushed(parts: Sequence[_Part], sample_rate: int, factor: float = 1.5) -> bool:
    """True if the last part is spoken ``factor`` x faster than the others.

    A sign that generation stopped before the text was finished.
    """
    def rate(p: _Part) -> float:
        return spoken_weight(p.piece.text) / max((p.end - p.start) / sample_rate, 1e-3)

    last = parts[-1]
    if spoken_weight(last.piece.text) < _RATE_MIN_WEIGHT:
        return False
    others = [rate(p) for p in parts[:-1] if spoken_weight(p.piece.text) >= _RATE_MIN_WEIGHT]
    if not others:
        return False
    return rate(last) > factor * sum(others) / len(others)


def trim_silence(
    pcm: bytes, sample_rate: int, *, threshold_db: float = -40.0, keep: float = 0.06
) -> bytes:
    """Trim leading/trailing audio quieter than ``threshold_db`` below the peak.

    ``pcm`` is mono float32; ``keep`` seconds of margin stay on both ends.
    Uses 10 ms RMS windows, so isolated clicks do not count as speech.
    """
    import numpy as np

    x = np.frombuffer(pcm, dtype=np.float32)
    win = max(sample_rate // 100, 1)
    n = len(x) // win
    if n < 2:
        return pcm
    rms = np.sqrt(np.mean(x[: n * win].reshape(n, win).astype(np.float64) ** 2, axis=1))
    peak = float(rms.max())
    if peak <= 0.0:
        return pcm
    loud = np.flatnonzero(rms >= peak * 10 ** (threshold_db / 20))
    margin = round(keep * sample_rate)
    a = max(int(loud[0]) * win - margin, 0)
    b = min((int(loud[-1]) + 1) * win + margin, len(x))
    return bytes(x[a:b].tobytes())


# --- reference clip -----------------------------------------------------------------

REF_SAMPLE_RATE = 24_000
REF_LOUDNESS = -20.0  # LUFS of the processed reference
_REF_CLEAN = (
    "highpass=f=60,afftdn=nr=10:nf=-40:tn=1,"
    # trim silence at the start, then (reversed) at the end
    "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.08:detection=rms,"
    "areverse,"
    "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.12:detection=rms,"
    "areverse"
)


def _ffmpeg(args: list[str]) -> subprocess.CompletedProcess[bytes]:
    proc = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *args],
                          capture_output=True, check=False)
    if proc.returncode != 0:
        tail = proc.stderr.decode("utf-8", "replace").strip().splitlines()[-3:]
        raise VoiceError("ffmpeg failed: " + " | ".join(tail))
    return proc


def prepare_reference(src: Path = NARRATOR_SOURCE, dst: Path = NARRATOR_REF) -> Path:
    """Turn a raw voice recording into a clean cloning reference.

    Trims leading/trailing silence, applies light FFT denoising (``afftdn``)
    and a 60 Hz high-pass, normalizes loudness to :data:`REF_LOUDNESS` LUFS
    (two-pass, linear, peaks <= -1.5 dBTP) and writes 24 kHz mono 16-bit
    WAV to ``dst``.  ``src`` is only read.
    """
    src, dst = Path(src), Path(dst)
    if not src.is_file():
        raise VoiceError(f"source recording not found: {src}")
    if src.resolve() == dst.resolve():
        raise VoiceError("dst must differ from src (the original is never overwritten)")
    dst.parent.mkdir(parents=True, exist_ok=True)
    clean = dst.with_name(dst.stem + ".clean.part.wav")
    tmp = dst.with_name(dst.stem + ".part.wav")
    try:
        _ffmpeg(["-v", "error", "-y", "-i", str(src), "-af", _REF_CLEAN, "-ac", "1",
                 "-ar", "48000", "-c:a", "pcm_f32le", str(clean)])
        norm = f"loudnorm=I={REF_LOUDNESS}:TP=-1.5:LRA=11"
        stats = _ffmpeg(["-i", str(clean), "-af", f"{norm}:print_format=json",
                         "-f", "null", "-"]).stderr.decode("utf-8", "replace")
        match = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", stats)
        if match:
            m = json.loads(match.group(0))
            if "inf" not in m["input_i"]:
                norm += (
                    f":measured_I={m['input_i']}:measured_TP={m['input_tp']}"
                    f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}"
                    f":offset={m['target_offset']}:linear=true"
                )
        _ffmpeg(["-v", "error", "-y", "-i", str(clean), "-af", norm, "-ac", "1",
                 "-ar", str(REF_SAMPLE_RATE), "-c:a", "pcm_s16le", str(tmp)])
        if tmp.stat().st_size <= 44 + REF_SAMPLE_RATE // 5:  # < 0.1 s of audio
            raise VoiceError(f"{src}: nothing left after trimming silence")
        tmp.replace(dst)
    finally:
        clean.unlink(missing_ok=True)
        tmp.unlink(missing_ok=True)
    return dst


def resolve_voices(
    voices: Mapping[str, VoiceConfig] | None, langs: Sequence[str],
    episode_id: str | None = None,
) -> dict[str, VoiceConfig]:
    """Merge ``voices`` over :data:`DEFAULT_VOICES`; unknown languages raise.

    With ``episode_id`` the English narrator uses that episode's :func:`preset_for`.
    """
    table = dict(DEFAULT_VOICES)
    if episode_id is not None:
        table["en"] = narrator_config(preset_for(episode_id))
    table.update(voices or {})
    unknown = [lang for lang in langs if lang not in table]
    if unknown:
        raise ValueError(f"unsupported language(s): {', '.join(unknown)}")
    return {lang: table[lang] for lang in langs}
