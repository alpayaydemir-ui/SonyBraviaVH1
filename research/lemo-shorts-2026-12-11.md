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
| ep059 Advent 19 Kwanzaa | 26.12 14:00 | 28 Risograph Print |
| ep060 Advent 20 kar = berrak buz | 27.12 14:00 | 44 Blueprint |
| ep061 Advent 21 dişi ren geyikleri | 28.12 14:00 | 13 Colored-Pencil Science Illustration |
| ep062 Advent 22 ısı kaybı başlık efsanesi | 29.12 14:00 | 93 Thermal Camera |
| ep005-r01 tek foton | 14.12 17:00 | 74 Firefly Pointillism |
| ep013-r10 Pele'nin saçı | 15.12 17:00 | 75 Flow-field Wind Lines |
| ep010-r01 Portekiz savaş gemisi | 16.12 17:00 | 77 Neon Tubes |
| ep006-r02 donan kurbağa | 17.12 17:00 | 10 Watercolor Brush |
| ep007-r10 dilimli ekmek yasağı | 18.12 17:00 | 39 Pictogram Motion |
| ep004-r01 Europa okyanusu | 19.12 17:00 | 47 Line-Art Cutaway |
| ep003-r07 barreleye | 20.12 17:00 | 91 Security X-ray |
| ep011-r02 Satürn küvette | 21.12 17:00 | 40 Bauhaus Shapes |
| ep005-r09 ikiz parmak izi | 22.12 17:00 | 50 Pen Plotter |
| ep008-r06 Point Nemo | 23.12 17:00 | 92 Radar Sweep Documentary |
| ep013-r09 siyah→beyaz lav | 24.12 17:00 | 21 Chinese Ink Wash |
| ep010-r02 dev kalamar | 25.12 17:00 | 72 1-bit Dither |
| ep012-r10 Stegosaurus ikinci beyin | 26.12 17:00 | 16 Chalkboard |

## Notlar
- Data Storytelling (ep055): yalnız anlatımdaki gerçek sayılar çizildi (1991–2020, ≥1 inç,
  %10 altı, %90 üstü, eski haritaya göre düşüş); uydurma harita/veri yok.
- Gilded Illumination (ep054): Uncial başlıklar okunaksız ("Hafez" → "Dafez" gibi) → başlıklar
  IM Fell English SC; Uncial yalnız bitiş kartında.
- İlk render'larda renk aralığı iki kez dönüştürülmüştü (soluk görüntü) → `render.sh` düzeltildi,
  ep053/054 yeniden yüklendi.
- Stil değişiklikleri: ep059 Woodcut → **28 Risograph** (Woodcut tek renk; kinara'nın kırmızı/yeşil/siyahı
  gerekli). ep060 Microscope → **44 Blueprint** (Microscope gerçek lisanslı mikrograf ister).
  ep007-r10 Constructivist Montage → **39 Pictogram Motion** (Montage gerçek arşiv görüntüsü ister).
- ep012-r01 (13.12) bilerek klasik kaldı: o gün 15:17'de yükleniyor, yeni yolun ilk üretim koşusu için riskli.
- Kaynak kontrolleri: Point Nemo kerterizleri/mesafeleri büyük daire formülüyle hesaplandı
  (Ducie 357° 2.694 km, Motu Nui 31,5° 2.692 km, Maher Adası 182° 2.683 km; anlatım 2.688 km).
  Satürn: genişlik 9,1× Dünya, ortalama yoğunluk 0,687 g/cm³ → küre suda 1,255 R batar; halka
  175.000 mil ≈ 4,67 Satürn yarıçapı (NASA). Europa: çap 3.122 km, katmanlar ölçeksiz diye yazıldı.
  Kalamar: tür 1925'te tanımlandı (M. hamiltoni). Europa Clipper 2024'te fırlatıldı.
- ep013-r10 klibi 5,6 MB (ince akış çizgileri; CRF 36/40 denendi, kalite düştü → kalite tercih edildi).
