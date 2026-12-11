# Lemo-Opuscar dönemi: Shorts (11.12.2026)

Alpay: shortlar birbirine benzemeye başladı → bir süre Shorts Lemo-Opuscar stilleriyle.
Kaynak: https://lemomo-ai.github.io/lemo-opuscar/ (github.com/lemomo-ai/lemo-opuscar, kod MIT).
STYLE.md/docs CC BY-NC: okundu, uygulandı, **depoya kopyalanmadı**. ✦ stiller (Manga Panels,
Text Flash Cuts, Comic History) kullanılmadı. Numara = Lemo galeri sırası (`style.json` "num").

## Nasıl
- Kod: `tools/lemo/` (kendi kodumuz): `lib.js` sayfa motoru (Lemo render sözleşmesi:
  `window.render(t)`), `films/<id>.js` film başına stil + sahneler, `prep.py` (metin + zaman),
  `render.sh` (Lemo klonundaki `core/render/video.mjs` ile kare kare çizim, ffmpeg).
- **Advent (dış üretim):** ses = mevcut videonun ses izi, **değiştirilmeden kopyalandı**
  (Chatterbox anlatıcı + müzik; -14 LUFS, TP ≈ -2 dBTP). Altyazı zamanı: aynı sesten
  Whisper (small.en/base.en, /tmp'de geçici) kelime zamanları, metin episode.json'dan
  (difflib hizalama). Süre aynı. Filigran ("OmniFacts" köşe), DAY rozeti ve bitiş kartı
  ("Follow OmniFacts for more! + FOLLOW") her filmde, o stilin diliyle çizildi.
  Video `media/epNNN` dalında değiştirildi (küçük resim yeni videodan).
- **Otomatik Shorts (shorts.yml):** `assets/clips/<id>-lemo.mp4` (720x1280, CRF 32, sessiz)
  + json `"frame": "full"`. `shorts.py`: tüm klipler "full" ise her çekim klip, tam kare
  9:16, klip zamanı = Short zamanı (`offset = çekim başı`). Ses, altyazı, başlık, filigran,
  bitiş kartı ve zamanlama bizim hattımızdan. Klip zamanlaması tahmini (2,45 kelime/sn,
  `prep.py --short`); çekimler zaten ~3 sn'de bir kesiliyor.

## Stil tablosu (yayın sırasıyla; art arda aynı stil yok, hepsi yeni)
| Short | Yayın | Lemo stil |
|---|---|---|
| ep053 Advent 13 baston şeker | 20.12 14:00 | 34 Pop Art |
| ep054 Advent 14 gündönümü/Yalda | 21.12 14:00 | 27 Gilded Illumination |
| ep055 Advent 15 beyaz Noel | 22.12 14:00 | 94 Data Storytelling |
| ep005-r01 tek foton | 14.12 17:00 | 74 Firefly Pointillism |

## Notlar
- Data Storytelling (ep055): yalnız anlatımdaki gerçek sayılar çizildi (1991–2020, ≥1 inç,
  %10 altı, %90 üstü, eski haritaya göre düşüş); uydurma harita/veri yok.
- Gilded Illumination (ep054): Uncial başlıklar okunaksız ("Hafez" → "Dafez" gibi) → başlıklar
  IM Fell English SC; Uncial yalnız bitiş kartında.
- İlk render'larda renk aralığı iki kez dönüştürülmüştü (soluk görüntü) → `render.sh` düzeltildi,
  ep053/054 yeniden yüklendi.
