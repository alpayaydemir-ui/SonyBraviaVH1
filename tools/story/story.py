"""Config-driven story video builder (one tool for every guest story, EN and TR, long and short).

    python -I tools/story/story.py timeline <cfg.json> <long|short> <en|tr> <narr_dir> <out_dir> <repo_src>
    python -I tools/story/story.py render   <cfg.json> <long|short> <en|tr> <out_dir> <clips_dir> <fonts_dir> <out.mp4>
    python -I tools/story/story.py plan     <cfg.json> <long|short> <en|tr> <out_dir> <clips_dir>   (footage check, free)

timeline: places each narration line (<narr_dir>/<id>.mp3|wav + <id>.json cues) on the timeline, writes
          <out_dir>/<mode>_<lang>/timeline.json and mix.wav (voice at -16 LUFS + film score cues or synth ambient bed, + ambience).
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

AMB = {  # synthesized ambiences (no licence questions); mono expressions -> stereo, 48 kHz
    "wind": "anoisesrc=color=pink:amplitude=0.5:seed={seed}:sample_rate=48000:d={d},"
            "bandpass=f=420:t=h:w=500,volume=eval=frame:volume='0.25+0.75*pow(0.5+0.5*sin(2*PI*t/9.7+{seed})*sin(2*PI*t/23.3),2)'",
    "night": "aevalsrc='0.5*sin(2*PI*4650*t)*gt(sin(2*PI*29*t),0)*gt(sin(2*PI*1.37*t+{seed}),0.35)"
             "+0.35*sin(2*PI*4380*t)*gt(sin(2*PI*33*t),0)*gt(sin(2*PI*1.11*t+1.7),0.5)':s=48000:d={d},highpass=f=3000",
    "fire": "anoisesrc=color=white:amplitude=1:seed={seed}:sample_rate=48000:d={d},"
            "volume=eval=frame:volume='if(lt(random(1),0.035),1,0.02)',highpass=f=900,lowpass=f=6000",
    "heart": "aevalsrc='(exp(-30*mod(t,1.05))+0.7*exp(-30*mod(t-0.28,1.05))*gt(mod(t,1.05),0.28))"
             "*sin(2*PI*52*t)':s=48000:d={d},lowpass=f=120",
    "drip": "aevalsrc='gt(mod(t,3.7),3.6)*exp(-60*(mod(t,3.7)-3.6))*sin(2*PI*(1400-3000*(mod(t,3.7)-3.6))*t)':s=48000:d={d},"
            "aecho=0.8:0.7:60|130:0.4|0.25",
}


def ambience(lines, total, out_wav, spec):
    """spec: [[from_line, to_line, kind, level_db], ...]: each region is rendered, measured and set to a mean
    level of level_db (e.g. -36), with 2 s fades; returns one stereo stem."""
    start = {ln["id"]: ln["start"] for ln in lines}
    stop = {ln["id"]: ln["start"] + ln["dur"] for ln in lines}
    parts = []
    for i, (a, b, kind, level) in enumerate(spec):
        if a not in start or b not in stop:
            continue
        t0, t1 = max(start[a] - 1.0, 0), min(stop[b] + 2.5, total)
        d = t1 - t0
        part = out_wav.with_name(f"amb_{i:02d}.wav")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-filter_complex",
                        AMB[kind].format(seed=i + 3, d=f"{d:.3f}") + ",aformat=channel_layouts=mono[o]",
                        "-map", "[o]", "-ar", "48000", str(part)], check=True)
        det = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(part), "-af", "volumedetect", "-f", "null", "-"],
                             capture_output=True, text=True).stderr
        mean = float(det.split("mean_volume:")[1].split("dB")[0])
        parts.append((part, t0, d, level - mean))
    if not parts:
        return None
    ins, filt = [], []
    for k, (part, t0, d, gain) in enumerate(parts):
        ins += ["-i", str(part)]
        ms = int(t0 * 1000)
        filt.append(f"[{k}]pan=stereo|c0=c0|c1=c0,volume={gain:.2f}dB,afade=t=in:d=2,"
                    f"afade=t=out:st={d - 2:.3f}:d=2,adelay={ms}|{ms}[m{k}]")
    filt.append("".join(f"[m{k}]" for k in range(len(parts))) +
                f"amix=inputs={len(parts)}:normalize=0,apad,atrim=0:{total:.3f}[out]")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *ins, "-filter_complex", ";".join(filt), "-map", "[out]",
                    "-ar", "48000", "-ac", "2", str(out_wav)], check=True)
    for part, *_ in parts:
        part.unlink()
    return out_wav


def score(lines, total, out_wav, spec):
    """Film score: spec {"dir": cue folder ($STORY_SCORE overrides), "xf": crossfade s,
    "cues": [[from_line, file, gain_db], ...]}. Each cue starts 1 s before its first line and runs into the
    next cue's start with an xf-second crossfade; every cue is set to -20 LUFS + gain_db first, so mix_music
    only scales the whole score. A cue shorter than its region fades out at its own end (no looping)."""
    from omnifacts import music
    start = {ln["id"]: ln["start"] for ln in lines}
    folder = pathlib.Path(os.environ.get("STORY_SCORE", spec.get("dir", ".")))
    xf = float(spec.get("xf", 4.0))
    cues = [(start[a], f, g) for a, f, g in spec["cues"] if a in start]
    ins, filt = [], []
    for k, (t, f, gain) in enumerate(cues):
        t0 = max(t - 1.0, 0.0) if k else 0.0
        t1 = min(cues[k + 1][0] - 1.0 + xf, total) if k + 1 < len(cues) else total
        path = folder / f
        full = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                              "-of", "csv=p=0", str(path)]).decode())
        d = min(t1 - t0, full)
        g = -20.0 + gain - music.measure_loudness(path)
        fin = 0.05 if k == 0 else xf
        ins += ["-i", str(path)]
        ms = int(t0 * 1000)
        filt.append(f"[{k}]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{d:.3f},volume={g:.2f}dB,"
                    f"afade=t=in:d={fin},afade=t=out:st={max(d - xf, 0):.3f}:d={min(xf, d):.3f},adelay={ms}|{ms}[s{k}]")
    filt.append("".join(f"[s{k}]" for k in range(len(cues))) +
                f"amix=inputs={len(cues)}:normalize=0,apad,atrim=0:{total:.3f}[out]")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *ins, "-filter_complex", ";".join(filt), "-map", "[out]",
                    "-ar", "48000", "-ac", "2", str(out_wav)], check=True)
    return out_wav


def pace(src, cues, mult, out_wav):
    """Dramatic pauses: at each sentence boundary make the silence ~0.75 s (? ! 0.85, … 1.0, comma 0.35) x mult.
    Measures the silence already there (Edge has little, XTTS joins sentences with 0.75 s) and only adds the rest.
    Returns the shifted cues."""
    import numpy as np
    sr = 48000
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(src), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, dtype=np.float32)
    hop = sr // 100
    rms = np.sqrt(np.convolve(x ** 2, np.ones(hop) / hop, mode="same")[::hop] + 1e-12)
    db = 20 * np.log10(rms)
    quiet = db < max(db.max() - 38, -60)
    pieces, new_cues, last, added = [], [], 0, 0.0
    for k, (a, b, txt) in enumerate(cues):
        if k > 0:
            prev = cues[k - 1][2].rstrip('"”’ ')
            want = 1.0 if prev.endswith(("…", "...")) else 0.85 if prev.endswith(("?", "!")) else \
                0.75 if prev.endswith((".", ":", ";")) else 0.35
            want *= mult
            c = int(a * 100)
            lo, hi = max(c - 35, 0), min(c + 35, len(db) - 1)
            q = lo + int(np.argmin(db[lo:hi + 1])) if hi > lo else c
            s0 = q
            while s0 > 0 and quiet[s0 - 1]:
                s0 -= 1
            s1 = q
            while s1 < len(quiet) - 1 and quiet[s1 + 1]:
                s1 += 1
            have = (s1 - s0 + 1) / 100
            cut = (s0 + s1) // 2 * hop
            pad = max(0.0, want - have)
            pieces += [x[last:cut], np.zeros(int(pad * sr), dtype=np.float32)]
            last = cut
            added += pad
        new_cues.append([a + added, b + added, txt])
    pieces.append(x[last:])
    y = np.concatenate(pieces)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-",
                    str(out_wav)], input=y.tobytes(), check=True)
    return new_cues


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
        meta = json.loads((narr / f"{lid}.json").read_text())
        pz = C.get("pauses")
        if pz and LONG and lid not in (cards or {}) and len(meta["cues"]) > 1:
            (out / "paced").mkdir(exist_ok=True)
            paced = out / "paced" / f"{lid}.wav"
            meta["cues"] = pace(audio, meta["cues"], L(pz).get(lid, 1.0) if isinstance(L(pz), dict) else 1.0, paced)
            audio = paced
        d = dur(audio)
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
    fx = L(C.get("voice_fx", ""))  # e.g. warmth EQ + gentle compression + small room
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(out / "voice.wav"), "-af",
                    (fx + "," if fx else "") + "loudnorm=I=-16:TP=-2:LRA=11", "-ar", "48000",
                    str(out / "voice_norm.wav")], check=True)
    if C.get("score") and LONG:  # composed cues per story section instead of the synth drone
        bed = score(lines, end, out / "score.wav", C["score"])
    else:
        bed = music.make_ambient(end, out / "bed.wav", mood=C.get("mood", "neutral"), seed=C.get("seed", 1))
    if C.get("ambience") and LONG and ambience(lines, end, out / "amb.wav", C["ambience"]):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(bed), "-i", str(out / "amb.wav"),
                        "-filter_complex", "[0][1]amix=inputs=2:normalize=0:duration=first[o]", "-map", "[o]",
                        str(out / "bed_amb.wav")], check=True)
        bed = out / "bed_amb.wav"
    sc = C.get("score") or {}
    mdb = sc.get(f"music_db_{LANG}", sc.get("music_db", -15.0)) if sc and LONG else C.get("music_db", -17.0)
    music.mix_music(out / "voice_norm.wav", bed, out / "mix.wav", music_db=mdb)
    print(f"{MODE}/{LANG}: {end:.1f} s, {len(lines)} lines, {len(subs)} subtitle chunks")


SLOW_CAP = {"ai": 1.8, "stock": 1.6}


def capacity(pk, clips, photos):
    """Seconds a pick can fill without repeating (clip length after the offset x slow-motion cap)."""
    if pk.startswith("photo:"):
        return 1e9
    pk, _, ss = pk.partition("@")
    ai = pk.startswith("ai:")
    clip = clips / "ai" / f"{pk[3:]}.mp4" if ai else clips / f"{pk}.mp4"
    full = dur(clip)
    ss = float(ss or 0)
    if ss > full - 3:
        ss = max(0.0, full - 6)
    return (full - ss) * SLOW_CAP["ai" if ai else "stock"]


def plan_shots(tl, cfg_keys, picks, clips, photos, xf=1.0):
    """Split every line among its picks in proportion to what each clip can fill, cutting on subtitle starts."""
    shots = []
    for ln in tl["lines"]:
        keys = cfg_keys.get(ln["id"], ln["keys"])
        caps = [capacity(str(picks[k] if isinstance(picks[k], str) else picks[k][MODE]), clips, photos) for k in keys]
        a, d = ln["start"], ln["dur"]
        cuts = sorted({sub["start"] - 0.15 for sub in tl["subs"] if a + 1.5 < sub["start"] < a + d - 1.5})
        total = sum(min(c, d * 3) for c in caps)
        starts, acc = [a], a
        for c in caps[:-1]:
            acc += d * min(c, d * 3) / total
            near = min(cuts, key=lambda t: abs(t - acc)) if cuts else acc
            starts.append(near if abs(near - acc) < 2.5 and near > starts[-1] + 2 else acc)
        shots += [{"key": k, "start": st, "line": ln["id"], "cap": c} for k, st, c in zip(keys, starts, caps)]
    shots[0]["start"] = 0.0
    for i, sh in enumerate(shots):
        sh["end"] = shots[i + 1]["start"] if i + 1 < len(shots) else tl["duration"]
        sh["need"] = sh["end"] - sh["start"] + (xf if i + 1 < len(shots) else 0)
    return shots


def plan(out_dir, clips):
    out_dir, clips = pathlib.Path(out_dir), pathlib.Path(clips)
    tl = json.loads((out_dir / f"{MODE}_{LANG}" / "timeline.json").read_text())
    rows = M["lines"]
    rows = rows.get(LANG, rows.get("en")) if isinstance(rows, dict) else rows
    photos = pathlib.Path(os.environ.get("STORY_PHOTOS", clips / "photos"))
    shots = plan_shots(tl, {r[0]: r[1] for r in rows}, C["picks"], clips, photos)
    short = [sh for sh in shots if sh["need"] > sh["cap"] + 0.05]
    for sh in short:
        print(f"SHORT {sh['line']:7} {sh['key']:26} need {sh['need']:5.1f} s > {sh['cap']:5.1f} s "
              f"(t={sh['start']:.0f})")
    print(f"{MODE}/{LANG}: {len(shots)} shots, {len(short)} too short, longest {max(sh['need'] for sh in shots):.1f} s")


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
    shots = plan_shots(tl, cfg_keys, picks, clips, photos)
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
        full = dur(clip)
        if ss and float(ss) > full - 3:  # start offset past (or at) the clip's end: use its last seconds
            print(f"WARN {s['key']}: @{ss} > clip {full:.1f} s", flush=True)
            ss = f"{max(0.0, full - 6):.2f}"
        cd = full - float(ss or 0)
        cap = 1.8 if ai else 1.6
        if cd * cap < need:  # never loop or play backwards: stretch a little more and warn (plan should prevent it)
            print(f"SHORT {s['line']} {s['key']}: {need:.1f} s > {cd * cap:.1f} s", flush=True)
            cap = min(need / cd, 2.4)
        slow = min(max(need / cd, 1.0), cap) if cd < need else 1.0
        smooth = ["minterpolate=fps=30:mi_mode=blend"] if slow > 1.15 else ["fps=30"]  # soft slow-motion, no judder
        vf = [f"setpts={slow:.3f}*PTS", *smooth, f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos",
              f"crop={W}:{H}", "fps=30", grade, f"trim=0:{need:.3f}", "setpts=PTS-STARTPTS"] + tail_vf
        stamp = json.dumps([str(clip), ss, vf, f"{need:.3f}"])  # same inputs -> reuse the segment
        key_file = seg.with_suffix(".key")
        if not (seg.exists() and key_file.exists() and key_file.read_text() == stamp):
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-stream_loop", "-1", *(["-ss", ss] if ss else []),
                            "-i", str(clip), "-an", "-vf", ",".join(vf), "-t", f"{need:.3f}", "-c:v", "libx264",
                            "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p", str(seg)], check=True)
            key_file.write_text(stamp)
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
elif CMD == "plan":  # plan <cfg> <mode> <lang> <out_dir> <clips_dir>: which shots lack footage
    plan(*sys.argv[5:7])
else:
    render(*sys.argv[5:9])
