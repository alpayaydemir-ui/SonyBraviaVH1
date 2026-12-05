"""Cut the story video from stock clips + an ASS overlay, timed by the existing timeline.json.

usage: python -I build_clips.py <long|short> <story_dir> <clips_dir> <picks.json> <fonts_dir> <out.mp4>
"""
import json, subprocess, sys, pathlib

MODE, STORY, CLIPS, PICKS, FONTS, OUT = sys.argv[1:7]
STORY, CLIPS, FONTS, OUT = map(pathlib.Path, (STORY, CLIPS, FONTS, OUT))
TL = json.loads((STORY / MODE / "timeline.json").read_text())
PICK = json.loads(pathlib.Path(PICKS).read_text())
CMETA = json.loads((CLIPS / "meta.json").read_text())
W, H, DUR = TL["w"], TL["h"], TL["duration"]
XF = 1.0  # crossfade
import os
PHOTOS = pathlib.Path(os.environ.get("STORY_PHOTOS", pathlib.Path(PICKS).parent / "ringphotos"))  # stills: <name>.jpg + meta.json
PMETA = json.loads((PHOTOS / "meta.json").read_text())
WORK = OUT.parent / f"work_{MODE}"
WORK.mkdir(parents=True, exist_ok=True)

if MODE == "long":
    PLAN = {"hook": ["hook"], "intro": ["intro"], "title": ["title"], "p1a": ["p1a"], "p1b": ["p1b"],
            "p1c": ["p1c"], "p1d": ["p1d"], "p2a": ["p2a"], "p2b": ["p2b"], "p2c": ["p2c"], "p2d": ["p2d", "p5b1"],
            "p3a": ["p3a"], "p3b": ["p3b1", "p3b2"], "p3c": ["p3c1", "p3c3", "p3c2"], "p4a": ["p4a_feet", "p4a_ring"],
            "p4b": ["p4b"], "p4c": ["p4c"], "p4d": ["p4d"], "p5a": ["p5a"], "p5b": ["p5b1", "p5b2"],
            "note": ["note_letter"], "coda": ["coda"], "item03": ["item03"], "item02": ["item02"],
            "item01": ["item01"], "outro": ["outro"]}
else:
    PLAN = {"hook": ["p1a"], "intro": ["p2c"],
            "item01": ["p1c", "p3a", "p4b", "note", "title", "item03", "outro"], "outro": ["outro"]}
DARK = {"p4d"}
DARK_KEYS = {"p5b2"}  # shot fades to black (the morgue paragraph is never shown)

# --- shots: line -> picks, split at sentence cues -----------------------------------------
shots = []
for ln in TL["lines"]:
    keys = PLAN[ln["id"]]
    n = len(keys)
    # split points: sentence starts inside this line when available, else even
    line_subs = [s for s in TL["subs"] if ln["start"] - 0.01 <= s["start"] < ln["start"] + ln["dur"]]
    sent_starts = [s["start"] for i, s in enumerate(line_subs)
                   if i == 0 or line_subs[i - 1]["text"].rstrip().endswith((".", "?", "!", "”"))]
    if n > 1 and len(sent_starts) >= n:
        idx = [round(i * len(sent_starts) / n) for i in range(n)]
        starts = [ln["start"]] + [sent_starts[k] - 0.15 for k in idx[1:]]
    else:
        starts = [ln["start"] + i * ln["dur"] / n for i in range(n)]
    for k, st in zip(keys, starts):
        shots.append({"key": k, "start": st, "line": ln["id"]})
shots[0]["start"] = 0.0
for i, s in enumerate(shots):
    s["end"] = shots[i + 1]["start"] if i + 1 < len(shots) else DUR


def dur(p):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                          "-of", "csv=p=0", str(p)]).decode())


# --- segments: each clip fitted to its shot (+ crossfade overlap), graded ------------------
segs = []
for i, s in enumerate(shots):
    need = s["end"] - s["start"] + (XF if i + 1 < len(shots) else 0)
    pk = str(PICK[s["key"]])
    seg = WORK / f"seg_{i:02d}.mp4"
    if pk.startswith("photo:"):  # a licensed still: slow push-in toward its centre
        img, frames = PHOTOS / (pk[6:] + ".jpg"), int(round(need * 30))
        vf = (f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},"
              f"zoompan=z='1+0.12*on/{frames}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={frames}:s={W}x{H}:fps=30,"
              "eq=saturation=0.82:contrast=1.04:brightness=-0.035,colorbalance=bs=0.05:bm=0.02:rh=0.03")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(img), "-vf", vf, "-frames:v", str(frames),
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p", str(seg)],
                       check=True)
        segs.append((seg, need))
        m = PMETA[pk[6:] + ".jpg"]
        s["credit"] = f"{m['author'][:40]} / {m['license']}"
        s["photo"] = m
        continue
    pk, _, ss = pk.partition("@")  # "id@1.8" = start the clip 1.8 s in
    clip = CLIPS / f"{pk}.mp4"
    cd = dur(clip) - float(ss or 0)
    slow = min(max(need / cd, 1.0), 1.6) if cd < need else 1.0
    vf = [f"setpts={slow:.3f}*PTS"]
    if MODE == "short":
        vf.append(f"scale=-2:{H},crop={W}:{H}")
    else:
        vf.append(f"scale={W}:{H}")
    vf += ["fps=30", "eq=saturation=0.82:contrast=1.04:brightness=-0.035",
           "colorbalance=bs=0.05:bm=0.02:rh=0.03", f"trim=0:{need:.3f}", "setpts=PTS-STARTPTS"]
    if s["line"] in DARK or s["key"] in DARK_KEYS:
        vf.append(f"fade=t=out:st={need * 0.45:.2f}:d={need * 0.4:.2f}")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-stream_loop", "-1", *(["-ss", ss] if ss else []), "-i", str(clip), "-an",
                    "-vf", ",".join(vf), "-t", f"{need:.3f}", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "14", "-pix_fmt", "yuv420p", str(seg)], check=True)
    segs.append((seg, need))
    s["credit"] = f"{CMETA[pk + '.mp4']['author']} / Pixabay"

# --- ASS overlay ------------------------------------------------------------------------------
def ts(t):
    t = max(t, 0)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def esc(x):
    return x.replace("{", "(").replace("}", ")").replace("\n", " ")


BAR = round(H * 0.11) if MODE == "long" else 0
long_ = MODE == "long"
styles = [
    # name, font, size, colour(&HAABBGGRR), bold, italic, align, marginV, outline, shadow
    ("Sub", "Crimson Pro", 46 if long_ else 92, "&H00D8EAF4", 0, 1, 2, (BAR // 2 - 22) if long_ else 0, 0 if long_ else 5, 0 if long_ else 1),
    ("Emph", "Crimson Pro", 92, "&H00D8EAF4", 0, 1, 5, 0, 0, 3),
    ("Title", "Instrument Serif", 118 if long_ else 96, "&H00D8EAF4", 0, 1, 5, 0, 0, 4),
    ("TSub", "Crimson Pro", 46 if long_ else 40, "&H00D8EAF4", 0, 1, 5, 0, 0, 3),
    ("Note", "Crimson Pro", 52 if long_ else 54, "&H00D8EAF4", 0, 1, 5, 0, 0, 3),
    ("Head", "Instrument Serif", 58 if long_ else 50, "&H00D8EAF4", 0, 0, 1, 0, 0, 2),
    ("Src", "Work Sans", 22, "&H30D8EAF4", 1, 0, 1, 0, 0, 1),
    ("Mark", "Work Sans", 26 if long_ else 40, "&H40D8EAF4", 1, 0, 7, 0, 0, 0),
    ("Credit", "Crimson Pro", 18 if long_ else 22, "&H70D8EAF4", 0, 0, 9 if long_ else 7, 0, 0, 0),
    ("Box", "Work Sans", 10, "&H80000000", 0, 0, 7, 0, 0, 0),
]
head = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
        "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding"]
for n, f, sz, col, b, it, al, mv, ol, sh in styles:
    head.append(f"Style: {n},{f},{sz},{col},&H0000C4F2,&H00000000,&H90000000,{-b},{-it},0,0,100,100,0,0,1,"
                f"{ol},{sh},{al},60,60,{mv},1")
head += ["", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
ev = []
def add(layer, a, b, style, text):
    ev.append(f"Dialogue: {layer},{ts(a)},{ts(b)},{style},,0,0,0,,{text}")

def dim(a, b, alpha="80"):
    add(0, a, b, "Box", "{\\an7\\pos(0,0)\\fad(700,700)\\1a&H" + alpha + "&\\bord0\\shad0\\p1}"
        f"m 0 0 l {W} 0 l {W} {H} l 0 {H}" + "{\\p0}")

NOTE = ("One of the final notes written in therapy by a patient who emerged after eighteen years from a "
        "vegetative state triggered by grief when his wife of eighteen months died in a car accident.")
for ln in TL["lines"]:
    cd = ln.get("card")
    if cd:
        a, b = cd["start"] - 0.3, cd["end"] + 0.3
        dim(a, b)
        if cd["kind"] == "title":
            add(2, a, b, "Title", "{\\fad(800,800)\\pos(%d,%d)}%s" % (W // 2, H // 2 - 20, esc(cd["text"])))
            add(2, a, b, "TSub", "{\\fad(800,800)\\pos(%d,%d)}%s" % (W // 2, H // 2 + (85 if long_ else 90), esc(cd["sub"])))
        else:  # note: fixed layout, line by line as it is read (no re-centring, no jumps)
            words, maxw = NOTE.split(), (46 if long_ else 26)
            n = -(-len(NOTE) // maxw)  # lines needed, then balance them (no orphan last word)
            target = -(-len(NOTE) // n) + 2
            rows, cur = [], ""
            for w in words:
                if cur and len(cur) + len(w) + 1 > target:
                    rows.append(cur); cur = w
                else:
                    cur = f"{cur} {w}".strip()
            rows.append(cur)
            rows[0] = "“" + rows[0]; rows[-1] += "”"
            lh = 70 if long_ else 74
            y0 = H // 2 - (len(rows) - 1) * lh // 2
            total = sum(len(r) for r in rows); t0 = cd["start"]
            for j, r in enumerate(rows):
                add(2, t0 - (0.4 if j == 0 else 0), b, "Note",
                    "{\\an5\\pos(%d,%d)\\fad(600,900)}%s" % (W // 2, y0 + j * lh, esc(r)))
                t0 += ln["dur"] * len(r) / total
    lo = ln.get("lower")
    if lo:
        a, b = lo["start"], lo["end"] + 0.4
        x, y = (110, H - BAR - 140) if long_ else (70, 330)
        add(1, a, b, "Box", "{\\an7\\pos(%d,%d)\\fad(500,500)\\1a&H60&\\bord0\\shad0\\p1}m 0 0 l %d 0 l %d 130 l 0 130{\\p0}"
            % (x - 30, y - 10, 1000 if long_ else 940, 1000 if long_ else 940))
        add(2, a, b, "Box", "{\\an7\\pos(%d,%d)\\fad(500,500)\\1c&H6DC4F2&\\1a&H00&\\bord0\\shad0\\p1}m 0 0 l 6 0 l 6 130 l 0 130{\\p0}"
            % (x - 30, y - 10))
        add(3, a, b, "Head", "{\\an7\\pos(%d,%d)\\fad(500,500)}%s" % (x, y, esc(lo["head"])))
        add(3, a, b, "Src", "{\\an7\\pos(%d,%d)\\fad(500,500)}SOURCE: %s" % (x, y + 76, esc(lo["src"]).upper()))

for s in TL["subs"]:
    if long_:
        if s.get("emph"):
            add(4, s["start"], s["end"], "Emph", "{\\fad(250,250)}" + esc(s["text"]))
        else:
            add(4, s["start"], s["end"], "Sub", "{\\fad(150,150)}" + esc(s["text"]))
    else:  # word-by-word: the spoken word in gold, the rest white
        words = s["words"]
        for j, (a, b, _w) in enumerate(words):
            end = words[j + 1][0] if j + 1 < len(words) else s["end"]
            parts = []
            for k, (_a, _b, w2) in enumerate(words):
                if k == j:
                    parts.append("{\\1c&H6DC4F2&}" + esc(w2) + "{\\1c&HFFFFFF&}")
                elif k < j:
                    parts.append(esc(w2))
                else:
                    parts.append("{\\1a&H60&}" + esc(w2) + "{\\1a&H00&}")
            add(4, a, end, "Sub", "{\\an5\\pos(%d,%d)\\1c&HFFFFFF&}" % (int(W * 0.44), int(H * 0.64)) + " ".join(parts))

# watermark + credits per shot
add(5, 0, DUR, "Mark", "{\\an7\\pos(%d,%d)}OmniFacts" % ((40, int(BAR * 0.32)) if long_ else (56, 84)))
for s in shots:
    label = "Image: " if s.get("photo") else "Video: "
    pos = "{\\an9\\pos(%d,%d)}" % (W - 36, int(BAR * 0.38)) if long_ else "{\\an7\\pos(56,140)}"
    add(5, s["start"], s["end"], "Credit", pos + label + esc(s["credit"]))
tail = 9.0 if long_ else 2.2
endst = DUR - tail
dim(endst, DUR + 1, "60")
add(6, endst, DUR, "Title", "{\\fad(800,0)\\pos(%d,%d)}Follow OmniFacts" % (W // 2, int(H * (0.3 if long_ else 0.45))))
add(6, endst, DUR, "TSub", "{\\fad(800,0)\\pos(%d,%d)}%s" % (
    W // 2, int(H * (0.3 if long_ else 0.45)) + (80 if long_ else 95),
    "stories, and the science behind them" if long_ else "for more."))
ass = WORK / "overlay.ass"
ass.write_text("\n".join(head + ev) + "\n", encoding="utf-8")

# --- crossfade chain + overlay ----------------------------------------------------------------
inputs, chain, off = [], [], 0.0
for i, (seg, d) in enumerate(segs):
    inputs += ["-i", str(seg)]
prev = "[0:v]"
for i in range(1, len(segs)):
    off += segs[i - 1][1] - XF
    chain.append(f"{prev}[{i}:v]xfade=transition=fade:duration={XF}:offset={off:.3f}[x{i}]")
    prev = f"[x{i}]"
post = [f"{prev}trim=0:{DUR:.3f},setpts=PTS-STARTPTS", "fade=t=in:st=0:d=1.2", f"fade=t=out:st={DUR - 0.6:.2f}:d=0.6",
        "vignette=angle=PI/5"]
if long_:
    post.append(f"drawbox=x=0:y=0:w={W}:h={BAR}:color=black:t=fill,drawbox=x=0:y={H - BAR}:w={W}:h={BAR}:color=black:t=fill")
post.append(f"ass={ass}:fontsdir={FONTS}")
graph = ";".join(chain + [",".join(post) + "[v]"])
(WORK / "graph.txt").write_text(graph)
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *inputs, "-filter_complex_script", str(WORK / "graph.txt"),
                "-map", "[v]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p",
                "-r", "30", str(OUT)], check=True)
json.dump([{k: s[k] for k in ("key", "start", "end", "line", "credit", "photo") if k in s} for s in shots],
          open(WORK / "shots.json", "w"), indent=1)
print(MODE, "video", round(dur(OUT), 1), "s,", len(shots), "shots")
