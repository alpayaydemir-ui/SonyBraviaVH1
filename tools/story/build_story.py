"""Build timeline.json + mixed audio for the ep028 (long) / ep029 (short) story videos.

usage: python -I build_story.py <long|short> <narr_dir> <photos_dir> <out_dir> <repo_src>
"""
import json, subprocess, sys, pathlib

MODE, NARR, PHOTOS, OUT, REPO_SRC = sys.argv[1:6]
sys.path.insert(0, REPO_SRC)
from omnifacts import music  # noqa: E402

NARR, PHOTOS, OUT = pathlib.Path(NARR), pathlib.Path(PHOTOS), pathlib.Path(OUT)
OUT.mkdir(parents=True, exist_ok=True)
META = json.loads((PHOTOS / "meta.json").read_text())

# line id -> (shots, gap after). A shot is "photo" or "photo:move"; several shots split the line
# at its sentence cues (or evenly).
if MODE == "long":
    W, H = 1920, 1080
    PLAN = [
        ("hook", ["moon_1:in"], 0.9), ("intro", ["candle_0:in"], 0.7),
        ("title", ["moon_4:out"], 1.4),
        ("p1a", ["moon_2:right"], 0.5), ("p1b", ["candle_2:in"], 0.5),
        ("p1c", ["pillow_1:left"], 0.5), ("p1d", ["pillow_0:in"], 1.4),
        ("p2a", ["rainwin_0:right"], 0.5), ("p2b", ["seasons_5:in"], 0.6),
        ("p2c", ["candle_1:in"], 0.5), ("p2d", ["moon_4:in", "moon_0:out"], 1.6),
        ("p3a", ["sunlight_0:in"], 0.6), ("p3b", ["walk_1:right", "seasons_1:left"], 0.6),
        ("p3c", ["seasons_0:right", "seasons_2:in", "snow_1:left", "stairs_2:rot"], 1.6),
        ("p4a", ["hands_2:in"], 0.7), ("p4b", ["walk_4:in"], 0.8),
        ("p4c", ["city_3:in", "hospital_0:in"], 0.9), ("p4d", ["walk_2:dark"], 2.0),
        ("p5a", ["stairs_2:rot"], 0.7), ("p5b", ["moon_0:in", "moon_5:out"], 3.2),
        ("note", ["window_0:in"], 3.0),
        ("coda", ["moon_3:out"], 0.8),
        ("item03", ["neuron_3:in"], 0.9), ("item02", ["stockholm_3:right"], 0.9),
        ("item01", ["eeg_1:in", "moon_5:out"], 1.0),
        ("outro", ["moon_3:in"], 0.0),
    ]
    TAIL = 9.0  # end screen
else:
    W, H = 1080, 1920
    PLAN = [
        ("hook", ["moon_1:in"], 0.35), ("intro", ["candle_2:in"], 0.35),
        ("item01", ["pillow_1:in", "sunlight_0:in", "walk_1:right", "window_0:in",
                    "moon_4:out", "neuron_3:in", "moon_3:in"], 0.3),
        ("outro", ["moon_3:out"], 0.0),
    ]
    TAIL = 2.2  # "Follow OmniFacts" end card
LEAD = 0.5
EXTRA_GAP = 0.3 if MODE == "long" else 0.0  # unhurried, story-reading pace

CARDS = {  # text cards drawn by the renderer (long only)
    "title": {"kind": "title", "text": "While Sleeping at Night", "sub": "a short story by Bülent Ersin"},
    "note": {"kind": "note"},
    "coda": {"kind": "title", "text": "Could this really happen?", "sub": "The story is fiction. The science is real."},
}
LOWER = {  # coda lower thirds: headline + source
    "item03": ("Waking Up After 19 Years", "Voss et al., J. Clin. Invest. 2006 · NBC News 2022"),
    "item02": ("Can Despair Switch a Mind Off?", "von Knorring & Hultcrantz, Eur. Child Adolesc. Psychiatry 2019 · Karolinska Institutet"),
    "item01": ("Could He Have Dreamed It All?", "Landsness et al., Brain 2011"),
}
EMPH = ["I love my name so much.", "Who knows.", "Watched, and watched."]


def dur(p: pathlib.Path) -> float:
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                          "-of", "csv=p=0", str(p)]).decode())


t = LEAD
lines, shots, cues = [], [], []
for lid, shot_specs, gap in PLAN:
    mp3 = NARR / f"{lid}.mp3"
    d = dur(mp3)
    meta = json.loads((NARR / f"{lid}.json").read_text())
    lc = [(t + a, t + b, txt) for a, b, txt in meta["cues"]]
    lines.append({"id": lid, "start": t, "dur": d, "file": str(mp3)})
    # split points for multiple shots: at cue starts when the counts allow, else evenly
    n = len(shot_specs)
    if n > 1 and len(lc) >= n:
        idx = [round(i * len(lc) / n) for i in range(n)]
        starts = [t if i == 0 else lc[k][0] - 0.2 for i, k in enumerate(idx)]
    else:
        starts = [t + i * d / n for i in range(n)]
    for i, spec in enumerate(shot_specs):
        photo, move = (spec.split(":") + ["in"])[:2]
        shots.append({"start": starts[i] if not shots else starts[i], "photo": photo, "move": move,
                      "credit": f"{META[photo + '.jpg']['author'][:48]} / {META[photo + '.jpg']['license']}",
                      "line": lid})
    if lid in CARDS:
        cards_entry = dict(CARDS[lid], start=t, end=t + d + gap)
        lines[-1]["card"] = cards_entry
    if lid in LOWER and MODE == "long":
        lines[-1]["lower"] = {"head": LOWER[lid][0], "src": LOWER[lid][1], "start": t, "end": t + d}
    if lid not in ("title", "note", "coda"):  # cards already show their words
        for a, b, txt in lc:
            cues.append({"start": a, "end": b, "text": txt, "line": lid})
    t += d + gap + (EXTRA_GAP if gap > 0 else 0.0)
end = t + TAIL
for i, s in enumerate(shots):
    s["end"] = shots[i + 1]["start"] if i + 1 < len(shots) else end
shots[0]["start"] = 0.0

# subtitle chunks: long = <= 2 lines of ~46 chars; short = 3-word chunks with per-word times
chunks = []
for c in cues:
    words = c["text"].split()
    total = sum(len(w) + 1 for w in words)
    acc, wt = c["start"], []
    for w in words:
        span = (c["end"] - c["start"]) * (len(w) + 1) / total
        wt.append((acc, acc + span, w))
        acc += span
    limit = 66 if MODE == "long" else 18
    cur = []
    for item in wt:
        if cur and sum(len(x[2]) + 1 for x in cur) + len(item[2]) > limit:
            chunks.append(cur)
            cur = []
        cur.append(item)
        if MODE == "long" and item[2].endswith((".", "?", "!", ",", "—")) and sum(len(x[2]) + 1 for x in cur) > 44:
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
subs = []
for ch in chunks:
    text = " ".join(x[2] for x in ch)
    subs.append({"start": ch[0][0], "end": ch[-1][1], "text": text,
                 "words": [[a, b, w] for a, b, w in ch],
                 "emph": MODE == "long" and text.strip() in EMPH})
for i, s in enumerate(subs):  # hold a little longer when the next chunk is not right behind
    nxt = subs[i + 1]["start"] if i + 1 < len(subs) else end
    s["end"] = min(max(s["end"] + 0.35, s["start"] + 1.2), nxt)

timeline = {"mode": MODE, "w": W, "h": H, "duration": end, "shots": shots, "lines": lines,
            "subs": subs, "fps": 30}
(OUT / "timeline.json").write_text(json.dumps(timeline, indent=1, ensure_ascii=False))

# --- audio: narration on its timeline, then the synthesized pad bed ducked underneath ----------
inputs, filt = [], []
for i, ln in enumerate(lines):
    inputs += ["-i", ln["file"]]
    ms = int(ln["start"] * 1000)
    filt.append(f"[{i}]aresample=48000,aformat=channel_layouts=stereo,adelay={ms}|{ms}[a{i}]")
mix = "".join(f"[a{i}]" for i in range(len(lines)))
filt.append(f"{mix}amix=inputs={len(lines)}:normalize=0,apad,atrim=0:{end:.3f}[out]")
voice = OUT / "voice.wav"
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *inputs, "-filter_complex", ";".join(filt),
                "-map", "[out]", "-ar", "48000", str(voice)], check=True)
norm = OUT / "voice_norm.wav"  # engines differ in level: bring the voice to -16 LUFS first
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(voice), "-af",
                "loudnorm=I=-16:TP=-2:LRA=11", "-ar", "48000", str(norm)], check=True)
voice = norm
bed = music.make_ambient(end, OUT / "bed.wav", mood="space", seed=28 if MODE == "long" else 29)
music.mix_music(voice, bed, OUT / "mix.wav", music_db=-17.0)
print(f"{MODE}: {end:.1f} s, {len(shots)} shots, {len(subs)} subtitle chunks")
