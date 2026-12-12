"""Config-driven story video builder (one tool for every guest story, EN and TR, long and short).

    python -I tools/story/story.py timeline <cfg.json> <long|short> <en|tr> <narr_dir> <out_dir> <repo_src>
    python -I tools/story/story.py render   <cfg.json> <long|short> <en|tr> <out_dir> <clips_dir> <fonts_dir> <out.mp4>

timeline: places each narration line (<narr_dir>/<id>.mp3|wav + <id>.json cues) on the timeline, writes
          <out_dir>/<mode>_<lang>/timeline.json and mix.wav (voice at -16 LUFS + synth ambient bed).
render:   cuts the picks (Pixabay id, "id@1.8" = start 1.8 s in, "ai:key" = Wan clip from <clips_dir>/ai,
          "photo:name" = still from $STORY_PHOTOS) to the shots, crossfades, grades, burns the ASS overlay.
Config (tools/story/epNNN.json): see ep068.json. The older build_story*.py / build_clips*.py are the ep028
originals; new stories use this file.
"""
import json
import os
import pathlib
import subprocess
import sys

CMD, CFG, MODE, LANG = sys.argv[1:5]
C = json.loads(pathlib.Path(CFG).read_text())
M = C[MODE]
W, H = (1920, 1080) if MODE == "long" else (1080, 1920)
LONG = MODE == "long"
TAIL = M["tail"][LANG]


def L(d):  # language pick with EN fallback
    return d.get(LANG, d.get("en")) if isinstance(d, dict) else d


def dur(p) -> float:
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                          "-of", "csv=p=0", str(p)]).decode())


def timeline(narr, out, repo_src):
    sys.path.insert(0, repo_src)
    from omnifacts import music
    narr, out = pathlib.Path(narr), pathlib.Path(out) / f"{MODE}_{LANG}"
    out.mkdir(parents=True, exist_ok=True)
    cards, lower, emph = L(C.get("cards", {})), L(C.get("lower", {})), set(L(C.get("emph", {})) or [])
    lead, extra = 0.5, (0.3 if LONG else 0.0)
    t, lines, cues = lead, [], []
    rows = M["lines"]
    rows = rows.get(LANG, rows.get("en")) if isinstance(rows, dict) else rows
    for row in rows:
        lid, keys, gap = row[0], row[1], row[2]
        if LANG in M.get("skip", {}) and lid in M["skip"][LANG]:
            continue
        audio = next(p for p in (narr / f"{lid}.mp3", narr / f"{lid}.wav") if p.exists())
        d = dur(audio)
        meta = json.loads((narr / f"{lid}.json").read_text())
        ln = {"id": lid, "start": t, "dur": d, "file": str(audio), "keys": keys}
        if cards and lid in cards:
            ln["card"] = dict(cards[lid], start=t, end=t + d + gap)
        if lower and lid in lower and LONG:
            ln["lower"] = {"head": lower[lid][0], "src": lower[lid][1], "start": t, "end": t + d}
        lines.append(ln)
        if lid not in (cards or {}):
            cues += [(t + a, t + b, txt) for a, b, txt in meta["cues"]]
        t += d + gap + (extra if gap > 0 else 0.0)
    end = t + TAIL
    chunks = []
    for a0, b0, text in cues:
        words = text.split()
        total = sum(len(w) + 1 for w in words)
        acc, wt = a0, []
        for w in words:
            span = (b0 - a0) * (len(w) + 1) / total
            wt.append((acc, acc + span, w))
            acc += span
        limit, cur = (66 if LONG else 18), []
        for item in wt:
            if cur and sum(len(x[2]) + 1 for x in cur) + len(item[2]) > limit:
                chunks.append(cur)
                cur = []
            cur.append(item)
            if LONG and item[2].endswith((".", "?", "!", ",", "—", ":")) and sum(len(x[2]) + 1 for x in cur) > 44:
                chunks.append(cur)
                cur = []
        if cur:
            chunks.append(cur)
    subs = []
    for ch in chunks:
        text = " ".join(x[2] for x in ch)
        subs.append({"start": ch[0][0], "end": ch[-1][1], "text": text, "words": [list(x) for x in ch],
                     "emph": LONG and text.strip() in emph})
    for i, s in enumerate(subs):
        nxt = subs[i + 1]["start"] if i + 1 < len(subs) else end
        s["end"] = min(max(s["end"] + 0.35, s["start"] + 1.2), nxt)
    (out / "timeline.json").write_text(json.dumps({"mode": MODE, "lang": LANG, "w": W, "h": H, "duration": end,
                                                   "lines": lines, "subs": subs}, indent=1, ensure_ascii=False))
    inputs, filt = [], []
    for i, ln in enumerate(lines):
        inputs += ["-i", ln["file"]]
        ms = int(ln["start"] * 1000)
        filt.append(f"[{i}]aresample=48000,aformat=channel_layouts=stereo,adelay={ms}|{ms}[a{i}]")
    filt.append("".join(f"[a{i}]" for i in range(len(lines))) +
                f"amix=inputs={len(lines)}:normalize=0,apad,atrim=0:{end:.3f}[out]")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *inputs, "-filter_complex", ";".join(filt),
                    "-map", "[out]", "-ar", "48000", str(out / "voice.wav")], check=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(out / "voice.wav"), "-af",
                    "loudnorm=I=-16:TP=-2:LRA=11", "-ar", "48000", str(out / "voice_norm.wav")], check=True)
    bed = music.make_ambient(end, out / "bed.wav", mood=C.get("mood", "neutral"), seed=C.get("seed", 1))
    music.mix_music(out / "voice_norm.wav", bed, out / "mix.wav", music_db=C.get("music_db", -17.0))
    print(f"{MODE}/{LANG}: {end:.1f} s, {len(lines)} lines, {len(subs)} subtitle chunks")


def render(out_dir, clips, fonts, out_mp4):
    out_dir, clips, fonts, out_mp4 = map(pathlib.Path, (out_dir, clips, fonts, out_mp4))
    tl = json.loads((out_dir / f"{MODE}_{LANG}" / "timeline.json").read_text())
    picks = C["picks"]
    cmeta = json.loads((clips / "meta.json").read_text()) if (clips / "meta.json").exists() else {}
    photos = pathlib.Path(os.environ.get("STORY_PHOTOS", clips / "photos"))
    pmeta = json.loads((photos / "meta.json").read_text()) if (photos / "meta.json").exists() else {}
    DUR, XF = tl["duration"], 1.0
    work = out_mp4.parent / f"work_{MODE}_{LANG}"
    work.mkdir(parents=True, exist_ok=True)
    dark_lines, dark_keys = set(C.get("dark_lines", [])), set(C.get("dark_keys", []))
    rows = M["lines"]
    rows = rows.get(LANG, rows.get("en")) if isinstance(rows, dict) else rows
    cfg_keys = {r[0]: r[1] for r in rows}
    shots = []
    for ln in tl["lines"]:
        keys = cfg_keys.get(ln["id"], ln["keys"])  # config wins: re-picking clips needs no new timeline
        n = len(keys)
        line_subs = [s for s in tl["subs"] if ln["start"] - 0.01 <= s["start"] < ln["start"] + ln["dur"]]
        sent = [s["start"] for i, s in enumerate(line_subs)
                if i == 0 or line_subs[i - 1]["text"].rstrip().endswith((".", "?", "!", "”", "\"", "…"))]
        if n > 1 and len(sent) >= n:
            idx = [round(i * len(sent) / n) for i in range(n)]
            starts = [ln["start"]] + [sent[k] - 0.15 for k in idx[1:]]
        else:
            starts = [ln["start"] + i * ln["dur"] / n for i in range(n)]
        shots += [{"key": k, "start": st, "line": ln["id"]} for k, st in zip(keys, starts)]
    shots[0]["start"] = 0.0
    for i, s in enumerate(shots):
        s["end"] = shots[i + 1]["start"] if i + 1 < len(shots) else DUR
    grade = C.get("grade", "eq=saturation=0.78:contrast=1.04:brightness=0.02:gamma=1.08,colorbalance=rs=0.04:rm=0.03:bs=-0.02:bh=0.03")
    segs = []
    for i, s in enumerate(shots):
        need = s["end"] - s["start"] + (XF if i + 1 < len(shots) else 0)
        pk = str(picks[s["key"]] if isinstance(picks[s["key"]], str) else picks[s["key"]][MODE])
        seg = work / f"seg_{i:03d}.mp4"
        fade = (s["line"] in dark_lines or s["key"] in dark_keys)
        tail_vf = [f"fade=t=out:st={need * 0.45:.2f}:d={need * 0.4:.2f}"] if fade else []
        if pk.startswith("photo:"):
            img, frames = photos / (pk[6:] + ".jpg"), int(round(need * 30))
            vf = [f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2}",
                  f"zoompan=z='1+0.12*on/{frames}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={frames}:s={W}x{H}:fps=30",
                  grade] + tail_vf
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(img), "-vf", ",".join(vf),
                            "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", "-crf", "14",
                            "-pix_fmt", "yuv420p", str(seg)], check=True)
            m = pmeta[pk[6:] + ".jpg"]
            s["credit"], s["photo"] = f"{m['author'][:40]} / {m['license']}", m
            segs.append((seg, need))
            continue
        pk, _, ss = pk.partition("@")
        ai = pk.startswith("ai:")
        clip = clips / "ai" / f"{pk[3:]}.mp4" if ai else clips / f"{pk}.mp4"
        cd = dur(clip) - float(ss or 0)
        slow = min(max(need / cd, 1.0), 1.8 if ai else 1.6) if cd < need else 1.0
        vf = [f"setpts={slow:.3f}*PTS", f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos",
              f"crop={W}:{H}", "fps=30", grade, f"trim=0:{need:.3f}", "setpts=PTS-STARTPTS"] + tail_vf
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-stream_loop", "-1", *(["-ss", ss] if ss else []),
                        "-i", str(clip), "-an", "-vf", ",".join(vf), "-t", f"{need:.3f}", "-c:v", "libx264",
                        "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p", str(seg)], check=True)
        s["credit"] = "AI (Wan 2.2)" if ai else f"{cmeta[pk + '.mp4']['author']} / Pixabay"
        segs.append((seg, need))

    def ts(t):
        t = max(t, 0)
        return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"

    def esc(x):
        return x.replace("{", "(").replace("}", ")").replace("\n", " ")

    BAR = round(H * 0.11) if LONG else 0
    col = "&H00D8EAF4"
    styles = [
        ("Sub", "Crimson Pro", 46 if LONG else 92, col, 0, 1, 2, (BAR // 2 - 22) if LONG else 0, 0 if LONG else 5, 0 if LONG else 1),
        ("Emph", "Crimson Pro", 92, col, 0, 1, 5, 0, 0, 3),
        ("Title", "Instrument Serif", 118 if LONG else 96, col, 0, 1, 5, 0, 0, 4),
        ("TSub", "Crimson Pro", 46 if LONG else 40, col, 0, 1, 5, 0, 0, 3),
        ("Note", "Crimson Pro", 52 if LONG else 54, col, 0, 1, 5, 0, 0, 3),
        ("Head", "Instrument Serif", 58 if LONG else 50, col, 0, 0, 1, 0, 0, 2),
        ("Src", "Work Sans", 22, "&H30D8EAF4", 1, 0, 1, 0, 0, 1),
        ("Mark", "Work Sans", 26 if LONG else 40, "&H40D8EAF4", 1, 0, 7, 0, 0, 0),
        ("Credit", "Crimson Pro", 18 if LONG else 22, "&H70D8EAF4", 0, 0, 9 if LONG else 7, 0, 0, 0),
        ("Box", "Work Sans", 10, "&H80000000", 0, 0, 7, 0, 0, 0),
    ]
    head = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
            "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
            "MarginL, MarginR, MarginV, Encoding"]
    for n, f, sz, c, b, it, al, mv, ol, sh in styles:
        head.append(f"Style: {n},{f},{sz},{c},&H0000C4F2,&H00000000,&H90000000,{-b},{-it},0,0,100,100,0,0,1,"
                    f"{ol},{sh},{al},60,60,{mv},1")
    head += ["", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    ev = []

    def add(layer, a, b, style, text):
        ev.append(f"Dialogue: {layer},{ts(a)},{ts(b)},{style},,0,0,0,,{text}")

    def dim(a, b, alpha="80"):
        add(0, a, b, "Box", "{\\an7\\pos(0,0)\\fad(700,700)\\1a&H" + alpha + "&\\bord0\\shad0\\p1}"
            f"m 0 0 l {W} 0 l {W} {H} l 0 {H}" + "{\\p0}")

    for ln in tl["lines"]:
        cd = ln.get("card")
        if cd:
            a, b = cd["start"] - 0.3, cd["end"] + 0.3
            dim(a, b)
            if cd["kind"] == "title":
                add(2, a, b, "Title", "{\\fad(800,800)\\pos(%d,%d)}%s" % (W // 2, H // 2 - 20, esc(cd["text"])))
                add(2, a, b, "TSub", "{\\fad(800,800)\\pos(%d,%d)}%s" % (W // 2, H // 2 + (85 if LONG else 90), esc(cd["sub"])))
            else:  # note card: fixed balanced rows, revealed one by one as they are read
                note, maxw = cd["text"], (46 if LONG else 26)
                n = -(-len(note) // maxw)
                target = -(-len(note) // n) + 2
                rows, cur = [], ""
                for w in note.split():
                    if cur and len(cur) + len(w) + 1 > target:
                        rows.append(cur)
                        cur = w
                    else:
                        cur = f"{cur} {w}".strip()
                rows.append(cur)
                lh = 70 if LONG else 74
                y0 = H // 2 - (len(rows) - 1) * lh // 2
                total, t0 = sum(len(r) for r in rows), cd["start"]
                for j, r in enumerate(rows):
                    add(2, t0 - (0.4 if j == 0 else 0), b, "Note",
                        "{\\an5\\pos(%d,%d)\\fad(600,900)}%s" % (W // 2, y0 + j * lh, esc(r)))
                    t0 += ln["dur"] * len(r) / total
        lo = ln.get("lower")
        if lo:
            a, b = lo["start"], lo["end"] + 0.4
            x, y = (110, H - BAR - 140) if LONG else (70, 330)
            add(1, a, b, "Box", "{\\an7\\pos(%d,%d)\\fad(500,500)\\1a&H60&\\bord0\\shad0\\p1}m 0 0 l 1000 0 l 1000 130 l 0 130{\\p0}" % (x - 30, y - 10))
            add(2, a, b, "Box", "{\\an7\\pos(%d,%d)\\fad(500,500)\\1c&H6DC4F2&\\1a&H00&\\bord0\\shad0\\p1}m 0 0 l 6 0 l 6 130 l 0 130{\\p0}" % (x - 30, y - 10))
            add(3, a, b, "Head", "{\\an7\\pos(%d,%d)\\fad(500,500)}%s" % (x, y, esc(lo["head"])))
            add(3, a, b, "Src", "{\\an7\\pos(%d,%d)\\fad(500,500)}%s: %s" % (
                x, y + 76, "KAYNAK" if LANG == "tr" else "SOURCE", esc(lo["src"]).upper()))
    for s in tl["subs"]:
        if LONG:
            add(4, s["start"], s["end"], "Emph" if s.get("emph") else "Sub",
                ("{\\fad(250,250)}" if s.get("emph") else "{\\fad(150,150)}") + esc(s["text"]))
        else:
            words = s["words"]
            for j, (a, b, _w) in enumerate(words):
                end = words[j + 1][0] if j + 1 < len(words) else s["end"]
                parts = [("{\\1c&H6DC4F2&}" + esc(w2) + "{\\1c&HFFFFFF&}") if k == j else
                         esc(w2) if k < j else ("{\\1a&H60&}" + esc(w2) + "{\\1a&H00&}")
                         for k, (_a, _b, w2) in enumerate(words)]
                add(4, a, end, "Sub", "{\\an5\\pos(%d,%d)\\1c&HFFFFFF&}" % (int(W * 0.44), int(H * 0.64)) + " ".join(parts))
    if LANG == "en":
        add(5, 0, DUR, "Mark", "{\\an7\\pos(%d,%d)}OmniFacts" % ((40, int(BAR * 0.32)) if LONG else (56, 84)))
    for s in shots:
        label = ("Görsel: " if LANG == "tr" else "Image: ") if s.get("photo") else "Video: "
        if LANG == "tr" and LONG:
            pos = "{\\an1\\pos(%d,%d)}" % (36, H - 8)
        else:
            pos = "{\\an9\\pos(%d,%d)}" % (W - 36, int(BAR * 0.38)) if LONG else "{\\an7\\pos(56,140)}"
        add(5, s["start"], s["end"], "Credit", pos + label + esc(s["credit"]))
    endst = DUR - TAIL
    t1, t2 = L(M["end"])
    dim(endst, DUR + 1, "60")
    y = int(H * (0.3 if LONG and LANG == "en" else 0.45))
    add(6, endst, DUR, "Title", "{\\fad(800,0)\\pos(%d,%d)}%s" % (W // 2, y, esc(t1)))
    add(6, endst, DUR, "TSub", "{\\fad(800,0)\\pos(%d,%d)}%s" % (W // 2, y + (80 if LONG else 95), esc(t2)))
    ass = work / "overlay.ass"
    ass.write_text("\n".join(head + ev) + "\n", encoding="utf-8")
    inputs, chain, off, prev = [], [], 0.0, "[0:v]"
    for seg, _d in segs:
        inputs += ["-i", str(seg)]
    for i in range(1, len(segs)):
        off += segs[i - 1][1] - XF
        chain.append(f"{prev}[{i}:v]xfade=transition=fade:duration={XF}:offset={off:.3f}[x{i}]")
        prev = f"[x{i}]"
    post = [f"{prev}trim=0:{DUR:.3f},setpts=PTS-STARTPTS", "fade=t=in:st=0:d=1.2",
            f"fade=t=out:st={DUR - 0.6:.2f}:d=0.6", "noise=alls=7:allf=t", "vignette=angle=PI/6"]
    if LONG:
        post.append(f"drawbox=x=0:y=0:w={W}:h={BAR}:color=black:t=fill,drawbox=x=0:y={H - BAR}:w={W}:h={BAR}:color=black:t=fill")
    post.append(f"ass={ass}:fontsdir={fonts}")
    (work / "graph.txt").write_text(";".join(chain + [",".join(post) + "[v]"]))
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *inputs, "-filter_complex_script", str(work / "graph.txt"),
                    "-map", "[v]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p",
                    "-r", "30", str(out_mp4)], check=True)
    json.dump([{k: s[k] for k in ("key", "start", "end", "line", "credit") if k in s} for s in shots],
              open(work / "shots.json", "w"), indent=1)
    print(MODE, LANG, "video", round(dur(out_mp4), 1), "s,", len(shots), "shots")


if CMD == "timeline":
    timeline(*sys.argv[5:8])
else:
    render(*sys.argv[5:9])
