"""Tests for omnifacts.voices: engine selection, cache keys, sentence cues.

Fake engines keep these offline; real-model smoke tests are marked ``slow``.
"""

from __future__ import annotations

import asyncio
import json
import math
import re
import struct
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np
import pytest
from conftest import make_episode_dict

from omnifacts import tts, voices
from omnifacts.episode import LANGS, Episode, load_episode
from omnifacts.voices import (
    DEFAULT_VOICES,
    PARAGRAPH_PHRASING,
    PAUSE_RANGES,
    SENTENCE_PHRASING,
    Cue,
    Phrasing,
    Piece,
    SentenceSynth,
    VoiceConfig,
    group_pieces,
    join_sentences,
    kokoro_lang_code,
    make_synthesizer,
    pause_bounds,
    resolve_voices,
    split_chunk,
    split_pieces,
    split_sentences,
)

SR = 24_000


def _tone(seconds: float) -> bytes:
    n = round(seconds * SR)
    return struct.pack(f"<{n}f", *(0.2 * math.sin(i / 10) for i in range(n)))


class FakeSentenceSynth(SentenceSynth):
    """Each sentence lasts 0.01 s per character."""

    sample_rate = SR
    pause = 0.25

    def __init__(self) -> None:
        self.rendered: list[tuple[str, str]] = []

    def render(self, sentence: str, voice: str) -> bytes:
        self.rendered.append((sentence, voice))
        return _tone(0.01 * len(sentence))


# --- configuration --------------------------------------------------------------


def test_default_voices_cover_all_langs() -> None:
    assert set(DEFAULT_VOICES) == set(LANGS)
    assert DEFAULT_VOICES["tr"] == VoiceConfig("edge", "tr-TR-AhmetNeural")
    en = DEFAULT_VOICES["en"]
    assert en.engine == "chatterbox"
    assert en.reference_wav == voices.NARRATOR_REF
    assert voices.NARRATOR_REF.parts[-3:] == ("assets", "voice", "narrator_ref.wav")
    assert en.seed is not None  # reproducible


@pytest.mark.parametrize(
    "kwargs",
    [
        {"engine": "nope", "voice": "x"},
        {"engine": "edge", "voice": ""},
        {"engine": "kokoro", "voice": "am_adam", "speed": 3.0},
        {"engine": "chatterbox", "voice": "clone"},  # no reference_wav
        {"engine": "kokoro", "voice": "x", "exaggeration": 2.5},
        {"engine": "kokoro", "voice": "x", "cfg_weight": -0.1},
        {"engine": "kokoro", "voice": "x", "temperature": 0.0},
    ],
)
def test_voice_config_validation(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        VoiceConfig(**kwargs)  # type: ignore[arg-type]


def test_make_synthesizer_selects_engine(tmp_path: Path) -> None:
    ref = tmp_path / "ref.wav"
    ref.write_bytes(b"RIFF")
    assert isinstance(make_synthesizer(VoiceConfig("kokoro", "af_heart"), "en"), voices.KokoroSynth)
    cb = make_synthesizer(
        VoiceConfig("chatterbox", "clone", reference_wav=ref, exaggeration=0.7), "tr"
    )
    assert isinstance(cb, voices.ChatterboxSynth)
    assert cb.lang == "tr" and cb.exaggeration == 0.7
    edge = make_synthesizer(VoiceConfig("edge", "en-US-AndrewNeural"), "en")
    assert not isinstance(edge, SentenceSynth) and callable(edge)


def test_edge_speed_becomes_rate(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []

    async def fake_edge(text: str, voice: str, out_mp3: Path, *, rate: str = "+0%") -> list[Cue]:
        seen.append(rate)
        return []

    monkeypatch.setattr(voices, "edge_synthesize", fake_edge)
    synth = make_synthesizer(VoiceConfig("edge", "en-US-AndrewNeural", speed=1.1), "en")
    asyncio.run(synth("Hi.", "en-US-AndrewNeural", Path("x.mp3")))
    assert seen == ["+10%"]


def test_kokoro_lang_code() -> None:
    assert kokoro_lang_code("en", "am_michael") == "a"
    assert kokoro_lang_code("en", "bm_george") == "b"
    assert kokoro_lang_code("es", "em_alex") == "e"
    assert kokoro_lang_code("pt", "pm_alex") == "p"
    with pytest.raises(voices.VoiceError, match="tr"):
        kokoro_lang_code("tr", "am_adam")


def test_resolve_voices_merges_defaults() -> None:
    custom = VoiceConfig("edge", "en-US-AvaMultilingualNeural")
    table = resolve_voices({"en": custom}, ["en", "tr"])
    assert table == {"en": custom, "tr": DEFAULT_VOICES["tr"]}
    with pytest.raises(ValueError, match="xx"):
        resolve_voices(None, ["xx"])


# --- cache key -------------------------------------------------------------------


def test_cache_key_includes_engine_voice_speed(tmp_path: Path) -> None:
    text = "Same text."
    a = VoiceConfig("kokoro", "am_adam")
    keys = {
        tts.cache_key(text, c.voice, c.cache_id())
        for c in (
            a,
            VoiceConfig("kokoro", "am_michael"),
            VoiceConfig("kokoro", "am_adam", speed=1.1),
            VoiceConfig("edge", "am_adam"),
        )
    }
    assert len(keys) == 4
    assert tts.cache_key(text, a.voice, a.cache_id()) == tts.cache_key(text, "am_adam", a.cache_id())
    # legacy key (no engine id) is unchanged
    assert tts.cache_key(text, "v") == tts.cache_key(text, "v", "")


def test_cache_id_tracks_reference_audio(tmp_path: Path) -> None:
    ref = tmp_path / "ref.wav"
    ref.write_bytes(b"one")
    cfg = VoiceConfig("chatterbox", "clone", reference_wav=ref)
    first = cfg.cache_id()
    ref.write_bytes(b"two")
    assert cfg.cache_id() != first
    assert VoiceConfig("chatterbox", "clone", reference_wav=ref, cfg_weight=0.3).cache_id() != (
        cfg.cache_id()
    )


def test_cache_id_tracks_generation_settings(tmp_path: Path) -> None:
    ref = tmp_path / "ref.wav"
    ref.write_bytes(b"one")
    base = VoiceConfig("chatterbox", "clone", reference_wav=ref, seed=1)
    others = [
        VoiceConfig("chatterbox", "clone", reference_wav=ref, seed=2),
        VoiceConfig("chatterbox", "clone", reference_wav=ref, seed=1, temperature=0.7),
        VoiceConfig("chatterbox", "clone", reference_wav=ref, seed=1, exaggeration=0.7),
    ]
    assert len({base.cache_id(), *(c.cache_id() for c in others)}) == 4
    assert base.cache_id() == VoiceConfig("chatterbox", "clone", reference_wav=ref, seed=1).cache_id()


def test_sentence_cache_key() -> None:
    key = voices.sentence_cache_key
    k = key("Hello there.", "narrator", "en", "chatterbox|narrator|1|abc")
    assert k == key("Hello there.", "narrator", "en", "chatterbox|narrator|1|abc")
    assert len({
        k,
        key("Hello there!", "narrator", "en", "chatterbox|narrator|1|abc"),
        key("Hello there.", "narrator", "es", "chatterbox|narrator|1|abc"),
        key("Hello there.", "other", "en", "chatterbox|narrator|1|abc"),
        key("Hello there.", "narrator", "en", "chatterbox|narrator|1|abd"),  # ref hash
    }) == 5


def test_sentence_cache_reuses_unchanged_sentences(tmp_path: Path) -> None:
    synth = FakeSentenceSynth()
    synth.engine_id = "fake|v1"
    synth.lang = "en"
    asyncio.run(synth("One here. Two here. Three here.", "v1", tmp_path / "a.mp3"))
    assert len(synth.rendered) == 3
    assert len(list((tmp_path / "sentences").glob("*.f32"))) == 3
    synth.rendered.clear()
    cues = asyncio.run(synth("One here. Two changed! Three here.", "v1", tmp_path / "b.mp3"))
    assert synth.rendered == [("Two changed!", "v1")]
    assert [c[2] for c in cues] == ["One here.", "Two changed!", "Three here."]
    # another engine setting -> nothing reused
    synth.rendered.clear()
    synth.engine_id = "fake|v2"
    asyncio.run(synth("One here.", "v1", tmp_path / "c.mp3"))
    assert synth.rendered == [("One here.", "v1")]


def test_sentence_cache_off_without_engine_id(tmp_path: Path) -> None:
    synth = FakeSentenceSynth()
    asyncio.run(synth("One here.", "v1", tmp_path / "a.mp3"))
    asyncio.run(synth("One here.", "v1", tmp_path / "a.mp3"))
    assert len(synth.rendered) == 2
    assert not (tmp_path / "sentences").exists()


def test_post_filter_keeps_length(tmp_path: Path) -> None:
    synth = FakeSentenceSynth()
    synth.post_filter = voices.CHATTERBOX_POSTFX
    out = tmp_path / "fx.mp3"
    cues = asyncio.run(synth("A first sentence. And a second one.", "v", out))
    assert tts.probe_duration(out) == pytest.approx(cues[-1][1], abs=0.08)


def test_trim_silence() -> None:
    silence = struct.pack(f"<{SR}f", *([0.0] * SR))
    tone = _tone(0.5)
    out = voices.trim_silence(silence + tone + silence, SR, keep=0.05)
    assert len(out) / 4 / SR == pytest.approx(0.6, abs=0.02)
    assert voices.trim_silence(silence, SR) == silence  # all quiet: untouched
    assert voices.trim_silence(b"", SR) == b""


# --- reference clip --------------------------------------------------------------------


def _ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def _loudness(path: Path) -> float:
    err = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128",
         "-f", "null", "-"], capture_output=True, text=True, check=True,
    ).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", err)[-1])


def test_prepare_reference(tmp_path: Path) -> None:
    src = tmp_path / "raw.wav"
    # 1 s silence + 2 s "voice" (tone + noise) + 1.5 s silence, 44.1 kHz stereo
    _ffmpeg(
        "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=44100:duration=2",
        "-f", "lavfi", "-i", "anoisesrc=color=pink:amplitude=0.01:sample_rate=44100:duration=2",
        "-filter_complex",
        "[0][1]amix=inputs=2:normalize=0,volume=0.5,adelay=1000|1000,apad=pad_dur=1.5,"
        "aformat=channel_layouts=stereo",
        "-ar", "44100", str(src),
    )
    before = src.read_bytes()
    dst = voices.prepare_reference(src, tmp_path / "voice" / "ref.wav")
    assert src.read_bytes() == before  # original untouched
    info = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=sample_rate,channels:format=duration",
         "-of", "json", str(dst)], capture_output=True, text=True, check=True,
    ).stdout
    meta = json.loads(info)
    assert meta["streams"][0]["sample_rate"] == "24000"
    assert meta["streams"][0]["channels"] == 1
    assert float(meta["format"]["duration"]) == pytest.approx(2.0, abs=0.35)
    assert _loudness(dst) == pytest.approx(voices.REF_LOUDNESS, abs=1.5)
    assert not list(dst.parent.glob("*.part*"))


def test_prepare_reference_errors(tmp_path: Path) -> None:
    with pytest.raises(voices.VoiceError, match="not found"):
        voices.prepare_reference(tmp_path / "missing.wav", tmp_path / "out.wav")
    src = tmp_path / "a.wav"
    _ffmpeg("-f", "lavfi", "-i", "sine=duration=1", str(src))
    with pytest.raises(voices.VoiceError, match="differ"):
        voices.prepare_reference(src, src)
    silent = tmp_path / "silent.wav"
    _ffmpeg("-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "2", str(silent))
    with pytest.raises(voices.VoiceError, match="nothing left"):
        voices.prepare_reference(silent, tmp_path / "out.wav")


def test_missing_reference_is_a_clear_error(tmp_path: Path) -> None:
    cfg = VoiceConfig("chatterbox", "narrator", reference_wav=tmp_path / "nope.wav")
    with pytest.raises(voices.MissingReferenceError) as err:
        make_synthesizer(cfg, "en")
    msg = str(err.value)
    assert "nope.wav" in msg and "prepare_reference" in msg
    assert "edge:en-US-AndrewMultilingualNeural" in msg


def test_build_tracks_does_not_fall_back_silently(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    missing = VoiceConfig("chatterbox", "narrator", reference_wav=tmp_path / "nope.wav")
    monkeypatch.setitem(DEFAULT_VOICES, "en", missing)
    episode = _episode(tmp_path / "ep")
    with pytest.raises(voices.MissingReferenceError):
        tts.build_tracks(episode, tmp_path / "out", langs=["en"])
    assert not (tmp_path / "out" / "audio_en.m4a").exists()


# --- sentence splitting and joining ------------------------------------------------


def test_split_sentences() -> None:
    text = (
        "It moves 3.5 million cubic meters! There, frigid water sinks. "
        "¿Sabías esto? «Sí.» Done"
    )
    assert split_sentences(text) == [
        "It moves 3.5 million cubic meters!",
        "There, frigid water sinks.",
        "¿Sabías esto?",
        "«Sí.»",
        "Done",
    ]
    assert split_sentences("  ") == []
    assert split_sentences("Saniyede 3.000 metre. İzlanda ile Grönland.") == [
        "Saniyede 3.000 metre.",
        "İzlanda ile Grönland.",
    ]


def test_join_sentences_timing() -> None:
    pcm, cues = join_sentences(["a", "b", "c"], [_tone(1.0), _tone(0.5), _tone(0.25)], SR, 0.3)
    assert len(pcm) == round((1.0 + 0.5 + 0.25 + 2 * 0.3) * SR) * 4
    assert cues == [
        (0.0, 1.0, "a"),
        pytest.approx((1.3, 1.8, "b")),
        pytest.approx((2.1, 2.35, "c")),
    ]
    with pytest.raises(ValueError):
        join_sentences(["a"], [b"\0\0"], SR)
    with pytest.raises(ValueError):
        join_sentences(["a", "b"], [b""], SR)


def test_sentence_synth_writes_mp3_with_cues(tmp_path: Path) -> None:
    synth = FakeSentenceSynth()
    out = tmp_path / "x.mp3"
    text = "First sentence here. Second one! Third?"
    cues = asyncio.run(synth(text, "v1", out))
    assert [s for s, _ in synth.rendered] == split_sentences(text)
    assert {v for _, v in synth.rendered} == {"v1"}
    assert [c[2] for c in cues] == split_sentences(text)
    expected = sum(0.01 * len(s) for s in split_sentences(text)) + 2 * synth.pause
    assert cues[-1][1] == pytest.approx(expected, abs=1e-3)
    assert tts.probe_duration(out) == pytest.approx(expected, abs=0.08)


# --- build_tracks with configured engines --------------------------------------------


def _episode(folder: Path) -> Episode:
    data = make_episode_dict()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "episode.json").write_text(json.dumps(data), encoding="utf-8")
    return load_episode(folder)


def test_build_tracks_uses_configured_engines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    created: dict[str, FakeSentenceSynth] = {}

    def fake_factory(cfg: VoiceConfig, lang: str) -> FakeSentenceSynth:
        created[lang] = FakeSentenceSynth()
        return created[lang]

    for engine in voices.ENGINES:
        monkeypatch.setitem(voices._FACTORIES, engine, fake_factory)
    episode = _episode(tmp_path / "ep")
    table = {
        "en": VoiceConfig("kokoro", "am_michael"),
        "tr": VoiceConfig("edge", "tr-TR-AhmetNeural", speed=1.05),
    }
    tracks = tts.build_tracks(episode, tmp_path / "out", langs=["en", "tr"], voices=table)
    assert {v for _, v in created["en"].rendered} == {"am_michael"}
    assert {v for _, v in created["tr"].rendered} == {"tr-TR-AhmetNeural"}
    lengths = [tts.probe_duration(tracks.audio[lang]) for lang in ("en", "tr")]
    assert abs(lengths[0] - lengths[1]) <= 0.05
    work = tmp_path / "out" / "tts"
    assert list(work.glob("kokoro-am_michael-*.mp3"))
    assert list(work.glob("edge-tr-TR-AhmetNeural-*.mp3"))

    # same config -> cache hit; different speed -> re-synthesized
    created.clear()
    tts.build_tracks(episode, tmp_path / "out", langs=["en", "tr"], voices=table)
    assert all(not s.rendered for s in created.values())
    faster = {**table, "en": VoiceConfig("kokoro", "am_michael", speed=1.1)}
    tts.build_tracks(episode, tmp_path / "out", langs=["en", "tr"], voices=faster)
    assert created["en"].rendered and not created["tr"].rendered


def test_build_tracks_custom_synth_gets_configured_voice(tmp_path: Path) -> None:
    calls: list[str] = []
    fake = FakeSentenceSynth()

    async def synth(text: str, voice: str, out_mp3: Path) -> list[Cue]:
        calls.append(voice)
        return await fake(text, voice, out_mp3)

    episode = _episode(tmp_path / "ep")
    tts.build_tracks(
        episode, tmp_path / "out", langs=["en"], synth=synth,
        voices={"en": VoiceConfig("kokoro", "af_heart")},
    )
    assert set(calls) == {"af_heart"}


# --- real models (slow, need downloads) ------------------------------------------------


@pytest.mark.slow
def test_kokoro_smoke(tmp_path: Path) -> None:
    pytest.importorskip("kokoro")
    out = tmp_path / "k.mp3"
    synth = make_synthesizer(VoiceConfig("kokoro", "am_michael"), "en")
    cues = asyncio.run(synth("Hello there. This is a test!", "am_michael", out))
    assert len(cues) == 2
    assert tts.probe_duration(out) > 1.0


@pytest.mark.slow
def test_chatterbox_smoke(tmp_path: Path) -> None:
    pytest.importorskip("chatterbox")
    ref = Path.home() / "Masaüstü" / "BelgeselSesi.wav"
    if not ref.is_file():
        pytest.skip("reference clip missing")
    out = tmp_path / "c.mp3"
    synth = make_synthesizer(VoiceConfig("chatterbox", "clone", reference_wav=ref), "en")
    cues = asyncio.run(synth("Hello there.", "clone", out))
    assert cues and tts.probe_duration(out) > 0.5


# --- P14: chunked synthesis, variable pauses, cache mode ------------------------------

_LEAD, _TAIL, _INNER = 0.3, 0.4, 0.35  # silences the fake chunk engine produces


def _silence(seconds: float) -> bytes:
    return b"\0" * (round(seconds * SR) * 4)


def _speech_len(text: str) -> float:
    return voices.spoken_weight(text) / 12.0  # ~ normal narration pace


class FakeChunkSynth(SentenceSynth):
    """Renders every sentence of a call as a tone, 0.35 s apart, with silence
    before and after (like a real model).  ``truncate`` drops the last sentence
    of multi-sentence calls."""

    sample_rate = SR
    trim = True
    phrasing = PARAGRAPH_PHRASING

    def __init__(self, *, truncate: bool = False, flags: dict[str, bool] | None = None) -> None:
        self.calls: list[str] = []
        self.truncate = truncate
        self.flags = flags or {}

    def render(self, sentence: str, voice: str) -> bytes:
        self.calls.append(sentence)
        parts = split_sentences(sentence)
        if self.truncate and len(parts) > 1:
            parts = parts[:-1]
        body = _silence(_INNER).join(_tone(_speech_len(p)) for p in parts)
        return _silence(_LEAD) + body + _silence(_TAIL)

    def render_flags(self) -> dict[str, bool]:
        return dict(self.flags)


ITEM = (
    "When a giant star dies in a supernova, its core can collapse into a neutron star. "
    "Imagine a whole sun's mass, crushed into a ball about twenty kilometers across. "
    "The size of a city. NASA calls neutron stars some of the densest objects known. "
    "How dense? One sugar cube of it would weigh about a billion tons on Earth. "
    "Roughly a mountain, between two fingers."
)


def test_phrasing_validation_and_tag() -> None:
    assert PARAGRAPH_PHRASING.tag() == "ph220x3-varied"
    assert SENTENCE_PHRASING.tag() == "ph0x1-even"
    for bad in ({"max_chars": 301}, {"max_chars": 10}, {"max_sentences": 0}, {"pauses": "x"}):
        with pytest.raises(ValueError):
            Phrasing(**bad)


def test_split_pieces_boundaries_and_paragraphs() -> None:
    pieces = split_pieces("Is it hot? Yes, very. It melts lead!\n\nNew paragraph here.")
    assert [(p.text, p.sentence, p.boundary) for p in pieces] == [
        ("Is it hot?", 0, "question"),
        ("Yes, very.", 1, "period"),
        ("It melts lead!", 2, "paragraph"),
        ("New paragraph here.", 3, "end"),
    ]
    assert voices.boundary_kind('He said "stop."') == "period"
    assert voices.boundary_kind("Wait…") == "question"


def test_split_pieces_cuts_long_sentence_at_clauses() -> None:
    long = ", ".join(["this clause has about forty characters ok"] * 8) + "."
    pieces = split_pieces(f"{long} Short one.", max_chars=120)
    head = [p for p in pieces if p.sentence == 0]
    assert len(head) > 1 and all(len(p.text) <= 120 for p in head)
    assert {p.boundary for p in head[:-1]} == {"clause"}
    assert " ".join(p.text for p in head) == long
    assert split_pieces(long)[0].text == long  # max_chars 0: never cut


def test_group_pieces_limits() -> None:
    pieces = split_pieces(ITEM)
    chunks = group_pieces(pieces, 220, 3)
    assert [p for c in chunks for p in c] == pieces  # order kept, nothing lost
    for chunk in chunks:
        assert len(" ".join(p.text for p in chunk)) <= 220
        assert len({p.sentence for p in chunk}) <= 3
    assert len(chunks) < len(pieces)  # really grouped
    assert any(len(c) >= 2 for c in chunks)
    assert group_pieces(pieces, 0, 3) == [[p] for p in pieces]
    assert all(len(c) <= 1 for c in group_pieces(pieces, 220, 1))
    # never across a paragraph
    para = split_pieces("One here.\n\nTwo here. Three here.")
    assert [[p.text for p in c] for c in group_pieces(para, 220, 3)] == [
        ["One here."], ["Two here.", "Three here."]
    ]
    # a single piece longer than max_chars still gets its own chunk
    big = [Piece("x" * 250, 0, "end")]
    assert group_pieces(big, 220, 3) == [big]


def test_pause_bounds_by_punctuation_and_seeded() -> None:
    def target(text: str, kind: str, seed: int = 7) -> float:
        return pause_bounds(Piece(text, 0, kind), "varied", seed)[2]

    for kind, (lo, hi) in PAUSE_RANGES.items():
        values = [target(f"Sentence number {i}.", kind) for i in range(30)]
        assert all(lo <= v <= hi for v in values)
        assert len(set(values)) > 5  # jitter
    assert PAUSE_RANGES["clause"] == (0.15, 0.25)
    assert PAUSE_RANGES["period"][0] >= 0.35 and PAUSE_RANGES["period"][1] <= 0.5
    assert PAUSE_RANGES["question"] == (0.45, 0.6)
    assert PAUSE_RANGES["paragraph"][0] > PAUSE_RANGES["question"][1]
    # reproducible, position independent, seed dependent
    assert target("Same.", "period") == target("Same.", "period")
    assert any(target(f"S{i}.", "period", 1) != target(f"S{i}.", "period", 2) for i in range(5))
    assert pause_bounds(Piece("x.", 0, "period"), "even", even=0.25) == (0.25, 0.25, 0.25)
    assert pause_bounds(Piece("x.", 0, "end"), "varied") == (0.0, 0.0, 0.0)


def test_split_chunk_snaps_to_sentence_gaps() -> None:
    # sentence 1 has an inner comma pause (0.12 s) that must not be taken
    a1, comma, a2 = _tone(1.2), _silence(0.12), _tone(1.0)
    texts = ["First part of the sentence, and its second part.", "Then another sentence here.",
             "And the last one."]
    t2, t3 = _tone(_speech_len(texts[1])), _tone(_speech_len(texts[2]))
    pcm = _silence(0.3) + a1 + comma + a2 + _silence(0.42) + t2 + _silence(0.5) + t3 + _silence(0.4)
    x = np.frombuffer(pcm, dtype=np.float32)
    spans = split_chunk(x, SR, texts)
    s1_end = 0.3 + 1.2 + 0.12 + 1.0
    s2_start = s1_end + 0.42
    s3_start = s2_start + _speech_len(texts[1]) + 0.5
    truth = [(0.3, s1_end), (s2_start, s2_start + _speech_len(texts[1])),
             (s3_start, s3_start + _speech_len(texts[2]))]
    for (a, b), (ta, tb) in zip(spans, truth, strict=True):
        assert a / SR == pytest.approx(ta, abs=0.02)
        assert b / SR == pytest.approx(tb, abs=0.02)
    # no silence at all: spans still cover everything, contiguous
    flat = np.frombuffer(_tone(3.0), dtype=np.float32)
    spans = split_chunk(flat, SR, ["One two three.", "Four five six."])
    assert spans[0][0] == 0 and spans[-1][1] == len(flat) and spans[0][1] == spans[1][0]


def _gaps_between_cues(cues: list[Cue]) -> list[float]:
    return [b[0] - a[1] for a, b in zip(cues, cues[1:])]


def test_chunked_synth_cues_and_pauses(tmp_path: Path) -> None:
    synth = FakeChunkSynth()
    out = tmp_path / "x.mp3"
    cues = asyncio.run(synth(ITEM, "v", out))
    sentences = split_sentences(ITEM)
    assert len(synth.calls) < len(sentences)  # chunked
    assert all(len(c) <= 220 for c in synth.calls)
    assert [c[2] for c in cues] == sentences  # still one cue per sentence
    for (a, b, text) in cues:
        assert b - a == pytest.approx(_speech_len(text), abs=0.03)
    pieces = split_pieces(ITEM)
    for gap, piece in zip(_gaps_between_cues(cues), pieces, strict=False):
        lo, hi, _ = pause_bounds(piece, "varied")
        assert lo - 0.02 <= gap <= hi + voices.NATURAL_SLACK + 0.02, (gap, piece)
    # starts / ends with a breath, not the model's full lead-in / tail
    assert cues[0][0] == pytest.approx(voices.BREATH, abs=0.015)
    assert tts.probe_duration(out) == pytest.approx(cues[-1][1] + voices.BREATH, abs=0.08)
    # reproducible
    again = asyncio.run(FakeChunkSynth()(ITEM, "v", tmp_path / "y.mp3"))
    assert again == cues


def test_assemble_pause_between_separate_renders_is_seeded_target() -> None:
    synth = FakeChunkSynth()
    synth.phrasing = Phrasing(max_chars=0, max_sentences=1, pauses="varied")
    synth.pause_seed = 3
    text = "A first sentence here. Is this the second one? Third, with a twist!"
    pieces = split_pieces(text)
    x = np.frombuffer
    parts: list[voices._Part] = []
    for p in pieces:
        pcm = synth.render(p.text, "v")
        arr = x(pcm, dtype=np.float32)
        (a, b), = split_chunk(arr, SR, [p.text])
        parts.append(voices._Part(p, arr, a, b))
    _, cues = voices.assemble(parts, SR, "varied", seed=3)
    gaps = _gaps_between_cues(cues)
    expected = [pause_bounds(p, "varied", 3)[2] for p in pieces[:-1]]
    assert gaps == pytest.approx(expected, abs=0.012)
    assert expected[1] >= PAUSE_RANGES["question"][0]  # "?" pauses longer


def test_assemble_clamps_natural_pause() -> None:
    long_gap = _tone(1.0) + _silence(1.5) + _tone(1.0)
    short_gap = _tone(1.0) + _silence(0.1) + _tone(1.0)
    p0 = Piece("A sentence that ends here.", 0, "period")
    p1 = Piece("Another sentence follows it.", 1, "end")
    lo, hi = PAUSE_RANGES["period"]
    for pcm, want in ((long_gap, hi + voices.NATURAL_SLACK), (short_gap, lo)):
        arr = np.frombuffer(pcm, dtype=np.float32)
        parts = [voices._Part(p0, arr, 0, SR), voices._Part(p1, arr, len(arr) - SR, len(arr))]
        _, cues = voices.assemble(parts, SR, "varied")
        assert _gaps_between_cues(cues) == [pytest.approx(want, abs=0.002)]


def test_truncated_chunk_falls_back_to_sentences(tmp_path: Path) -> None:
    synth = FakeChunkSynth(truncate=True)
    synth.engine_id = "fake|trunc"
    synth.lang = "en"
    cues = asyncio.run(synth(ITEM, "v", tmp_path / "t.mp3"))
    sentences = split_sentences(ITEM)
    assert [c[2] for c in cues] == sentences
    for (a, b, text) in cues:
        assert b - a == pytest.approx(_speech_len(text), abs=0.03)
    # every multi-sentence chunk was retried sentence by sentence
    singles = [c for c in synth.calls if len(split_sentences(c)) == 1]
    assert set(sentences) <= set(singles)


def test_forced_eos_with_rushed_last_sentence_is_suspicious(tmp_path: Path) -> None:
    ref = tmp_path / "ref.wav"
    ref.write_bytes(b"RIFF")
    cb = voices.ChatterboxSynth("en", ref, seed=1)
    assert cb.phrasing == PARAGRAPH_PHRASING and cb.trim and cb.pause_seed == 1
    texts = ["The first sentence is rather long.", "The second sentence is long too."]
    arr = np.zeros(10 * SR, dtype=np.float32)

    def parts(last_seconds: float) -> list[voices._Part]:
        n0 = round(_speech_len(texts[0]) * SR)
        gap = round(0.4 * SR)
        return [
            voices._Part(Piece(texts[0], 0, "period"), arr, 0, n0),
            voices._Part(Piece(texts[1], 1, "end"), arr, n0 + gap, n0 + gap + round(last_seconds * SR)),
        ]

    normal = parts(_speech_len(texts[1]))
    rushed = parts(_speech_len(texts[1]) / 1.8)
    assert not cb.suspicious(normal, {"forced_eos": True})
    assert not cb.suspicious(rushed, {"forced_eos": False})
    assert cb.suspicious(rushed, {"forced_eos": True})


def test_render_flags_are_cached(tmp_path: Path) -> None:
    synth = FakeChunkSynth(flags={"forced_eos": True})
    synth.engine_id = "fake|flags"
    synth.lang = "en"
    seen: list[dict[str, bool]] = []
    orig = synth.suspicious

    def spy(parts: Sequence[voices._Part], flags: Mapping[str, bool]) -> bool:
        seen.append(dict(flags))
        return orig(parts, flags)

    synth.suspicious = spy  # type: ignore[method-assign]
    asyncio.run(synth("One sentence here. Two sentence here.", "v", tmp_path / "a.mp3"))
    synth.flags = {}
    synth.calls.clear()
    asyncio.run(synth("One sentence here. Two sentence here.", "v", tmp_path / "b.mp3"))
    assert synth.calls == []  # cache hit
    assert seen == [{"forced_eos": True}, {"forced_eos": True}]


def test_cache_keys_include_phrasing(tmp_path: Path) -> None:
    key = voices.sentence_cache_key
    base = key("Hi there.", "n", "en", "e", "ph0x1-even")
    assert base != key("Hi there.", "n", "en", "e", "ph220x3-varied")
    assert base != key("Hi there.", "n", "en", "e")
    # pre-P14 cache entries (version 1, trimmed PCM) are never read
    old = __import__("hashlib").sha256("\0".join(("1", "en", "n", "e", "Hi there.")).encode())
    assert key("Hi there.", "n", "en", "e") != old.hexdigest()

    ref = tmp_path / "ref.wav"
    ref.write_bytes(b"one")
    a = VoiceConfig("chatterbox", "n", reference_wav=ref, seed=1)
    b = VoiceConfig("chatterbox", "n", reference_wav=ref, seed=1, phrasing=SENTENCE_PHRASING)
    c = VoiceConfig("chatterbox", "n", reference_wav=ref, seed=1,
                    phrasing=Phrasing(pauses="even"))
    assert len({a.cache_id(), b.cache_id(), c.cache_id()}) == 3
    assert "ph220x3-varied" in a.cache_id()
    # the segment mp3 cache in tts follows the engine id
    assert tts.cache_key("T.", "n", a.cache_id()) != tts.cache_key("T.", "n", b.cache_id())
    # per-synth sentence files differ by mode
    s1, s2 = FakeChunkSynth(), FakeChunkSynth()
    s2.phrasing = SENTENCE_PHRASING
    assert s1.sentence_path("x.", "v", tmp_path) != s2.sentence_path("x.", "v", tmp_path)
    # the factory hands the configured phrasing to the engine
    cb = make_synthesizer(b, "en")
    assert isinstance(cb, voices.ChatterboxSynth) and cb.phrasing == SENTENCE_PHRASING


def test_narrator_presets() -> None:
    assert voices.NARRATOR_PRESET == "N"
    p = voices.NARRATOR_PRESETS["P"]
    assert (p.exaggeration, p.cfg_weight, p.temperature) == (0.65, 0.3, 0.8)  # P11 "B"
    n = voices.NARRATOR_PRESETS["N"]
    assert (n.exaggeration, n.cfg_weight, n.temperature) == (0.6, 0.0, 0.8)  # A/B "b2_cfg0"
    en = DEFAULT_VOICES["en"]
    assert en == voices.narrator_config("N")
    assert en.phrasing == PARAGRAPH_PHRASING and en.seed == 1907
    q = voices.narrator_config("Q", SENTENCE_PHRASING)
    assert (q.exaggeration, q.cfg_weight, q.temperature) == (0.8, 0.4, 0.85)
    assert q.phrasing == SENTENCE_PHRASING
    assert set(voices.NARRATOR_PRESETS) == {"P", "Q", "R", "N", *voices.STORY_PRESETS}


def test_built_episodes_keep_their_narrator() -> None:
    """ep002-ep064 (built, queued, published, Advent) keep "Q": same cache ids, no re-synthesis.
    ep001 was never published and is rewritten as a new video, so it takes "N"."""
    assert voices.LEGACY_PRESET == "Q" and voices.LEGACY_LAST_EPISODE == 64
    assert voices.NEW_VOICE_EPISODES == frozenset({1})
    for ep in ("ep002", "ep037", "ep064", "ep006-r01", "ep064-r10"):
        assert voices.preset_for(ep) == "Q"
    for ep in ("ep001", "ep001-r03", "ep065", "ep120", "ep065-r01", None, "custom"):
        assert voices.preset_for(ep) == "N"
    old = voices.resolve_voices(None, ["en"], "ep037")["en"]
    assert old == voices.narrator_config("Q")
    assert voices.resolve_voices(None, ["en"], "ep065")["en"] == DEFAULT_VOICES["en"]
    assert old.cache_id() != DEFAULT_VOICES["en"].cache_id()
    assert voices.preset_marker("Q") in old.cache_id()
    assert voices.preset_marker("N") not in old.cache_id()
    custom = voices.VoiceConfig("edge", "en-US-AndrewNeural")
    assert voices.resolve_voices({"en": custom}, ["en"], "ep037")["en"] == custom


def test_split_chunk_finds_slow_emphatic_last_sentence() -> None:
    # real case (ep002 intro): "Number ten." is spoken twice as slowly as its
    # share, so its border lies ~0.6 s before the proportional estimate
    texts = ["This is OmniFacts, where every fact is backed by real science.",
             "Today: ten terrifying space facts, straight from NASA.", "Number ten."]
    pcm = (_silence(0.04) + _tone(3.77) + _silence(0.63) + _tone(1.0) + _silence(0.2)
           + _tone(2.0) + _silence(0.25) + _tone(1.4) + _silence(0.5))
    x = np.frombuffer(pcm, dtype=np.float32)
    spans = split_chunk(x, SR, texts)
    assert spans[2][0] / SR == pytest.approx(0.04 + 3.77 + 0.63 + 1.0 + 0.2 + 2.0 + 0.25, abs=0.02)
    assert spans[1][0] / SR == pytest.approx(0.04 + 3.77 + 0.63, abs=0.02)


def test_story_pauses_are_longer_than_varied() -> None:
    for kind in ("clause", "period", "question", "paragraph"):
        lo, hi, target = pause_bounds(Piece("A line.", 0, kind), "story", 3)
        assert (lo, hi) == voices.STORY_PAUSE_RANGES[kind] and lo <= target <= hi
        assert lo > voices.PAUSE_RANGES[kind][0]


def test_story_config_uses_story_preset_and_phrasing(tmp_path: Path) -> None:
    cfg = voices.story_config("S2")
    p = voices.STORY_PRESETS["S2"]
    assert (cfg.exaggeration, cfg.cfg_weight, cfg.temperature) == (
        p.exaggeration, p.cfg_weight, p.temperature)
    assert cfg.phrasing == voices.STORY_PHRASING
    cid = cfg.cache_id()
    assert voices.story_engine_marker("S2") in cid
    assert cid.endswith(voices.STORY_PHRASING.tag())
    assert voices.story_engine_marker("S2") not in voices.narrator_config().cache_id()
    with pytest.raises(ValueError, match="story preset"):
        voices.story_config("Q")
