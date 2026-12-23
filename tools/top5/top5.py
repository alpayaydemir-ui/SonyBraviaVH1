"""Top 5 countdown Shorts (ep170-ep189): one template, several skins.

A spec (tools/top5/specs/epNNN.json) holds narration, ranking data, criterion and sources.
Narration, timeline and the Whisper check are reused from tools/mag90 (same ep073 method);
this file adds episode.json, the music/SFX mix and the staged web page.

usage (work folder = $TOP5_WORK, default ./out/top5):
  python tools/top5/top5.py episode ep170 [...]
  python tools/top5/top5.py vo ep170 [...]          Chatterbox narrator + Whisper check
  python tools/top5/top5.py timeline ep170
  python tools/top5/top5.py mix ep170
  python tools/top5/top5.py stage ep170 FONTS        needs $TOP5_WORK/img/index.json (fetch.py)
build.sh runs timeline -> mix -> stage -> loudness -> render -> mux; tools/mag90/qc.py checks.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE.parent / "mag90"))
import mag90  # noqa: E402  (vo, timeline, Whisper check)

SPECS = HERE / "specs"
WORK = Path(os.environ.get("TOP5_WORK", REPO / "out" / "top5"))
PLAYLIST = "Top 5: Records & Nostalgia"

DESC = {
    "en": ("Ranked by", "📚 Sources:", "🖼 Image credits:", "Animation drawn entirely in code. Narration voice is AI-generated. Music and sound effects are original.",
           "🔔 Follow for more Top 5s: https://www.youtube.com/@OmniFacts_1907?sub_confirmation=1", "#top5 #facts #shorts"),
    "es": ("Criterio", "📚 Fuentes:", "🖼 Créditos de imágenes:", "Animación hecha con código. La voz del narrador es generada por IA. Música y efectos originales.",
           "🔔 Síguenos para más Top 5: https://www.youtube.com/@OmniFacts_1907?sub_confirmation=1", "#top5 #curiosidades #shorts"),
    "pt": ("Critério", "📚 Fontes:", "🖼 Créditos das imagens:", "Animação feita com código. A voz do narrador é gerada por IA. Música e efeitos originais.",
           "🔔 Siga para mais Top 5: https://www.youtube.com/@OmniFacts_1907?sub_confirmation=1", "#top5 #curiosidades #shorts"),
}


def load_spec(ep: str) -> dict:
    return json.loads((SPECS / f"{ep}.json").read_text(encoding="utf-8"))


def narration(spec: dict) -> list[tuple[str, str]]:
    """Lines in order: hook, intro, r5..r1 (number one last), cta."""
    return ([("hook", spec["hook"]), ("intro", spec["intro"])]
            + [(f"r{i['rank']}", i["say"]) for i in spec["items"]] + [("cta", spec["cta"])])


def image_keys(spec: dict) -> list[str]:
    """Keys of the photos a spec uses: 'ep170-r5' ... and 'ep170-hook'."""
    keys = [f"{spec['id']}-r{i['rank']}" for i in spec["items"] if i.get("img")]
    return keys + ([f"{spec['id']}-hook"] if spec.get("hook_img") else [])


def image_index() -> dict:
    p = HERE / "images.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def credits(spec: dict) -> str:
    idx = image_index()
    lines, seen = [], set()
    for key in image_keys(spec):
        m = idx.get(key)
        if m and m["title"] not in seen:
            seen.add(m["title"])
            lines.append(f"{m['title'].removeprefix('File:')} — {m['author']}, {m['license']}, via Wikimedia Commons: {m['page']}")
    return "\n".join(lines)


def description(spec: dict, lang: str) -> str:
    crit, src, img, made, follow, tags = DESC[lang]
    parts = [spec["blurb"][lang], f"{crit}: {spec['criterion']} ({spec['asof']})." if lang == "en" else "", spec["question"] if lang == "en" else "",
             src + "\n" + "\n".join(spec["sources"])]
    cr = credits(spec)
    if cr and spec.get("photo_note"):
        cr = spec["photo_note"] + "\n" + cr
    if cr:
        parts.append(img + "\n" + cr + "\nPhotos cropped and recoloured.")
    parts += [made, follow, tags]
    return "\n\n".join(p for p in parts if p)


def body_text(spec: dict) -> str:
    return " ".join(i["say"] for i in spec["items"])


def episode_dict(spec: dict) -> dict:
    return {
        "id": spec["id"], "topic": spec["topic"], "format": "short", "build": "external",
        "title": spec["title"],
        "description": {lang: description(spec, lang) for lang in ("en", "es", "pt")},
        "tags": {"en": spec["tags"]},
        "playlist": PLAYLIST,
        "hook": {"en": spec["hook"]},
        "intro": {"en": spec["intro"]},
        "items": [{"rank": 1, "headline": {"en": spec["topic"].removeprefix("Top 5: ")[:45]}, "text": {"en": body_text(spec)},
                   "source": spec["source"]}],
        "outro": {"en": spec["cta"]},
    }


def write_episode(ep: str) -> Path:
    out = REPO / "episodes" / ep / "episode.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(episode_dict(load_spec(ep)), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


# mag90's vo / timeline, pointed at this series
mag90.WORK, mag90.load_spec, mag90.narration = WORK, load_spec, narration


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd, eps = argv[0], argv[1:]
    if cmd == "episode":
        for ep in eps:
            print(write_episode(ep))
    elif cmd == "vo":
        fast_cpu_tts()
        mag90.cmd_vo(eps)
    elif cmd == "timeline":
        mag90.cmd_timeline(eps[0])
    elif cmd == "mix":
        import mix
        mix.cmd_mix(WORK, load_spec(eps[0]))
    elif cmd == "stage":
        cmd_stage(eps[0], eps[1])
    else:
        print(__doc__)
        return 2
    return 0


def fast_cpu_tts() -> None:
    """On CPUs with AMX / AVX-512 BF16, run Chatterbox's token model in bfloat16 (several
    times faster on CPU, same seed and settings). No effect unless $TOP5_BF16=1."""
    if os.environ.get("TOP5_BF16") != "1":
        return
    import torch
    sys.path.insert(0, str(REPO / "src"))
    from omnifacts import voices
    load = voices._chatterbox

    def patched():
        model = load()
        if not getattr(model.t3, "_bf16", False):
            run = model.t3.inference

            def inference(*a, **k):
                with torch.autocast("cpu", dtype=torch.bfloat16):
                    out = run(*a, **k)
                return out
            model.t3.inference, model.t3._bf16 = inference, True
        return model
    voices._chatterbox = patched


def cmd_stage(ep: str, fonts: str) -> None:
    """web/<ep>: index.html + top5.js + spec.json (with photo file names) + img/ + fonts/."""
    spec = load_spec(ep)
    out = WORK / "web" / ep
    (out / "img").mkdir(parents=True, exist_ok=True)
    idx = image_index()
    photos = {}
    for key in image_keys(spec):
        m = idx[key]
        src = WORK / "img" / f"{key}.jpg"
        shutil.copy(src, out / "img" / f"{key}.jpg")
        photos[key] = {"file": f"img/{key}.jpg", "focus": m.get("focus", [0.5, 0.5]), "fit": m.get("fit", "cover"),
                       "credit": f"{'Same model · ' if spec.get('photo_note') else ''}{m['author'][:40]} · {m['license']}"}
    spec["photos"] = photos
    import mix
    tl = json.loads((out / "timeline.json").read_text())
    start = next(x["start"] for x in tl["segs"] if x["id"] == "r1")
    spec["reveal1"] = round(start + mix.reveal_offset(tl, "r1"), 3)
    (out / "spec.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    for name in ("top5.js", "index.html"):
        shutil.copy(HERE / "template" / name, out / name)
    if (out / "fonts").exists():
        shutil.rmtree(out / "fonts")
    shutil.copytree(fonts, out / "fonts")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
