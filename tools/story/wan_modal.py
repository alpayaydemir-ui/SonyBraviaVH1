"""Short AI clips for story videos: Wan 2.2 TI2V-5B (Apache-2.0, open weights) on a Modal GPU.

Only for shots stock footage cannot give (supernatural moments, specific props). People stay
faceless (silhouettes, backs, hands). Runs from .github/workflows/wan-clips.yml (Modal tokens are
repository secrets). Weights are cached on the Modal volume ``omnifacts-wan``.

usage: modal run tools/story/wan_modal.py --spec <json> --out <dir> [--only "k1 k2"]
spec: {"style": "...appended to every prompt", "clips": [{"key", "prompt", "seed"?, "frames"?, "w"?, "h"?}]}
(w x h: 1280x704 landscape, 704x1280 vertical for Shorts)
"""
import json
import pathlib
import time

import modal

MODEL = "Wan-AI/Wan2.2-TI2V-5B-Diffusers"
GPU = "H100"
USD_PER_HOUR = 3.95  # Modal H100 list price, for the cost line only
NEG = ("bright saturated colors, overexposed, cartoon, anime, painting, illustration, CGI, 3d render, "
       "text, subtitles, watermark, logo, blurry, low quality, jpeg artifacts, deformed, disfigured, "
       "extra limbs, extra fingers, malformed hands, distorted face, static frame, still picture")

app = modal.App("omnifacts-wan")
vol = modal.Volume.from_name("omnifacts-wan", create_if_missing=True)
image = (modal.Image.debian_slim(python_version="3.11")
         .apt_install("ffmpeg")
         .pip_install("torch==2.6.0", "diffusers==0.35.1", "transformers==4.51.3", "accelerate==1.6.0",
                      "ftfy", "sentencepiece", "imageio", "imageio-ffmpeg", "hf_transfer",
                      "huggingface_hub==0.34.4")
         .env({"HF_HOME": "/cache/hf", "HF_HUB_ENABLE_HF_TRANSFER": "1"}))


@app.function(image=image, gpu=GPU, volumes={"/cache": vol}, timeout=3 * 3600)
def generate(clips: list[dict], style: str) -> list[dict]:
    import torch
    from diffusers import AutoencoderKLWan, WanPipeline
    from diffusers.utils import export_to_video

    t0 = time.time()
    vae = AutoencoderKLWan.from_pretrained(MODEL, subfolder="vae", torch_dtype=torch.float32)
    pipe = WanPipeline.from_pretrained(MODEL, vae=vae, torch_dtype=torch.bfloat16).to("cuda")
    vol.commit()
    print(f"model ready in {time.time() - t0:.0f} s", flush=True)
    done = []
    for c in clips:
        t1 = time.time()
        prompt = f"{c['prompt'].rstrip('. ')}. {style}".strip()
        frames = pipe(prompt=prompt, negative_prompt=NEG, height=int(c.get("h", 704)), width=int(c.get("w", 1280)),
                      num_frames=int(c.get("frames", 121)), guidance_scale=5.0,
                      num_inference_steps=int(c.get("steps", 50)),
                      generator=torch.Generator("cuda").manual_seed(int(c.get("seed", 42)))).frames[0]
        path = f"/tmp/{c['key']}.mp4"
        export_to_video(frames, path, fps=24)
        done.append({"key": c["key"], "mp4": pathlib.Path(path).read_bytes(), "s": time.time() - t1})
        print(f"{c['key']}: {time.time() - t1:.0f} s", flush=True)
    return done


@app.local_entrypoint()
def main(spec: str, out: str, only: str = ""):
    data = json.loads(pathlib.Path(spec).read_text())
    keys = only.split()
    clips = [c for c in data["clips"] if not keys or c["key"] in keys]
    outdir = pathlib.Path(out)
    outdir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    total = 0.0
    per = 7  # clips per GPU container: parallel batches, each pays ~4 min model load
    batches = [clips[i:i + per] for i in range(0, len(clips), per)]
    for res in generate.starmap([(b, data.get("style", "")) for b in batches]):
        for r in res:
            (outdir / f"{r['key']}.mp4").write_bytes(r["mp4"])
            total += r["s"]
    wall = time.time() - t0
    line = (f"{len(clips)} clip, GPU üretim {total / 60:.1f} dk, toplam {wall / 60:.1f} dk, "
            f"tahmini maliyet ~{(total + 240 * len(batches)) / 3600 * USD_PER_HOUR:.2f} $ ({GPU} x{len(batches)})")
    (outdir / "MALIYET.txt").write_text(line + "\n")
    print(line)
