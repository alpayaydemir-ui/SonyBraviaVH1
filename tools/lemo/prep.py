"""Prepare a work folder for one Lemo-style film (tools/lemo, see README.md there).

    python tools/lemo/prep.py --film ep053 --words words.json --dur 39.0667 --out /tmp/lemo/ep053
    python tools/lemo/prep.py --film ep053 --script "hook text ..." ... (clip mode, no words)

Aligns the episode's script words (episode.json hook / intro / items / outro, or --script)
to Whisper word timings (``words.json`` = [{w, t0, t1}], made from our own existing
narration), so captions show the script's spelling at the narrator's timing. Writes
data.json, index.html, lib.js, the film script and its fonts (Google Fonts, OFL, from
github.com/google/fonts; downloaded into the work folder, never committed).
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import shutil
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
GF = "https://raw.githubusercontent.com/google/fonts/main/"
FONTS = {  # file name in the page -> path in github.com/google/fonts (all OFL)
    "anton.ttf": "ofl/anton/Anton-Regular.ttf",
    "bangers.ttf": "ofl/bangers/Bangers-Regular.ttf",
    "archivo-black.ttf": "ofl/archivoblack/ArchivoBlack-Regular.ttf",
    "uncial.ttf": "ofl/uncialantiqua/UncialAntiqua-Regular.ttf",
    "fell.ttf": "ofl/imfellenglish/IMFeENrm28P.ttf",
    "fell-italic.ttf": "ofl/imfellenglish/IMFeENit28P.ttf",
    "fell-sc.ttf": "ofl/imfellenglishsc/IMFeENsc28P.ttf",
    "inter.ttf": "ofl/inter/Inter[opsz,wght].ttf",
    "plexmono.ttf": "ofl/ibmplexmono/IBMPlexMono-Medium.ttf",
    "plexsans.ttf": "ofl/ibmplexsans/IBMPlexSans[wdth,wght].ttf",
    "oswald.ttf": "ofl/oswald/Oswald[wght].ttf",
    "patrick.ttf": "ofl/patrickhand/PatrickHand-Regular.ttf",
    "caveat.ttf": "ofl/caveat/Caveat[wght].ttf",
    "jetbrains.ttf": "ofl/jetbrainsmono/JetBrainsMono[wght].ttf",
    "spacemono.ttf": "ofl/spacemono/SpaceMono-Bold.ttf",
    "vt323.ttf": "ofl/vt323/VT323-Regular.ttf",
    "pressstart.ttf": "ofl/pressstart2p/PressStart2P-Regular.ttf",
    "fraunces.ttf": "ofl/fraunces/Fraunces[SOFT,WONK,opsz,wght].ttf",
    "playfair.ttf": "ofl/playfairdisplay/PlayfairDisplay[wght].ttf",
    "dmserif.ttf": "ofl/dmserifdisplay/DMSerifDisplay-Regular.ttf",
    "limelight.ttf": "ofl/limelight/Limelight-Regular.ttf",
    "monoton.ttf": "ofl/monoton/Monoton-Regular.ttf",
    "fredoka.ttf": "ofl/fredoka/Fredoka[wdth,wght].ttf",
    "baloo.ttf": "ofl/baloo2/Baloo2[wght].ttf",
    "rubikmono.ttf": "ofl/rubikmonoone/RubikMonoOne-Regular.ttf",
    "bebas.ttf": "ofl/bebasneue/BebasNeue-Regular.ttf",
    "courierprime.ttf": "ofl/courierprime/CourierPrime-Bold.ttf",
    "silkscreen.ttf": "ofl/silkscreen/Silkscreen-Regular.ttf",
    "shrikhand.ttf": "ofl/shrikhand/Shrikhand-Regular.ttf",
    "ultra.ttf": "ofl/ultra/Ultra-Regular.ttf",
    "chakra.ttf": "ofl/chakrapetch/ChakraPetch-SemiBold.ttf",
    "orbitron.ttf": "ofl/orbitron/Orbitron[wght].ttf",
    "spacegrotesk.ttf": "ofl/spacegrotesk/SpaceGrotesk[wght].ttf",
    "jost.ttf": "ofl/jost/Jost[wght].ttf",
    "bricolage.ttf": "ofl/bricolagegrotesque/BricolageGrotesque[opsz,wdth,wght].ttf",
    "newsreader.ttf": "ofl/newsreader/Newsreader[opsz,wght].ttf",
    "architects.ttf": "ofl/architectsdaughter/ArchitectsDaughter-Regular.ttf",
    "b612.ttf": "ofl/b612/B612-Regular.ttf",
    "klee.ttf": "ofl/kleeone/KleeOne-SemiBold.ttf",
}


def norm(w: str) -> str:
    return re.sub(r"[^a-z0-9]", "", w.lower())


def script_words(ep_id: str) -> list[str]:
    ep = json.loads((ROOT / "episodes" / ep_id / "episode.json").read_text(encoding="utf-8"))
    parts = [ep["hook"]["en"], ep["intro"]["en"]]
    parts += [it["text"]["en"] for it in ep["items"]] + [ep["outro"]["en"]]
    return " ".join(parts).split()


WPS = 2.45  # Chatterbox narrator, measured on the Advent shorts (incl. pauses)


def short_words(short_id: str) -> tuple[list[dict], dict]:
    """Estimated word times of an automatic Short (shorts/plan.json): hook, item, CTA, laid
    out like omnifacts.shorts.render_short (lead, gaps) at the narrator's mean pace. The
    footage only needs to be roughly in step: shots cut every ~3 s anyway."""
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    from omnifacts import shorts

    s = next(x for x in shorts.load_plan(ROOT / shorts.PLAN_PATH) if x.id == short_id)
    ep = json.loads((ROOT / "episodes" / s.parent / "episode.json").read_text(encoding="utf-8"))
    item = next(i for i in ep["items"] if i["rank"] == s.rank)
    out, seg, t = [], {}, shorts.LEAD_S
    for kind, text in (("hook", s.hook), ("item", item["text"]["en"]), ("cta", s.cta)):
        seg[kind] = [round(t, 2), 0.0]
        for w in text.split():
            d = 1 / WPS + (0.25 if w[-1] in ".?!" else 0.1 if w[-1] in ",;:" else 0)
            out.append({"w": w, "t0": round(t, 3), "t1": round(t + 1 / WPS, 3)})
            t += d
        seg[kind][1] = round(t, 2)
        t += shorts.GAP_S
    return out, seg


def align(script: list[str], heard: list[dict]) -> list[dict]:
    """Script words with times: matched words take Whisper's, the rest are spread evenly
    between their matched neighbours."""
    a, b = [norm(w) for w in script], [norm(w["w"]) for w in heard]
    t = [None] * len(script)
    for blk in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            h = heard[blk.b + k]
            t[blk.a + k] = (h["t0"], h["t1"])
    i = 0
    while i < len(script):
        if t[i] is not None:
            i += 1
            continue
        j = i
        while j < len(script) and t[j] is None:
            j += 1
        lo = t[i - 1][1] if i else (heard[0]["t0"] if heard else 0.0)
        hi = t[j][0] if j < len(script) else (heard[-1]["t1"] if heard else lo + 0.4 * (j - i))
        step = max(hi - lo, 0.2 * (j - i)) / (j - i)
        for k in range(i, j):
            t[k] = (lo + step * (k - i), lo + step * (k - i + 1))
        i = j
    return [{"w": w, "t0": round(x[0], 3), "t1": round(x[1], 3)} for w, x in zip(script, t)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--film", required=True, help="films/<film>.js")
    ap.add_argument("--episode", help="episode id for the script (default: --film)")
    ap.add_argument("--words", help="Whisper words.json (advent mode)")
    ap.add_argument("--short", help="shorts/plan.json id: estimated times (clip mode)")
    ap.add_argument("--dur", type=float, default=0, help="seconds (clip mode: estimated + 2)")
    ap.add_argument("--day", type=int, default=0)
    ap.add_argument("--mode", choices=("advent", "clip"), default="advent")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    out = Path(args.out)
    (out / "fonts").mkdir(parents=True, exist_ok=True)
    words, segs = [], {}
    if args.short:
        words, segs = short_words(args.short)
        args.dur = args.dur or round(segs["cta"][1] + 2.5, 1)
    if args.words:
        heard = json.loads(Path(args.words).read_text(encoding="utf-8"))
        words = align(script_words(args.episode or args.film), heard)
    data = {"id": args.film, "dur": args.dur, "day": args.day, "mode": args.mode, "words": words,
            "segments": segs}
    (out / "data.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    film = HERE / "films" / f"{args.film}.js"
    shutil.copy(HERE / "lib.js", out / "lib.js")
    shutil.copy(film, out / "film.js")
    (out / "index.html").write_text(
        '<!doctype html><html><head><meta charset="utf-8"><style>html,body{margin:0;'
        'background:#000}canvas{display:block}</style></head><body><canvas id="c"></canvas>'
        '<script src="lib.js"></script><script src="film.js"></script></body></html>\n',
        encoding="utf-8")
    for name in sorted(set(re.findall(r"['\"]([a-z0-9-]+\.ttf)['\"]", film.read_text()))):
        dest = out / "fonts" / name
        if not dest.exists():
            with urllib.request.urlopen(GF + FONTS[name].replace("[", "%5B").replace("]", "%5D"),
                                        timeout=60) as r:
                dest.write_bytes(r.read())
    print(f"{out}: {len(words)} words, dur {args.dur}")


if __name__ == "__main__":
    main()
