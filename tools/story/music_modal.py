"""Film score cues for story videos: ACE-Step v1 3.5B (code and weights Apache-2.0) on a Modal GPU.

Instrumental only. Each cue covers one section of the story; story.py places the cues on the
timeline, crossfades them and ducks them under the narration. Runs from
.github/workflows/wan-clips.yml with script=music (Modal tokens are repository secrets). Weights are
cached on the Modal volume ``omnifacts-wan``.

usage: modal run tools/story/music_modal.py --spec <json> --out <dir> [--only "k1 k2"]
spec: {"style": "tags appended to every cue", "cues": [{"key", "prompt", "dur", "seed"?}]}
"""
import json
import pathlib
import time

import modal

ACE_COMMIT = "2571b814cadfee592e10db0daa14a629148981e9"  # github.com/ace-step/ACE-Step
GPU = "L40S"
USD_PER_HOUR = 1.95  # Modal L40S list price, for the cost line only

app = modal.App("omnifacts-music")
vol = modal.Volume.from_name("omnifacts-wan", create_if_missing=True)
image = (modal.Image.debian_slim(python_version="3.11")
         .apt_install("git", "ffmpeg", "libsndfile1")
         .pip_install("torch==2.6.0", "torchaudio==2.6.0", "torchvision==0.21.0", "hf_transfer")
         .pip_install(f"git+https://github.com/ace-step/ACE-Step.git@{ACE_COMMIT}")
         .env({"HF_HOME": "/cache/hf", "HF_HUB_ENABLE_HF_TRANSFER": "1"}))


@app.function(image=image, gpu=GPU, volumes={"/cache": vol}, timeout=3600)
def generate(cues: list[dict], style: str) -> list[dict]:
    import subprocess

    from acestep.pipeline_ace_step import ACEStepPipeline

    pipe = ACEStepPipeline(checkpoint_dir="/cache/acestep", dtype="bfloat16")
    done = []
    for c in cues:
        t1 = time.time()
        tags = ", ".join(x for x in (c["prompt"], style) if x)
        wav = f"/tmp/{c['key']}.wav"
        pipe(format="wav", audio_duration=float(c["dur"]), prompt=tags, lyrics="[instrumental]",
             infer_step=c.get("steps", 60), guidance_scale=15.0, scheduler_type="euler", cfg_type="apg",
             omega_scale=10.0, manual_seeds=[int(c.get("seed", 1))], guidance_interval=0.5,
             guidance_interval_decay=0.0, min_guidance_scale=3.0, use_erg_tag=True, use_erg_lyric=True,
             use_erg_diffusion=True, oss_steps="", guidance_scale_text=0.0, guidance_scale_lyric=0.0,
             save_path=wav)
        vol.commit()  # keep the downloaded weights even if a later cue fails
        flac = f"/tmp/{c['key']}.flac"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", wav, "-c:a", "flac", flac], check=True)
        s = time.time() - t1
        done.append({"key": c["key"], "flac": pathlib.Path(flac).read_bytes(), "s": s})
        print(f"{c['key']}: {c['dur']} s audio in {s:.0f} s", flush=True)
    return done


@app.local_entrypoint()
def main(spec: str, out: str, only: str = ""):
    data = json.loads(pathlib.Path(spec).read_text())
    keys = only.split()
    cues = [c for c in data["cues"] if not keys or c["key"] in keys]
    outdir = pathlib.Path(out)
    outdir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    total = 0.0
    for r in generate.remote(cues, data.get("style", "")):
        (outdir / f"{r['key']}.flac").write_bytes(r["flac"])
        total += r["s"]
    wall = time.time() - t0
    line = (f"{len(cues)} cue, GPU üretim {total / 60:.1f} dk, toplam {wall / 60:.1f} dk, "
            f"tahmini maliyet ~{wall / 3600 * USD_PER_HOUR:.2f} $ ({GPU})")
    (outdir / "MALIYET.txt").write_text(line + "\n")
    print(line)
