#!/usr/bin/env python3
"""Hareketli grafik short'u: anlatım + film dosyası → 1080x1920 video.mp4 (ücretsiz, CPU; bkz. README.md).

  python3 tools/hareket/hareket.py kareler FILM --ses KLASOR [--an 0.05,1.5,…]   önce karelere bak (geçişler dahil)
  python3 tools/hareket/hareket.py yap FILM --ses KLASOR --out CIKTI             video.mp4 + thumbnail.jpg + kadraj denetimi
  --zaman ornek/ekmek_zaman.json : ses yokken deneme (video sessiz olur)

FILM = filmler/FILM.py + FILM.js. KLASOR = narrate.yml çıktısı: her satır için <id>.mp3 ve kelime zamanlı <id>.json ("cues").
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

BURASI = Path(__file__).resolve().parent
KOK = BURASI.parents[1]
IS = Path(os.environ.get("HAREKET_WORK", KOK / "out" / "hareket"))
ALTYAZI_HARF = 21
CORT = {**os.environ, "HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1"}


# ── zamanlama ──
def kelimeler(metin: str, cues: list) -> list[list]:
    """Anlatıcının [baş, son, metin] parçaları → metindeki her kelime için [kelime, baş, son].
    Bir parçada birden çok kelime varsa süre harf sayısına göre bölünür; sayı tutmazsa bütün satır öyle bölünür."""
    def bol(ks, a, b):
        L = [0]
        for k in ks:
            L.append(L[-1] + len(k) + 1)
        return [[k, a + (b - a) * x / L[-1], a + (b - a) * y / L[-1]] for k, x, y in zip(ks, L, L[1:])]
    hedef = metin.split()
    duz = [k for a, b, t in cues for k in bol(t.split(), float(a), float(b)) if t.strip()]
    if len(duz) != len(hedef):
        duz = bol(hedef, float(cues[0][0]), float(cues[-1][1]))
    return [[h, a, b] for h, (_, a, b) in zip(hedef, duz)]


def anlatim(film, klasor: Path, cikti: Path) -> list[dict]:
    """Satır kliplerini baştaki/sondaki sessizliği kırparak dizer → cikti (wav), [{bas, son, kelime}]."""
    import numpy as np
    sr, t = 48000, .12
    parca, out = [np.zeros(int(t * sr))], []
    for i, (kimlik, metin) in enumerate(film.SATIR):
        ses = next(p for p in (klasor / f"{kimlik}{u}" for u in (".mp3", ".wav")) if p.exists())
        ham = subprocess.run(["ffmpeg", "-v", "error", "-i", str(ses), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True, check=True).stdout
        x = np.frombuffer(ham, np.float32).astype(float)
        dolu = np.flatnonzero(np.abs(x) > np.abs(x).max() * 10 ** (-38 / 20))
        a, b = max(0, dolu[0] - int(.01 * sr)), min(len(x), dolu[-1] + int(.03 * sr))
        x, kay = x[a:b], a / sr
        k = kelimeler(metin, json.loads((klasor / f"{kimlik}.json").read_text(encoding="utf-8"))["cues"])
        sure = len(x) / sr
        out.append({"bas": round(t, 3), "son": round(t + sure, 3),
                    "kelime": [[w, round(t + min(max(p - kay, 0), sure), 3), round(t + min(max(q - kay, 0), sure), 3)] for w, p, q in k]})
        ara = 0 if i == len(film.SATIR) - 1 else getattr(film, "ARA", .28)
        parca += [x, np.zeros(int(ara * sr))]
        t += sure + ara
    _wav(cikti, np.concatenate(parca), sr)
    return out


def _wav(yol: Path, x, sr: int) -> None:
    import wave

    import numpy as np
    with wave.open(str(yol), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(sr)
        f.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


# ── sayfa ──
def altyazi(zaman: list[dict], son: float, atla: int = 1) -> list[tuple]:
    """Kelime grupları: (baş, son, kelimeler). atla: ekranda zaten başlık olarak duran ilk satır(lar)."""
    out = []
    for c in zaman[atla:]:
        gr, u = [], []
        for k in c["kelime"]:
            if u and (len(" ".join(x[0] for x in [*u, k])) > ALTYAZI_HARF or u[-1][0][-1] in ",.;:?!"):
                gr.append(u)
                u = []
            u.append(k)
        gr.append(u)
        for j, u in enumerate(gr):
            bitis = gr[j + 1][0][1] - .05 if j + 1 < len(gr) else min(c["son"] + .18, son - .05)
            out.append((u[0][1] - (.05 if j else .02), bitis, u))
    return out


def sayfa(film, js: str, zaman: list[dict], sesli: bool = True) -> str:
    def an(satir: int, bas: str, kacinci: int = 0) -> float:
        """satir. satırda bas ile başlayan (kacinci.) kelimenin söylenmeye başladığı an."""
        return [k[1] for k in zaman[satir]["kelime"] if k[0].lower().startswith(bas.lower())][kacinci]
    son = round(zaman[-1]["son"] + getattr(film, "KUYRUK", 1.5), 2)
    C = film.isaretler(an, zaman)
    ay = altyazi(zaman, son, getattr(film, "BASLIK_SATIRI", 1))
    kap = "".join(f'<div id="ay{n}" class="clip ay" data-start="{a:.3f}" data-duration="{b - a:.3f}" data-track-index="90"><span class="hap">'
                  + " ".join(f'<b id="k{n}_{i}">{k[0]}</b>' for i, k in enumerate(u)) + "</span></div>" for n, (a, b, u) in enumerate(ay))
    kjs = "".join(f'tl.set("#k{n}_{i}",{{color:"#F5B93F"}},{k[1]:.3f});' + (f'tl.set("#k{n}_{i}",{{color:"#FFFFFF"}},{u[i + 1][1]:.3f});' if i + 1 < len(u) else "")
                  for n, (_, _, u) in enumerate(ay) for i, k in enumerate(u))
    ses = f'<audio id="ses" src="assets/ses.wav" data-start="0" data-duration="{son}" data-track-index="92" data-volume="1"></audio>' if sesli else ""
    kalip = (BURASI / "sayfa.html").read_text(encoding="utf-8")
    for ad, deger in {"@SON@": str(son), "@SAHNELER@": "".join(film.sahneler(C, son)), "@ALTYAZI@": kap, "@SES@": ses, "@C@": json.dumps(C),
                      "@JS@": (BURASI / "ortak.js").read_text(encoding="utf-8") + js + kjs}.items():
        kalip = kalip.replace(ad, deger)
    return kalip


def denetle(html: str) -> list[str]:
    """Render'dan önce yakalanan hatalar: sahne boşluğu, geç açılan sahne, olmayan nesneye hareket, iki kez kullanılan kimlik."""
    hata, son = [], float(re.search(r'id="root"[^>]*data-duration="([\d.]+)"', html).group(1))
    s = [(m[0], float(m[1]), float(m[1]) + float(m[2])) for m in re.findall(r'<div id="(\w+)" class="clip sahne" data-start="([\d.]+)" data-duration="([\d.]+)"', html)]
    if s[0][1] > 0 or s[-1][2] < son - .01:
        hata.append("ilk sahne 0'da başlamalı, son sahne videonun sonuna kadar sürmeli")
    hata += [f"{a[0]} → {b[0]}: örtüşme {a[2] - b[1]:.2f} sn (en az 0,1; geçiş sırasında arka plan görünür)" for a, b in zip(s, s[1:]) if a[2] - b[1] < .1 - 1e-6]
    govde, js = html.split("<script>const C=", 1)
    hepsi = re.findall(r'\bid="([\w]+)"', govde)
    kimlik = set(hepsi)
    hata += [f"#{k} kimliği {hepsi.count(k)} kez kullanılmış (JS hepsini birden oynatır)" for k in kimlik if hepsi.count(k) > 1]
    for q, ek in set(re.findall(r'["\',]#(\w+)["\',](\s*\+)?', js)):  # "#d" + i → d ile başlayan bir kimlik yeter
        if not re.fullmatch(r"[0-9A-Fa-f]{6}", q) and not (any(k.startswith(q) for k in kimlik) if ek else q in kimlik):
            hata.append(f"JS'te geçen #{q} sayfada yok")
    return sorted(hata)


# ── üretim ──
def calis(*k, cwd=None, **kw):
    return subprocess.run([str(x) for x in k], cwd=cwd, env=CORT, check=True, **kw)


def kur(film_adi: str, ses: Path | None, zaman: Path | None, muzik: bool | Path) -> tuple[Path, object, float]:
    sys.path.insert(0, str(BURASI))
    yer = importlib.util.spec_from_file_location(film_adi, BURASI / "filmler" / f"{film_adi}.py")
    film = importlib.util.module_from_spec(yer)
    yer.loader.exec_module(film)
    w = IS / film_adi
    (w / "assets" / "fonts").mkdir(parents=True, exist_ok=True)
    if not (BURASI / "node_modules").exists():
        sys.exit("önce: bash tools/hareket/kur.sh")
    if not (w / "node_modules").exists():
        (w / "node_modules").symlink_to(BURASI / "node_modules")
    shutil.copy(BURASI / "package.json", w)
    shutil.copy(BURASI / "node_modules/gsap/dist/gsap.min.js", w / "assets")
    for f in ("anton/Anton-Regular.ttf", "archivoblack/ArchivoBlack-Regular.ttf"):
        shutil.copy(KOK / "assets" / "fonts" / f, w / "assets" / "fonts")
    z = anlatim(film, ses, w / "anlatim.wav") if ses else json.loads(zaman.read_text(encoding="utf-8"))
    html = sayfa(film, (BURASI / "filmler" / f"{film_adi}.js").read_text(encoding="utf-8"), z, bool(ses))
    (w / "index.html").write_text(html, encoding="utf-8")
    if hata := denetle(html):
        sys.exit("HATA\n- " + "\n- ".join(hata))
    son = float(re.search(r'id="root"[^>]*data-duration="([\d.]+)"', html).group(1))
    if ses:
        karistir(film, json.loads(re.search(r"const C=(\{.*?\}),SON", html).group(1)), w, son, muzik)
    r = subprocess.run(["npx", "hyperframes", "lint"], cwd=w, env=CORT, capture_output=True, text=True)
    if not re.search(r"\b0 error", r.stdout + r.stderr):
        sys.exit((r.stdout + r.stderr)[-2500:])
    return w, film, son


def karistir(film, C: dict, w: Path, son: float, muzik: bool | Path) -> None:
    """Anlatım + efekt + müzik → -14 LUFS, TP ≤ -2. muzik: False yok, True kodla üretilen fon, Path hazır parça."""
    import wave

    import efekt
    import numpy as np
    with wave.open(str(w / "anlatim.wav")) as f:
        v = np.frombuffer(f.readframes(f.getnframes()), "<i2") / 32768
    x = np.zeros(int(son * efekt.SR))
    x[:min(len(x), len(v))] = v[:len(x)] / np.abs(v).max() * .8
    _wav(w / "karisik.wav", x + efekt.iz(film.efektler(C), son)[:len(x)] * .32, efekt.SR)
    kaynak = w / "karisik.wav"
    if muzik:
        sys.path.insert(0, str(KOK / "src"))
        from omnifacts import music
        yatak = muzik if isinstance(muzik, Path) else music.make_ambient(son, w / "muzik.wav", mood=getattr(film, "MOD", "neutral"), seed=len(film.SATIR))
        kaynak = music.mix_music(w / "karisik.wav", yatak, w / "muzikli.wav", music_db=-17 if yatak is muzik else -20)
    olc = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(kaynak), "-af", "loudnorm=I=-14:TP=-2:LRA=11:print_format=json", "-f", "null", "-"], capture_output=True, text=True).stderr
    m = json.loads(olc[olc.rindex("{"):olc.rindex("}") + 1])
    calis("ffmpeg", "-v", "error", "-y", "-i", kaynak, "-af", f"loudnorm=I=-14:TP=-2:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
          f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}", "-ar", "48000", w / "assets" / "ses.wav")


def kareler(w: Path, anlar: list[float]) -> Path:
    shutil.rmtree(w / ".hyperframes" / "artifacts" / "snapshots", ignore_errors=True)
    calis("npx", "hyperframes", "snapshot", "--at", ",".join(f"{a:.2f}" for a in anlar), cwd=w, stdout=subprocess.DEVNULL)
    k = w / "kareler"
    shutil.rmtree(k, ignore_errors=True)
    k.mkdir()
    for i, p in enumerate(sorted((w / ".hyperframes").rglob("frame-*.png"))):
        shutil.copy(p, k / f"{i:03d}.png")
    n = len(list(k.glob("*.png")))
    calis("ffmpeg", "-v", "error", "-y", "-framerate", "1", "-i", k / "%03d.png", "-vf", f"scale=240:-1,tile=8x{(n + 7) // 8}:padding=6", "-frames:v", "1", w / "kareler.jpg")
    return w / "kareler.jpg"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("is_", choices=("kareler", "yap"))
    ap.add_argument("film")
    ap.add_argument("--ses", type=Path)
    ap.add_argument("--zaman", type=Path)
    ap.add_argument("--an", help="virgülle saniyeler; boşsa her geçişin ortası + sahne ortaları")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--muziksiz", action="store_true")
    ap.add_argument("--muzik", type=Path, help="hazır sözsüz parça (ör. ACE-Step); yoksa kodla üretilen fon")
    a = ap.parse_args()
    if bool(a.ses) == bool(a.zaman):
        ap.error("--ses KLASOR ya da --zaman DOSYA ver")
    w, film, son = kur(a.film, a.ses, a.zaman, a.muzik or not a.muziksiz)
    if a.is_ == "kareler":
        bas = [float(x) for x in re.findall(r'class="clip sahne" data-start="([\d.]+)"', (w / "index.html").read_text(encoding="utf-8"))]
        anlar = [float(x) for x in a.an.split(",")] if a.an else sorted({.05, *(b + d for b in bas[1:] for d in (.1, .2, .35)), *((p + q) / 2 for p, q in zip(bas, [*bas[1:], son]))})
        print(kareler(w, anlar))
        return 0
    out = a.out or w / "cikti"
    out.mkdir(parents=True, exist_ok=True)
    calis("npx", "hyperframes", "render", "--quality", "looks", "-o", w / "ham.mp4", cwd=w, stdout=subprocess.DEVNULL)
    calis("ffmpeg", "-v", "error", "-y", "-i", w / "ham.mp4", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
          "-movflags", "+faststart", out / "video.mp4")
    calis("ffmpeg", "-v", "error", "-y", "-ss", str(getattr(film, "KAPAK", 1.6)), "-i", out / "video.mp4", "-frames:v", "1", "-q:v", "3", out / "thumbnail.jpg")
    print(out / "video.mp4", flush=True)
    return subprocess.run([sys.executable, str(BURASI.parent / "sahne" / "kadraj_say.py"), str(out / "video.mp4")]).returncode


if __name__ == "__main__":
    sys.exit(main())
