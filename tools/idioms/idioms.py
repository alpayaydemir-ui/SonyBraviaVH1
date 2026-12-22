"""Funny American Idioms: vertical Shorts drawn in code (ep150-ep169), one template, five looks.

specs.json = narration, sources and YouTube metadata per episode; template/scenes.js = the pictures.
Narration (Chatterbox + Whisper check) and timeline reuse tools/mag90; music, SFX and loudness come
from omnifacts; the page follows the Lemo-Opuscar render contract (renderer used from $OPUSCAR, never
copied here). Needs: pip install -e .[clone] faster-whisper soundfile, and a narrator reference wav.

usage (work folder = $MAG90_WORK, default ./out/idioms):
  python tools/idioms/idioms.py episode all|epNNN...   write episodes/<ep>/episode.json
  python tools/idioms/idioms.py vo all|epNNN...        narrator + Whisper check (needs chatterbox)
  python tools/idioms/idioms.py build all|epNNN... FONTS   timeline, mix, render -> out/<ep>/video.mp4
FONTS: fredoka.ttf titanone.ttf baloo2.ttf patrickhand.ttf (all OFL, github.com/google/fonts).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tools" / "mag90"))
import mag90  # noqa: E402

WORK = Path(os.environ.get("MAG90_WORK", REPO / "out" / "idioms"))
OPUSCAR = os.environ.get("OPUSCAR", "/tmp/opuscar-src/lemo-opuscar")
PLAYLIST = "Funny American Idioms"
SEGMENTS = ("hook", "meaning", "origin", "example", "cta")
SPECS = {s["id"]: s for s in json.loads((HERE / "specs.json").read_text(encoding="utf-8"))}
# narration of episodes written elsewhere (the weekly routine, ep146-149): pictures only, their
# episode.json stays as written
ROUTINE = {s["id"]: s for s in json.loads((HERE / "routine.json").read_text(encoding="utf-8"))}
ALL = {**SPECS, **ROUTINE}
HEAD = {"en": ("📚 Sources:", "Animation drawn entirely in code. Narration voice is AI-generated.",
               "🔔 Follow for more funny idioms: https://www.youtube.com/@OmniFacts_1907?sub_confirmation=1", "#english"),
        "es": ("📚 Fuentes:", "Animación dibujada íntegramente con código. La voz del narrador es generada por IA.",
               "🔔 Síguenos para más modismos divertidos: https://www.youtube.com/@OmniFacts_1907?sub_confirmation=1", "#inglés"),
        "pt": ("📚 Fontes:", "Animação desenhada inteiramente em código. A voz do narrador é gerada por IA.",
               "🔔 Siga para mais expressões divertidas: https://www.youtube.com/@OmniFacts_1907?sub_confirmation=1", "#inglês")}


def use_mag90() -> None:
    """Point mag90's narration and timeline steps at this series (only when run as a tool)."""
    mag90.WORK = WORK
    mag90.load_spec = ALL.__getitem__
    mag90.narration = lambda s: [(k, s[k]) for k in SEGMENTS]


def merge_shown(words: list[dict], show: dict[str, str]) -> list[dict]:
    """Captions print digits where the narrator says words: {'sixteen sixteen': '1616'}."""
    norm = lambda w: re.sub(r"[^a-z0-9']", "", w.lower())  # noqa: E731
    out = list(words)
    for said, shown in show.items():
        key = [norm(w) for w in said.split()]
        i = 0
        while i + len(key) <= len(out):
            if [norm(w["w"]) for w in out[i:i + len(key)]] == key:
                tail = re.search(r"[.,?!:;]*$", out[i + len(key) - 1]["w"]).group()
                out[i:i + len(key)] = [{**out[i], "w": shown + tail, "e": out[i + len(key) - 1]["e"]}]
            i += 1
    return out


def episode_dict(s: dict) -> dict:
    def desc(lang: str) -> str:
        head, credit, follow, tag = HEAD[lang]
        return (f"{PLAYLIST} · {s['blurb'][lang]}\n\n{head}\n" + "\n".join(s["sources"])
                + f"\n\n{credit}\n\n{follow}\n\n#Shorts #idioms {tag}")

    low = s["idiom"].lower()
    return {
        "id": s["id"], "topic": f"Funny idiom: {low}", "format": "short", "build": "external",
        "title": s["title"], "description": {k: desc(k) for k in HEAD},
        "tags": {"en": [low, f"{low} meaning", f"{low} origin", "american idioms", "funny idioms",
                        "english idioms", "learn english", "etymology", "word origins", "cartoon"]},
        "playlist": PLAYLIST,
        "hook": {"en": s["hook"]}, "intro": {"en": s["meaning"]},
        "items": [{"rank": 1, "headline": {"en": s["idiom"]},
                   "text": {"en": f"{s['origin']} {s['example']}"}, "source": s["sources"][0]}],
        "outro": {"en": s["cta"]},
    }


def build(ep: str, fonts: str) -> None:
    from omnifacts import shorts, tts

    spec = ALL[ep]
    tl = mag90.cmd_timeline(ep)
    web, b, out = WORK / "web" / ep, WORK / "build" / ep, WORK / "out" / ep
    for d in (b, out):
        d.mkdir(parents=True, exist_ok=True)
    # voice track at the -16 LUFS the omnifacts mixer expects
    n = round(tl["dur"] * 48000)
    inputs, chains = [], []
    for i, seg in enumerate(tl["segs"]):
        inputs += ["-i", seg["wav"]]
        chains.append(f"[{i}:a]adelay={round(seg['start'] * 1000)}:all=1[a{i}]")
    graph = ";".join(chains) + ";" + "".join(f"[a{i}]" for i in range(len(chains))) + \
        f"amix=inputs={len(chains)}:normalize=0,apad,atrim=end_sample={n},pan=stereo|c0=c0|c1=c0[o]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", graph, "-map", "[o]",
                    "-c:a", "pcm_s16le", str(b / "voice_raw.wav")], check=True)
    tts._encode_loudnorm(b / "voice_raw.wav", b / "voice.m4a", n)
    segs = {s["id"]: s for s in tl["segs"]}
    events = [(0.04, "pop")] + [(segs[k]["start"] - 0.12, "whoosh") for k in SEGMENTS[1:]] + \
        [(segs["example"]["end"] - 0.05, "pop"), (tl["dur"] - 2.3, "pop")]
    shorts.finish_audio(b / "voice.m4a", SimpleNamespace(mood="neutral"), int(ep[2:]),
                        sorted(events), b / "mix.m4a", b)
    data = {"spec": spec, "dur": tl["dur"], "segs": tl["segs"],
            "words": merge_shown(tl["words"], spec["show"])}
    (web / "data.js").write_text("window.DATA=" + json.dumps(data, ensure_ascii=False) + ";", encoding="utf-8")
    for name in ("index.html", "engine.js", "scenes.js"):
        shutil.copy(HERE / "template" / name, web / name)
    shutil.copytree(fonts, web / "fonts", dirs_exist_ok=True)
    subprocess.run(["node", "core/render/video.mjs", str(web), "--fps", "30", "--workers",
                    os.environ.get("WK", "4"), "--size", "1080x1920", "--out", str(b / "video30.mp4")],
                   cwd=OPUSCAR, check=True, capture_output=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(b / "video30.mp4"), "-i", str(b / "mix.m4a"),
                    "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                    "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "copy", "-movflags", "+faststart",
                    "-shortest", str(out / "video.mp4")], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1.2", "-i", str(out / "video.mp4"),
                    "-frames:v", "1", "-q:v", "3", str(out / "thumbnail.jpg")], check=True)
    (b / "video30.mp4").unlink()
    print(ep, "built", f"{tl['dur']:.1f}s", flush=True)


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    use_mag90()
    cmd, rest = argv[0], argv[1:]
    fonts = rest.pop() if cmd == "build" else ""
    eps = list(SPECS) if rest == ["all"] else rest
    if cmd == "episode":
        for ep in eps:
            path = REPO / "episodes" / ep / "episode.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(episode_dict(SPECS[ep]), ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
    elif cmd == "vo":
        mag90.cmd_vo(eps)
    elif cmd == "build":
        for ep in eps:
            build(ep, fonts)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
