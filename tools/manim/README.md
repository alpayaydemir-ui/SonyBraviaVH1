# Manim (OmniFacts kodla film motoru, 17.12.2026)

[ManimCE](https://github.com/ManimCommunity/manim) 0.22 (MIT). Bilim, karşılaştırma ("X vs Y"), ölçek, sayaç ve
basit veri short'ları için. Lemo-Opuscar'ın yanında OmniFacts'e özgü ikinci görünüm; KeyfiZar kullanmaz
(kanal ayrımı: `CLAUDE.md` 4b).

## Kurulum (oturumda bir kez; pyproject'e eklenmez)
```bash
apt-get install -y libpango1.0-dev libcairo2-dev pkg-config   # manimpango derlemesi için
python3 -m venv /tmp/manim-venv && /tmp/manim-venv/bin/pip install -q manim
```
LaTeX kurulmaz: `MathTex`, `Tex`, `DecimalNumber`, `Integer` LaTeX ister; sayılar `Text` + `ValueTracker` ile yazılır.

## Deneme
`/tmp/manim-venv/bin/manim -qh --disable_caching tools/manim/ornek.py Karsilastirma -o ornek.mp4`
→ `media/videos/ornek/1920p30/ornek.mp4`, 3 sn, 1080x1920 (17.12.2026: ~2,5 sn render). `media/` depoya girmez.

## Akış
Sahne süreleri anlatımın satır zamanlarına göre `self.wait()` ile ayarlanır. Sessiz video, `"build": "external"`
yolunda Chatterbox sesi, altyazı, filigran ve bitiş kartıyla birleştirilir (`docs/PUBLISH.md`). İçerik üst %62'de,
sağ %12 Shorts arayüzüne girmez. Her bilgi kaynaklıdır (kalite tabanı).
