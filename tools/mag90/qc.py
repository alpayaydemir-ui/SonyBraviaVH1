"""qc.py EP [EP ...]: automated checks on $MAG90_WORK/out/EP/video.mp4 (same checks as the ep073 batch):
1080x1920 H.264/AAC 30 fps, 20-60 s, -14 LUFS +-1, true peak <= -1 dBFS, no black / frozen frames,
captions inside the Shorts safe zone, end card fully shown >= 2 s, and the Whisper ratio of every narration
line (>= 0.9 ok, lower is listed as a warning to listen to). Exit 1 on any failure."""
import json, os, re, subprocess, sys
from pathlib import Path
H = Path(__file__).resolve().parent
WORK = Path(os.environ.get("MAG90_WORK", H.parent.parent / "out" / "mag90"))
OPUSCAR = os.environ.get("OPUSCAR", "/tmp/opuscar-src/lemo-opuscar")


def qc(ep: str) -> list[str]:
    V = WORK / "out" / ep / "video.mp4"; fails = []; rep = {}
    pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(V)], capture_output=True, text=True).stdout)
    v = next(s for s in pr["streams"] if s["codec_type"] == "video"); a = next((s for s in pr["streams"] if s["codec_type"] == "audio"), None)
    dur = float(pr["format"]["duration"]); num, den = map(int, v["r_frame_rate"].split("/")); fps = num / den
    rep.update(res=f"{v['width']}x{v['height']}", fps=round(fps, 2), dur=round(dur, 2), mb=round(int(pr["format"]["size"]) / 1e6, 1))
    if (v["width"], v["height"]) != (1080, 1920): fails.append("resolution")
    if v["codec_name"] != "h264" or not a or a["codec_name"] != "aac": fails.append("codecs")
    if abs(fps - 30) > .01: fails.append("fps")
    if not 20 <= dur <= 60: fails.append("duration")
    e = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(V), "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
    I = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", e)[-1]); TP = float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", e)[-1])
    rep.update(lufs=I, true_peak=TP)
    if abs(I + 14) > 1: fails.append("loudness")
    if TP > -1.0: fails.append("true peak")
    e = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(V), "-vf", "blackdetect=d=0.3:pix_th=0.08,freezedetect=n=0.0008:d=1.5", "-an", "-f", "null", "-"], capture_output=True, text=True).stderr
    black = re.findall(r"black_start:([\d.]+)", e); frz = re.findall(r"freeze_start: ([\d.]+)", e)
    if black: fails.append(f"black frames {black}")
    if frz: fails.append(f"frozen frames {frz}")
    pq = subprocess.run(["node", str(H / "qc_page.mjs"), str(WORK / "web" / ep)], capture_output=True, text=True, cwd=OPUSCAR)
    pj = json.loads(pq.stdout.strip().splitlines()[-1]); rep.update(page=pj)
    if pj["caption_problems"]: fails.append("captions outside safe zone")
    if not pj["end_card_full_at"] or pj["end_card_seconds"] < 2: fails.append("end card")
    asr = {p.stem.split(".")[0]: json.loads(p.read_text())["ratio"] for p in (WORK / "vo").glob(f"{ep}_*.asr.json")}
    rep["asr_min"] = round(min(asr.values()), 2); rep["asr_low"] = {k: round(r, 2) for k, r in asr.items() if r < .9}
    rep["fails"] = fails
    print(ep, json.dumps(rep))
    return fails


if __name__ == "__main__":
    sys.exit(1 if any([qc(ep) for ep in sys.argv[1:]]) else 0)
