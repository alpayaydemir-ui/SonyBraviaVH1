#!/usr/bin/env python3
"""Short gerçekten değişiyor mu? Yazı/altyazı değil *görüntü* değişimini sayar.
   python3 kadraj_say.py video.mp4 [...]    çıkış 1: en az bir video zayıf
0,25 sn'de bir 27x48 bulanık renkli kareye iner; ani ve büyük değişim = yeni kadraj. Kaba bir ölçüdür: karar değil uyarı verir."""
import subprocess, sys, numpy as np
ESIK, AZAMI_SABIT = 0.085, 4.0
kotu = False
for f in sys.argv[1:]:
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-vf", "fps=4,scale=27:48:flags=area,boxblur=2:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    k = np.frombuffer(r, np.uint8).reshape(-1, 48, 27, 3).astype(np.float32) / 255
    if len(k) < 4: print(f"HATA  {f}: video okunamadı ya da 1 sn'den kısa"); kotu = True; continue
    d = np.abs(np.diff(k, axis=0)).mean((1, 2, 3)); an = [0.0]
    for i, v in enumerate(d):
        t = (i + 1) / 4
        if v > ESIK and t - an[-1] >= 0.75: an.append(t)
    son = len(k) / 4; bos = max(b - a for a, b in zip(an, an[1:] + [son])); ilk = an[1] if len(an) > 1 else son
    zayif = bos > AZAMI_SABIT or ilk > 3; kotu |= zayif
    print(f"{'ZAYIF' if zayif else 'iyi  '} {f.split('/')[-1]:32} süre {son:5.1f}  kadraj {len(an):3}  en uzun sabit {bos:4.1f} sn  ilk değişim {ilk:4.1f} sn  hareket {d.mean()*1000:5.1f}")
sys.exit(kotu)
