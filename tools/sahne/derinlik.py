#!/usr/bin/env python3
"""Fotoğraftan derinlik haritası (Depth Anything V2 *Small*, Apache-2.0; Base/Large CC-BY-NC, kullanılmaz). CPU'da birkaç saniye.
   python3 derinlik.py foto.jpg derinlik.png --model depth.onnx"""
import argparse, numpy as np, onnxruntime as ort
from PIL import Image, ImageFilter
a = argparse.ArgumentParser(); a.add_argument("foto"); a.add_argument("cikti"); a.add_argument("--model", default=__import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "varlik", "depth.onnx")); a = a.parse_args()
im = Image.open(a.foto).convert("RGB"); w, h = im.size
k = 518 / min(w, h); W, H = (max(14, round(v * k / 14) * 14) for v in (w, h))
x = (np.asarray(im.resize((W, H), Image.BICUBIC), np.float32) / 255 - [.485, .456, .406]) / [.229, .224, .225]
s = ort.InferenceSession(a.model, providers=["CPUExecutionProvider"])
d = s.run(None, {s.get_inputs()[0].name: x.transpose(2, 0, 1)[None].astype(np.float32)})[0].squeeze()
lo, hi = np.percentile(d, [1, 99]); d = np.clip((d - lo) / (hi - lo), 0, 1)
# yakın nesnenin kenarını hafif genişlet: kamera kayınca kenar yırtığı görünmez
Image.fromarray((d * 255).astype("uint8")).filter(ImageFilter.MaxFilter(5)).resize((w, h), Image.BICUBIC).filter(ImageFilter.GaussianBlur(max(w, h) / 400)).save(a.cikti)
