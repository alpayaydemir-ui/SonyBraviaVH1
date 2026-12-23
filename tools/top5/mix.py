"""Narration + an original synthesized music bed and SFX per topic (no samples, nothing to license)."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np

SR = 48000
# category -> (bpm, root midi, 4-chord progression in semitones, minor?, lead instrument)
STYLE = {
    "records": (104, 50, (0, -4, 3, -2), True, "pluck"),     # cinematic pulse
    "cars": (132, 45, (0, 0, -2, 3), True, "saw"),           # driving
    "music": (116, 53, (0, -3, 5, 7), False, "synth"),       # 90s/2000s synth pop
    "film": (92, 48, (0, -4, -7, -5), True, "bell"),         # orchestral-ish
}


def tt(d):
    return np.arange(int(d * SR)) / SR


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def env(n, a=.005, r=.08):
    e = np.ones(n)
    A, R = min(int(a * SR), n), min(int(r * SR), n)
    e[:A] *= np.linspace(0, 1, A)
    e[n - R:] *= np.linspace(1, 0, R)
    return e


def cmd_mix(work: Path, spec: dict) -> None:
    ep = spec["id"]
    tl = json.loads((work / "web" / ep / "timeline.json").read_text())
    rng = np.random.default_rng(int(ep[2:]))
    N = int((tl["dur"] + 0.3) * SR)
    music, fx, voice = np.zeros((N, 2)), np.zeros((N, 2)), np.zeros(N)

    def put(buf, t0, sig, pan=0.):
        i = int(t0 * SR)
        if i < 0 or i >= len(buf) or not len(sig):
            return
        sig = sig[:len(buf) - i]
        if buf.ndim == 2:
            buf[i:i + len(sig), 0] += sig * (1 - max(0, pan))
            buf[i:i + len(sig), 1] += sig * (1 + min(0, pan))
        else:
            buf[i:i + len(sig)] += sig

    def noise(d):
        return rng.standard_normal(int(d * SR))

    def lp(x, n):
        return np.convolve(x, np.ones(n) / n, mode="same")

    def saw(f, t):
        return (t * f) % 1 * 2 - 1

    def lead(kind, m, d):
        t = tt(d)
        f = hz(m)
        if kind == "saw":
            return lp(saw(f, t) + saw(f * 1.007, t), 9) * .13 * env(len(t), .003, .04) * np.exp(-t * 7)
        if kind == "synth":
            return (saw(f, t) * .5 + np.sign(np.sin(2 * np.pi * f * t)) * .3) * .14 * env(len(t), .004, .05) * np.exp(-t * 6)
        if kind == "bell":
            return np.sin(2 * np.pi * f * t + 1.3 * np.sin(4 * np.pi * f * t) * np.exp(-t * 5)) * np.exp(-t * 3.5) * .2
        return (np.sin(2 * np.pi * f * t) + .25 * np.sin(8 * np.pi * f * t) * np.exp(-t * 25)) * np.exp(-t * 8) * .22

    def pad(ms, d):
        t = tt(d)
        out = sum(saw(hz(m) * k, t) for m in ms for k in (.997, 1.003))
        return lp(out, 40) * .035 * env(len(t), .35, .5)

    def bass(m, d=.32):
        t = tt(d)
        ph = 2 * np.pi * hz(m) * t
        return (np.sin(ph) + .35 * np.sin(2 * ph)) * env(len(t), .004, .07) * np.exp(-t * 3) * .34

    def kick(a=.3):
        t = tt(.24)
        return np.sin(2 * np.pi * (46 + 95 * np.exp(-t * 32)) * t) * np.exp(-t * 14) * a

    def snare(a=.14):
        t = tt(.17)
        return (noise(.17) * .5 + np.sin(2 * np.pi * 190 * t) * .4) * np.exp(-t * 24) * a

    def hat(a=.06):
        n = noise(.05)
        return (n - lp(n, 4)) * np.exp(-tt(.05) * 90) * a

    def whoosh(d=.45):
        t, n = tt(d), noise(d)
        return (lp(n, 6) - lp(n, 40)) * np.sin(np.pi * t / d) ** 2 * .55

    def impact():
        t = tt(.9)
        boom = np.sin(2 * np.pi * (38 + 40 * np.exp(-t * 14)) * t) * np.exp(-t * 4.5)
        return (boom + lp(noise(.9), 30) * np.exp(-t * 14) * 1.2) * .5

    def cymbal(d=1.6):
        t, n = tt(d), noise(d)
        return (n - lp(n, 3)) * np.exp(-t * 2.6) * .2

    def riser(d):
        t, n = tt(d), noise(d)
        k = t / d
        return ((lp(n, 8) - lp(n, 60)) * .35 + np.sin(2 * np.pi * (220 * t + 330 * t * t / d)) * .05) * k ** 2

    def drumroll(d):
        out = np.zeros(int((d + .2) * SR))
        t = 0.0
        while t < d:
            s = snare(.06 + .14 * (t / d))
            i = int(t * SR)
            out[i:i + len(s)] += s[:len(out) - i]
            t += .055
        return out

    def rev():   # engine blip: two revs of a pulsed saw
        d = 1.1
        t = tt(d)
        f = 55 + 120 * np.clip(np.sin(np.pi * t / d), 0, 1) ** 2 + 25 * np.sin(2 * np.pi * 3 * t)
        ph = np.cumsum(f) / SR
        x = (ph % 1 * 2 - 1) + .5 * ((ph * 2) % 1 * 2 - 1) + lp(noise(d), 20) * .8
        return lp(x, 14) * (0.6 + .4 * np.sign(np.sin(2 * np.pi * ph * .5))) * env(len(t), .03, .2) * .2

    def tick():
        t = tt(.06)
        return np.sin(2 * np.pi * 2100 * t) * np.exp(-t * 110) * .5

    bpm, root, prog, minor, kind = STYLE[spec["cat"]]
    beat = 60 / bpm
    third = 3 if minor else 4
    arp = [0, 7, 12, third + 12, 12, 7, third, 7]
    t, k = 0.0, 0
    end = tl["dur"] - .25
    segs = {s["id"]: s for s in tl["segs"]}
    one = segs["r1"]
    while t < end:
        chord = root + prog[(k // 16) % 4]
        if k % 16 == 0:
            put(music, t, pad([chord + 12, chord + 12 + third, chord + 19], beat * 8.2))
        put(music, t, lead(kind, chord + 12 + arp[k % 8], beat * .9), pan=.25 if k % 2 else -.25)
        busy = segs["r5"]["start"] - .1 <= t < segs["cta"]["start"]
        if spec["cat"] == "film":
            if k % 8 == 0:
                put(music, t, kick(.34))
                put(music, t, bass(chord - 12, beat * 1.6))
        else:
            if k % 4 == 0:
                put(music, t, bass(chord - 12))
            if k % 2 == 0 and busy:
                put(music, t, kick(.24 if spec["cat"] != "cars" else .3))
            if k % 4 == 2 and busy:
                put(music, t, snare())
            if busy:
                put(music, t, hat(), pan=.2)
        t += beat / 2
        k += 1
    fade = np.ones(N)
    i0 = int((tl["dur"] - 1.0) * SR)
    fade[i0:] = np.linspace(1, 0, N - i0)
    music *= fade[:, None]

    put(fx, .03, impact() * .8)
    put(fx, segs["intro"]["start"] - .3, whoosh())
    if spec["cat"] == "cars":
        put(fx, segs["intro"]["start"] - .1, rev())
    for r in (5, 4, 3, 2):
        s = segs[f"r{r}"]["start"]
        put(fx, s - .32, whoosh(), pan=.3 if r % 2 else -.3)
        put(fx, s - .05, impact() * .45)
        put(fx, s - .05 + (segs[f"r{r}"]["end"] - s) * .45, tick())
        put(fx, s + 2.3, whoosh(.3) * .5)
    reveal = one["start"] + reveal_offset(tl, "r1")
    put(fx, one["start"] - 1.0, riser(reveal - one["start"] + 1.0) * .8)
    put(fx, one["start"], drumroll(reveal - one["start"] - .05))
    put(fx, reveal - .02, impact())
    put(fx, reveal - .02, cymbal())
    for j, m in enumerate((root + 24, root + 24 + third + 12, root + 31 + 12)):
        put(fx, reveal + .08 * j, lead("bell", m, 1.2) * .9)
    if spec["cat"] == "cars":
        put(fx, reveal, rev())
    put(fx, segs["cta"]["start"] - .3, whoosh(.55))

    for s in tl["segs"]:
        pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", s["wav"], "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                             capture_output=True, check=True).stdout
        put(voice, s["start"], np.frombuffer(pcm, dtype=np.float32).astype(float))
    v_env = lp(np.abs(voice), SR // 20)
    duck = lp(1 - .6 * np.clip(v_env / (v_env.max() * .15 + 1e-9), 0, 1), SR // 10)
    voice /= max(1e-9, np.abs(voice).max()) / .75
    mix = music * duck[:, None] * .6 + fx * (.45 + .55 * duck[:, None]) * .7 + voice[:, None]
    mix /= max(1e-9, np.abs(mix).max()) / .85
    out = work / "build" / ep
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", "-c:a", "pcm_s16le",
                    str(out / "mix.wav")], input=mix.astype(np.float32).tobytes(), check=True)
    print(ep, "mix ok", f"{tl['dur']:.2f}s")


def reveal_offset(tl: dict, sid: str) -> float:
    """Seconds into line ``sid`` when the answer is said: the word after "one:" for number one."""
    seg = next(s for s in tl["segs"] if s["id"] == sid)
    words = [w for w in tl["words"] if w["seg"] == sid]
    for i, w in enumerate(words[:-1]):
        if w["w"].lower().startswith("one:"):
            return words[i + 1]["s"] - seg["start"]
    return (seg["end"] - seg["start"]) * .35
