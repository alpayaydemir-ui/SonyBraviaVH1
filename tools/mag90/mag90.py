"""90s Magazine Quiz: one template for a whole series of vertical Shorts (first batch ep083-ep096).

A spec (tools/mag90/specs/epNNN.json) holds everything for one episode: the narration, the
on-screen quiz / Then-vs-Now data, sources and YouTube metadata. From it this script makes
episodes/epNNN/episode.json ("build": "external") and, in a work folder, the narration,
the timeline, the audio mix and the staged web page that the renderer turns into video.

kinds: "quiz" (hook, intro, q1/a1 .. q5/a5, cta: a countdown pause after every question)
       "tvn"  (hook, intro, p1 .. pN, cta: "Then vs Now" split pages)

usage (work folder = $MAG90_WORK, default ./out/mag90):
  python tools/mag90/mag90.py episode ep083 [...]   write episodes/<ep>/episode.json
  python tools/mag90/mag90.py vo ep083 [...]        Chatterbox narrator + Whisper check (needs chatterbox)
  python tools/mag90/mag90.py timeline ep083        place the voiced lines -> web/<ep>/timeline.json
  python tools/mag90/mag90.py mix ep083             synthesized music bed + SFX + voice -> build/<ep>/mix.wav
  python tools/mag90/mag90.py stage ep083 FONTS     web/<ep>/ (index.html, mag.js, spec.json, fonts/)
build.sh runs timeline -> mix -> stage -> loudness -> render -> mux; qc.py checks the result.
"""
from __future__ import annotations

import difflib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SPECS = HERE / "specs"
WORK = Path(os.environ.get("MAG90_WORK", REPO / "out" / "mag90"))

SERIES = "90s Magazine Quiz"
PLAYLIST = "90s Magazine Quiz: Retro Facts, Then vs Now"
PAUSE = 1.6   # countdown after each quiz question (s)
LEAD, GAP, CTA_GAP, TAIL_END = 0.25, 0.30, 0.45, 2.6

DESC = {
    "en": ("📚 Sources:", "Animation drawn entirely in code. Narration voice is AI-generated.",
           "🔔 Follow for the next issue: https://www.youtube.com/@OmniFacts_1907?sub_confirmation=1"),
    "es": ("📚 Fuentes:", "Animación dibujada íntegramente con código. La voz del narrador es generada por IA.",
           "🔔 Síguenos para el próximo número: https://www.youtube.com/@OmniFacts_1907?sub_confirmation=1"),
    "pt": ("📚 Fontes:", "Animação desenhada inteiramente em código. A voz do narrador é gerada por IA.",
           "🔔 Siga para a próxima edição: https://www.youtube.com/@OmniFacts_1907?sub_confirmation=1"),
}
HASHTAGS = "#90s #nostalgia #quiz #shorts"


def load_spec(ep: str) -> dict:
    return json.loads((SPECS / f"{ep}.json").read_text(encoding="utf-8"))


def narration(spec: dict) -> list[tuple[str, str]]:
    """Narration lines in order as (segment id, text)."""
    segs = [("hook", spec["hook"]), ("intro", spec["intro"])]
    if spec["kind"] == "quiz":
        for i, q in enumerate(spec["qs"], 1):
            segs += [(f"q{i}", q["q"]), (f"a{i}", q["a"])]
    elif spec["kind"] == "tvn":
        segs += [(f"p{i}", p["say"]) for i, p in enumerate(spec["pairs"], 1)]
    else:
        raise ValueError(f"{spec['id']}: unknown kind {spec['kind']!r}")
    return segs + [("cta", spec["cta"])]


def body_text(spec: dict) -> str:
    return " ".join(t for sid, t in narration(spec) if sid not in ("hook", "intro", "cta"))


def description(spec: dict, lang: str) -> str:
    head, credit, follow = DESC[lang]
    srcs = "\n".join(spec["sources"])
    return (f"{SERIES} #{spec['issue']} · {spec['blurb'][lang]}\n\n{head}\n{srcs}\n\n{credit}\n\n"
            f"{follow}\n\n{HASHTAGS}")


def episode_dict(spec: dict) -> dict:
    """episode.json for an external vertical Short (same layout as the ep073 batch)."""
    return {
        "id": spec["id"], "topic": spec["topic"], "format": "short", "build": "external",
        "title": spec["title"],
        "description": {lang: description(spec, lang) for lang in ("en", "es", "pt")},
        "tags": {"en": spec["tags"]},
        "playlist": PLAYLIST,
        "hook": {"en": spec["hook"]},
        "intro": {"en": spec["intro"]},
        "items": [{"rank": 1, "headline": {"en": spec["headline"]}, "text": {"en": body_text(spec)},
                   "source": spec["source"]}],
        "outro": {"en": spec["cta"]},
    }


def write_episode(ep: str) -> Path:
    out = REPO / "episodes" / ep / "episode.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(episode_dict(load_spec(ep)), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


# ---------------------------------------------------------------- narration (Chatterbox) ---
_norm = lambda w: re.sub(r"[^a-z0-9']", "", w.lower().replace("’", "'"))  # noqa: E731


_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def _say(n: int) -> list[str]:
    """English words for 0..999999 (years 1100-1999 / 2010-2099 read as 'nineteen ninety')."""
    if n < 20: return [_ONES[n]]
    if n < 100: return [_TENS[n // 10]] + ([_ONES[n % 10]] if n % 10 else [])
    if 1100 <= n < 2000 or 2010 <= n < 2100:
        hi, lo = divmod(n, 100)
        return _say(hi) + (["hundred"] if lo == 0 else (["oh"] if lo < 10 else []) + _say(lo))
    if n < 1000: return [_ONES[n // 100], "hundred"] + (_say(n % 100) if n % 100 else [])
    return _say(n // 1000) + ["thousand"] + (_say(n % 1000) if n % 1000 else [])


def spoken_tokens(text: str) -> list[str]:
    """Words as they would be spoken: '$1.88' -> one eighty eight, '2%' -> two percent, hyphens split.
    Whisper writes numbers as digits and the scripts as words; both sides go through this."""
    t = text.lower().replace("’", "'")
    t = re.sub(r"(\d) ([.,]\d)", r"\1\2", t)                 # Whisper's '4 .75' / '130 ,000'
    t = re.sub(r"(\d),(\d{3})", r"\1\2", t).replace("%", " percent").replace("$", " ")
    t = re.sub(r"(\d+)s\b", r"\1", t)                          # 1990s -> 1990
    t = re.sub(r"\b(twent|thirt|fort|fift|sixt|sevent|eight|ninet)ies\b", r"\1y", t)  # twenties -> twenty
    out: list[str] = []
    for tok in re.split(r"[\s\-–—/]+", t):
        m = re.fullmatch(r"\W*(\d+)(?:\.(\d+))?\W*", tok)
        if m and int(m.group(1)) < 10**6:
            out += _say(int(m.group(1)))
            if m.group(2): out += _say(int(m.group(2)))      # 1.88 -> one eighty eight; 2.5 -> two five
            continue
        w = _norm(tok)
        if w: out.append(w)
    return [w for w in out if w not in ("a", "and", "point", "dollar", "dollars", "cents", "oh")]


def asr_ratio(script: str, words: list[str]) -> float:
    return difflib.SequenceMatcher(None, spoken_tokens(script), spoken_tokens(" ".join(words))).ratio()


def cmd_vo(eps: list[str]) -> None:
    """Voice every line with the channel narrator (voices.narrator_config, preset N) and check it
    with Whisper (faster-whisper base.en). Existing mp3s are kept: delete one to re-voice it;
    VO_SEED=<n> changes the take."""
    import asyncio
    import tempfile
    from dataclasses import replace

    sys.path.insert(0, str(REPO / "src"))
    from omnifacts import voices  # noqa: PLC0415
    vo = WORK / "vo"; vo.mkdir(parents=True, exist_ok=True)
    jobs = [(f"{ep}_{sid}", text) for ep in eps for sid, text in narration(load_spec(ep))]

    async def synth() -> None:
        cfg = voices.narrator_config()
        if os.environ.get("VO_SEED"):
            cfg = replace(cfg, seed=int(os.environ["VO_SEED"]))
        syn = voices.make_synthesizer(cfg, "en")
        for key, text in jobs:
            mp3 = vo / f"{key}.mp3"
            if not mp3.exists():
                await syn(text, "narrator", mp3)
                print("voiced", key, flush=True)
    asyncio.run(synth())

    import soundfile as sf  # noqa: PLC0415
    from faster_whisper import WhisperModel  # noqa: PLC0415
    model = WhisperModel("base.en", device="cpu", compute_type="int8")
    bad = []
    for key, text in jobs:
        with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:  # 0.6 s of silence each side
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(vo / f"{key}.mp3"), "-af",
                            "adelay=600:all=1,apad=pad_dur=0.6", "-ar", "16000", "-ac", "1", tmp.name], check=True)
            audio, _ = sf.read(tmp.name, dtype="float32")
            res, _ = model.transcribe(audio, word_timestamps=True, beam_size=5, language="en")
            words = [dict(w=w.word, s=w.start - .6, e=w.end - .6) for r in res for w in r.words]
        ratio = asr_ratio(text, [w["w"] for w in words])
        hyp = " ".join(w["w"].strip() for w in words)
        (vo / f"{key}.asr.json").write_text(json.dumps(dict(ratio=ratio, words=words, hyp=hyp)))
        if ratio < .9:
            bad.append((key, round(ratio, 2), hyp))
    print("CHECK", "all ok" if not bad else json.dumps(bad, ensure_ascii=False))


# ---------------------------------------------------------------- timeline ---
def _dur(p: Path) -> float:
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                                capture_output=True, text=True, check=True).stdout)


def gap_after(sid: str) -> float:
    """Silence after a line: the countdown after a question, a breath elsewhere."""
    return PAUSE if re.fullmatch(r"q\d+", sid) else GAP


def last_spoken_word(script: str, words: list[str]) -> int:
    """Index of the Whisper word that ends the script; words after it are Chatterbox's trailing noises.
    Compared as spoken tokens, so '1990' matches 'Nineteen ninety'."""
    a = spoken_tokens(script); b: list[str] = []; owner: list[int] = []
    for i, w in enumerate(words):
        toks = spoken_tokens(w); b += toks; owner += [i] * len(toks)
    blocks = [x for x in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks() if x.size]
    if not blocks:
        return len(words) - 1
    end_b = blocks[-1].b + blocks[-1].size - 1 + (len(a) - (blocks[-1].a + blocks[-1].size))
    return owner[min(end_b, len(owner) - 1)]


def align(script: list[str], hw: list[dict], start: float, length: float) -> list[tuple[float, float]]:
    """Times for each script word from the Whisper words (unmatched words interpolated)."""
    a = [_norm(w) for w in script]; b = [_norm(w["w"]) for w in hw]
    times: list = [None] * len(script)
    for blk in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            w = hw[blk.b + k]; times[blk.a + k] = (w["s"] - start, w["e"] - start)
    known = [(k, v) for k, v in enumerate(times) if v]
    for k in range(len(times)):
        if times[k] is None:
            prev = max((p for p in known if p[0] < k), default=(-1, (0.0, 0.0)), key=lambda p: p[0])
            nxt = min((p for p in known if p[0] > k), default=(len(times), (length, length)), key=lambda p: p[0])
            s0 = prev[1][1] + (nxt[1][0] - prev[1][1]) * (k - prev[0]) / (nxt[0] - prev[0])
            times[k] = (s0, s0 + 0.2)
    return times


def cmd_timeline(ep: str) -> dict:
    spec = load_spec(ep); vo = WORK / "vo"; outv = WORK / "build" / ep / "voice"; outv.mkdir(parents=True, exist_ok=True)
    t = LEAD; segs: list[dict] = []; words: list[dict] = []
    for sid, text in narration(spec):
        key = f"{ep}_{sid}"; asr = json.loads((vo / f"{key}.asr.json").read_text())
        hw = [w for w in asr["words"] if _norm(w["w"])]
        script = text.split()
        last = last_spoken_word(text, [w["w"] for w in hw])   # drop trailing noises
        end = min(_dur(vo / f"{key}.mp3"), hw[last]["e"] + 0.12); start = max(0.0, hw[0]["s"] - 0.08)
        wav = outv / f"{sid}.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(vo / f"{key}.mp3"), "-ss", f"{start:.3f}", "-to", f"{end:.3f}",
                        "-af", f"afade=t=out:st={end - start - 0.04:.3f}:d=0.04", "-ar", "48000", "-ac", "1", str(wav)], check=True)
        if sid == "cta":
            t += CTA_GAP - GAP
        length = end - start
        segs.append(dict(id=sid, start=round(t, 3), end=round(t + length, 3), text=text, wav=str(wav)))
        for w, (s0, e0) in zip(script, align(script, hw, start, length)):
            words.append(dict(w=w, s=round(t + s0, 3), e=round(t + e0, 3), seg=sid))
        t += length + gap_after(sid)
    dur = segs[-1]["start"] + max(TAIL_END, segs[-1]["end"] - segs[-1]["start"] + 1.0)
    tl = dict(ep=ep, dur=round(dur, 3), pause=PAUSE, segs=segs, words=words)
    out = WORK / "web" / ep; out.mkdir(parents=True, exist_ok=True)
    (out / "timeline.json").write_text(json.dumps(tl, indent=1))
    print(ep, f"dur {dur:.2f}s", " ".join(f"{s['id']} {s['start']:.1f}" for s in segs))
    return tl


# ---------------------------------------------------------------- mix ---
def cmd_mix(ep: str) -> None:
    """Narration + a synthesized retro music bed + SFX (all generated here, no samples)."""
    import numpy as np  # noqa: PLC0415
    spec = load_spec(ep); tl = json.loads((WORK / "web" / ep / "timeline.json").read_text())
    SR = 48000; N = int((tl["dur"] + 0.3) * SR); n_ep = int(ep[2:])
    music = np.zeros((N, 2)); fx = np.zeros((N, 2)); voice = np.zeros(N); rng = np.random.default_rng(n_ep)
    tt = lambda d: np.arange(int(d * SR)) / SR  # noqa: E731
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)  # noqa: E731

    def env(n, a=.005, r=.08):
        e = np.ones(n); A = min(int(a * SR), n); e[:A] = np.linspace(0, 1, A)
        R = min(int(r * SR), n); e[n - R:] *= np.linspace(1, 0, R); return e

    def put(buf, t0, sig, pan=0.):
        i = int(t0 * SR)
        if i >= len(buf) or len(sig) == 0 or i < 0: return
        sig = sig[:len(buf) - i]
        if buf.ndim == 2:
            buf[i:i + len(sig), 0] += sig * (1 - max(0, pan)); buf[i:i + len(sig), 1] += sig * (1 + min(0, pan))
        else:
            buf[i:i + len(sig)] += sig

    def square(m, d=.16):
        t = tt(d); return np.sign(np.sin(2 * np.pi * hz(m) * t)) * .22 * env(len(t), .002, .05)
    def layer(*xs):   # sum sounds of different lengths
        o = np.zeros(max(len(x) for x in xs))
        for x in xs: o[:len(x)] += x
        return o
    def bell(m, d=.8):
        t = tt(d); return np.sin(2 * np.pi * hz(m) * t + 1.5 * np.sin(2 * np.pi * hz(m) * 2 * t) * np.exp(-t * 5)) * np.exp(-t * 4)
    def marimba(m, d=.5):
        t = tt(d); f = hz(m); return (np.sin(2 * np.pi * f * t) + .25 * np.sin(2 * np.pi * f * 4 * t) * np.exp(-t * 30)) * np.exp(-t * 7)
    def saw(m, d=.22):   # soft detuned synth stab
        t = tt(d); f = hz(m); return sum(((t * f * k) % 1 * 2 - 1) for k in (1, 1.006)) * .14 * env(len(t), .004, .08) * np.exp(-t * 6)
    def bass(m, d=.36):
        t = tt(d); ph = 2 * np.pi * hz(m) * t; return (np.sin(ph) + .3 * np.sin(2 * ph)) * env(len(t), .005, .08) * np.exp(-t * 2.5)
    def kick():
        t = tt(.22); return np.sin(2 * np.pi * (48 + 90 * np.exp(-t * 30)) * t) * np.exp(-t * 15)
    def snare():
        t = tt(.16); return (rng.standard_normal(len(t)) * .5 + np.sin(2 * np.pi * 190 * t) * .4) * np.exp(-t * 26)
    def hat():
        t = tt(.05); n = rng.standard_normal(len(t)); return (n - np.convolve(n, np.ones(4) / 4, mode="same")) * np.exp(-t * 90) * .5
    # —— SFX ——
    def whoosh(d=.4):
        n = rng.standard_normal(int(d * SR)); t = tt(d); lp = np.convolve(n, np.ones(24) / 24, mode="same")
        return (n - lp) * np.sin(np.pi * t / d) ** 2 * .3
    def glitch(d=.22):   # VHS tracking crackle
        t = tt(d); n = rng.standard_normal(len(t)) * (rng.random(len(t)) > .6)
        return (n * .35 + np.sign(np.sin(2 * np.pi * 60 * t)) * .08) * env(len(t), .002, .05)
    def tick():
        t = tt(.05); return np.sin(2 * np.pi * 2200 * t) * np.exp(-t * 120) * .6
    def ding():
        return layer(bell(88, 1.0) * .45, bell(95, .8) * .2)
    def pop():
        t = tt(.12); return np.sin(2 * np.pi * (300 + 900 * t / .12) * t) * np.exp(-t * 35) * .6
    def stamp():
        return layer(kick() * .8, snare() * .3)

    inst = [square, bell, marimba, saw][n_ep % 4]
    key = [57, 60, 62, 64, 65, 55, 59][n_ep % 7]; prog = [[0, 5, 7, 5], [0, 9, 5, 7], [0, 7, 9, 5], [0, 5, 9, 7]][n_ep % 4]
    bpm = 112 + (n_ep * 7) % 18; beat = 60 / bpm; t = 0.0; k = 0; end_music = tl["dur"] - .2
    while t < end_music:   # 4-chord loop: arpeggio on eighths, bass + kick/snare backbeat, hats
        step = prog[(k // 8) % 4]; root = key + step
        tri = [0, 3, 7] if step in (9, 2, 4) else [0, 4, 7]
        note = root + [tri[0], tri[1], tri[2], 12, tri[2], tri[1], tri[0], tri[1]][k % 8]
        put(music, t, inst(note) * .2, pan=.3 if k % 2 else -.3)
        if k % 4 == 0: put(music, t, bass(root - 24) * .32); put(music, t, kick() * .2)
        if k % 8 == 4: put(music, t, snare() * .12)
        put(music, t, hat() * .25, pan=.2)
        t += beat / 2; k += 1
    put(music, end_music - 1.0, inst(key + 12, 1.0) * .3)
    fade = np.ones(N); i0 = int((tl["dur"] - .9) * SR)
    if N > i0: fade[i0:] = np.linspace(1, 0, N - i0)
    music *= fade[:, None]

    segs = {s["id"]: s for s in tl["segs"]}
    for s in tl["segs"]:
        if s["id"] != "hook": put(fx, s["start"] - .25, glitch() * .5)
        if s["id"] == "hook": put(fx, .05, stamp() * .5)
    if spec["kind"] == "quiz":
        for i in range(1, len(spec["qs"]) + 1):
            q, a = segs[f"q{i}"], segs[f"a{i}"]
            for j in range(3):                                 # 3-2-1 countdown ticks in the pause
                put(fx, q["end"] + .1 + j * (a["start"] - q["end"] - .2) / 3, tick() * .55, pan=.3)
            put(fx, a["start"] - .05, ding() * .55)
            put(fx, a["start"] + .25, stamp() * .35)
    else:
        for i in range(1, len(spec["pairs"]) + 1):
            p = segs[f"p{i}"]; put(fx, p["start"] + .1, pop() * .45)
            nw = [w for w in tl["words"] if w["seg"] == f"p{i}"]
            put(fx, now_time(nw, p) - .05, ding() * .45)
    put(fx, segs["cta"]["start"] - .1, whoosh() * .6)

    for s in tl["segs"]:
        pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", s["wav"], "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                             capture_output=True, check=True).stdout
        put(voice, s["start"], np.frombuffer(pcm, dtype=np.float32).astype(float))
    v_env = np.convolve(np.abs(voice), np.ones(SR // 20) / (SR // 20), mode="same")   # duck music under the voice
    duck = 1 - .55 * np.clip(v_env / (v_env.max() * .15 + 1e-9), 0, 1)
    duck = np.convolve(duck, np.ones(SR // 10) / (SR // 10), mode="same")
    mix = music * duck[:, None] * .5 + fx + np.stack([voice, voice], 1)
    mix /= max(1e-9, np.abs(mix).max()) / .8
    out = WORK / "build" / ep; out.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", "-c:a", "pcm_s16le",
                    str(out / "mix.wav")], input=mix.astype(np.float32).tobytes(), check=True)
    print(ep, "mix ok", f"{tl['dur']:.2f}s")


NOW_WORDS = ("now", "now?", "now,", "today?", "today", "perseverance?", "perseverance,", "webb?", "webb,", "2017?",
             "2021?", "2021,", "2024?", "2026,", "2007,", "el", "twenty-six,", "twenty-one,", "twenty-four?")


def now_time(words: list[dict], seg: dict) -> float:
    """When the 'now' half of a Then-vs-Now line is spoken (reveal time): the first cue word
    after the first third of the line, else the middle of the line."""
    third = seg["start"] + (seg["end"] - seg["start"]) / 3
    for w in words:
        if w["s"] >= third and w["w"].lower() in NOW_WORDS:
            return w["s"]
    return (seg["start"] + seg["end"]) / 2


def cmd_stage(ep: str, fonts: str) -> None:
    """web/<ep>: index.html + mag.js + spec.json (+ reveal times) + fonts/ for the renderer."""
    spec = load_spec(ep); out = WORK / "web" / ep; out.mkdir(parents=True, exist_ok=True)
    tl = json.loads((out / "timeline.json").read_text())
    if spec["kind"] == "tvn":
        segs = {s["id"]: s for s in tl["segs"]}
        for i, p in enumerate(spec["pairs"], 1):
            p["reveal"] = round(now_time([w for w in tl["words"] if w["seg"] == f"p{i}"], segs[f"p{i}"]), 3)
    (out / "spec.json").write_text(json.dumps(spec, ensure_ascii=False))
    shutil.copy(HERE / "template" / "mag.js", out / "mag.js")
    shutil.copy(HERE / "template" / "index.html", out / "index.html")
    if (out / "fonts").exists(): shutil.rmtree(out / "fonts")
    shutil.copytree(fonts, out / "fonts")


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__); return 2
    cmd, eps = argv[0], argv[1:]
    if cmd == "episode":
        for ep in eps: print(write_episode(ep))
    elif cmd == "vo": cmd_vo(eps)
    elif cmd == "timeline": cmd_timeline(eps[0])
    elif cmd == "mix": cmd_mix(eps[0])
    elif cmd == "stage": cmd_stage(eps[0], eps[1])
    else:
        print(__doc__); return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
