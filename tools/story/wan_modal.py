"""Short AI clips for story videos: Wan 2.2 TI2V-5B (Apache-2.0, open weights) on a Modal GPU.

Only for shots stock footage cannot give (supernatural moments, specific props). People stay
faceless (silhouettes, backs, hands). Runs from .github/workflows/wan-clips.yml (Modal tokens are
repository secrets). Weights are cached on the Modal volume ``omnifacts-wan``.

usage: modal run tools/story/wan_modal.py --spec <json> --out <dir> [--only "k1 k2"]
spec: {"style": "...appended to every prompt", "chars"?: {"NAME": "fixed description"},
       "clips": [{"key", "prompt", "seed"?, "frames"?, "w"?, "h"?, "cont"?}]}
(w x h: 1280x704 landscape, 704x1280 vertical for Shorts)
chars: "{NAME}" in a prompt expands to the same wording every time (costume continuity).
cont:  image-to-video from the last frame of clip <cont> (same batch); also writes <cont>_ab.mp4,
       the two clips joined into one continuous 10 s take.
init:  image-to-video from a still on disk (e.g. "frames/ep068/a_tree_noon.jpg", the last frame of an
       earlier clip: the workflow's `frames` input fetches it); the caller joins the two takes.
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
    from diffusers import AutoencoderKLWan, WanImageToVideoPipeline, WanPipeline
    from diffusers.utils import export_to_video

    t0 = time.time()
    vae = AutoencoderKLWan.from_pretrained(MODEL, subfolder="vae", torch_dtype=torch.float32)
    pipe = WanPipeline.from_pretrained(MODEL, vae=vae, torch_dtype=torch.bfloat16).to("cuda")
    vol.commit()
    print(f"model ready in {time.time() - t0:.0f} s", flush=True)
    import subprocess

    import numpy as np
    from PIL import Image
    print(f"GPU: {torch.cuda.get_device_name(0)}", flush=True)
    i2v = None  # built only when a continuation clip comes up (keeps plain clips on the fast path)
    saved = pathlib.Path("/cache/out")
    saved.mkdir(parents=True, exist_ok=True)
    done, last = [], {}
    for c in clips:
        t1 = time.time()
        prompt = f"{c['prompt'].rstrip('. ')}. {style}".strip()
        args = dict(prompt=prompt, negative_prompt=NEG, height=int(c.get("h", 704)), width=int(c.get("w", 1280)),
                    num_frames=int(c.get("frames", 121)), guidance_scale=5.0,
                    num_inference_steps=int(c.get("steps", 50)),
                    generator=torch.Generator("cuda").manual_seed(int(c.get("seed", 42))))
        if c.get("cont") or c.get("init_bytes"):
            if i2v is None:
                i2v = WanImageToVideoPipeline.from_pretrained(MODEL, vae=pipe.vae, text_encoder=pipe.text_encoder,
                                                              tokenizer=pipe.tokenizer, transformer=pipe.transformer,
                                                              scheduler=pipe.scheduler, torch_dtype=torch.bfloat16)
                i2v.to("cuda")
            import io
            start = last[c["cont"]] if c.get("cont") else Image.open(io.BytesIO(c["init_bytes"])).convert("RGB")
            frames = i2v(image=start, **args).frames[0]
        else:
            frames = pipe(**args).frames[0]
        last[c["key"]] = Image.fromarray((np.clip(frames[-1], 0, 1) * 255).astype("uint8"))
        path = f"/tmp/{c['key']}.mp4"
        export_to_video(frames, path, fps=24)
        done.append({"key": c["key"], "mp4": pathlib.Path(path).read_bytes(), "s": time.time() - t1})
        (saved / f"{c['key']}.mp4").write_bytes(done[-1]["mp4"])  # survives a cancelled run
        vol.commit()
        if c.get("cont"):  # one continuous take: A + B without B's first (repeated) frame
            ab = f"/tmp/{c['cont']}_ab.mp4"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", f"/tmp/{c['cont']}.mp4", "-i", path,
                            "-filter_complex", "[1]trim=start_frame=1,setpts=PTS-STARTPTS[b];[0][b]concat=n=2:v=1",
                            "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", ab], check=True)
            done.append({"key": f"{c['cont']}_ab", "mp4": pathlib.Path(ab).read_bytes(), "s": 0.0})
        print(f"{c['key']}: {time.time() - t1:.0f} s", flush=True)
    return done


@app.function(image=modal.Image.debian_slim(python_version="3.11"), volumes={"/cache": vol}, timeout=600)
def fetch_saved(keys: list[str]) -> dict:
    """Clips an earlier (cancelled or failed) run already saved on the volume: no GPU, no model load."""
    saved = pathlib.Path("/cache/out")
    return {k: (saved / f"{k}.mp4").read_bytes() for k in keys if (saved / f"{k}.mp4").exists()}


@app.local_entrypoint()
def main(spec: str, out: str, only: str = ""):
    data = json.loads(pathlib.Path(spec).read_text())
    keys = only.split()
    chars = data.get("chars", {})
    clips = []
    for c in data["clips"]:
        if keys and c["key"] not in keys:
            continue
        c = dict(c)
        if c.get("init"):
            c["init_bytes"] = pathlib.Path(c.pop("init")).read_bytes()
        for name, desc in chars.items():
            c["prompt"] = c["prompt"].replace("{" + name + "}", desc)
        clips.append(c)
    have = {c["key"] for c in clips}
    for c in clips:
        if c.get("cont") and c["cont"] not in have:
            raise SystemExit(f"{c['key']}: cont={c['cont']} must be in the same run")
    outdir = pathlib.Path(out)
    outdir.mkdir(parents=True, exist_ok=True)
    # resume: clips with an init image (no in-run chain) that the volume already holds are not generated again
    solo = [c["key"] for c in clips if not c.get("cont") and not any(x.get("cont") == c["key"] for x in clips)]
    for k, mp4 in fetch_saved.remote(solo).items():
        (outdir / f"{k}.mp4").write_bytes(mp4)
        print(f"{k}: from volume", flush=True)
    clips = [c for c in clips if not (outdir / f"{c['key']}.mp4").exists()]
    if not clips:
        (outdir / "MALIYET.txt").write_text("all clips from volume, no GPU\n")
        return
    t0 = time.time()
    total = 0.0
    per = 7  # clips per GPU container: parallel batches, each pays ~4 min model load
    groups = []  # a clip and its continuations stay together, in order, in one container
    for c in clips:
        if c.get("cont"):
            next(g for g in groups if any(x["key"] == c["cont"] for x in g)).append(c)
        else:
            groups.append([c])
    batches, cur = [], []
    for g in groups:
        if cur and len(cur) + len(g) > per:
            batches.append(cur)
            cur = []
        cur += g
    if cur:
        batches.append(cur)
    for res in generate.starmap([(b, data.get("style", "")) for b in batches]):
        for r in res:
            (outdir / f"{r['key']}.mp4").write_bytes(r["mp4"])
            total += r["s"]
    wall = time.time() - t0
    line = (f"{len(clips)} clip, GPU üretim {total / 60:.1f} dk, toplam {wall / 60:.1f} dk, "
            f"tahmini maliyet ~{(total + 240 * len(batches)) / 3600 * USD_PER_HOUR:.2f} $ ({GPU} x{len(batches)})")
    (outdir / "MALIYET.txt").write_text(line + "\n")
    print(line)
