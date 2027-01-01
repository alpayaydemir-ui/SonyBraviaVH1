# Hareketli grafik short'u (HyperFrames, ücretsiz, CPU, 25.12.2026)

**Ne için:** hikâyeyi olayla anlatan hareketli grafik short'u: bıçak keser, damga vurur, uçak sahneyi siler.
**Kanal:** yöntem hepsi, bu görünüm OmniFacts'in

Hikâyeyi yazıyla değil **olayla** anlatan çizim short'u: bıçak keser, damga vurur, uçak sahneyi siler, makine dilimi fırlatır.
Görünüm OmniFacts'indir; başka kanalda renk, çizim ve yazı baştan yapılır (`CLAUDE.md` 4b/4c). Örnek: `filmler/ekmek.py` + `ekmek.js`.

Aynı metin ve sesle ölçüm (`tools/sahne/kadraj_say.py`, 25.12): Lemo 39 kartları en uzun sabit 8,8 sn / 8 kadraj (ZAYIF) → bu şablon 3,2 sn / 12 kadraj (iyi).
**İzlenmeyi artırdığı henüz kanıtlanmadı**; plan aşağıda.

## Ne zaman
- Uygun: içinde olay ve nesne olan konu (tuhaf yasa, "gerçekten oldu mu?", hayvanlı deyim, icat). Uygun değil: gerçek fotoğrafın asıl olduğu konu (canlı, yer, eser) → klasik hat ya da `tools/sahne/`.
- İlk örnek ~20 dk'da hazırlandı; render ~2–4 dk. Partide en çok 2 short; art arda iki short bu görünümde olmaz.

## Adımlar
```bash
bash tools/hareket/kur.sh                                                        # bir kez, ~20 sn
python3 tools/hareket/hareket.py kareler ekmek --zaman tools/hareket/ornek/ekmek_zaman.json   # sessiz deneme
python3 tools/hareket/hareket.py yap ep190 --ses /tmp/voice/ep190 --out /tmp/out/ep190
```
1. Metin: `episodes/epNNN/episode.json` (`"build": "external"`) + `narration.json`; `omnifacts check` geçsin. Kaynaksız bilgi çizilmez, sayı uydurulmaz.
2. Ses: `gh workflow run narrate.yml -f episode=epNNN` (kanalın anlatıcısı) → `git fetch origin voice/epNNN` → `<id>.mp3` + `<id>.json` klasörü. Başka ses kullanılmaz.
3. `filmler/epNNN.py` ve `.js` yaz (örneği kopyala, sahneleri **yeni konuya göre** çiz): `SATIR`, `isaretler`, `sahneler`, `efektler`.
4. `kareler` ile bak (her geçişin içinden 3 kare alınır), düzelt, sonra `yap`. Çıktı: 1080x1920 `video.mp4` (-14 LUFS, müzik yatağı + kodla üretilen efekt), `thumbnail.jpg`, kadraj denetimi.
   - **Müzik (27.12, Alpay onayı):** `--muzik parca.wav` ile hazır sözsüz parça kullanılır; verilmezse kodla üretilen fon. Parçayı ACE-Step üretir (özel `icerik-uretim` deposu, `sablonlar/ace-muzik/`: `uret.sh`, short'a göre uzatma `uzat.py`). Müzik dosyası bu depoya konmaz.
5. `media/epNNN` dalı + `daily-publish.yml mode=upload-file` (`docs/PUBLISH.md`).

## Dosyalar
| Dosya | İş |
|---|---|
| `parca.py` | renkler, `g()` hareketli grup, hazır nesneler (damga, takvim, dönen çark, uçak, yumruk, ağırlık, ok, gösterge, dilim/somun, konfeti), `sahne()` |
| `ortak.js` | `ft`, `sars` (sarsıntı), `vur` (damga), `savur` (eski kare gider, yenisi gelir), `icinden` (nesnenin içinden geçiş), `ac` (daire), `otur` (kamera girişi), `yakin` (sahne içi sert kesme) |
| `efekt.py` | `gum`, `tik`, `vis`, `zil`, `ugultu` |
| `hareket.py` | zamanlama, altyazı, denetim, render, ses |

Yeni nesne `parca.py`'ye eklenir ki kütüphane büyüsün. `tests/test_hareket.py` bütün filmleri dener (tarayıcı gerekmez).

## Kurallar (denemede öğrenilenler)
- **İlk 1 sn'de olay**, 0. karede konu ve başlık ekranda. Her sahnenin tek işi var, 1,5–3 sn; 3 sn'yi geçen sahneye `yakin` ile ikinci kadraj eklenir.
- **Geçişi ekrandaki bir nesne başlatır.** Aynı geçiş iki kez art arda kullanılmaz. `icinden` hedefi (kapı camı, düğme) yeni sahnenin zemin renginde olmalı.
- Hareket **kelimeye** bağlanır (`isaretler`): "banned" denince kepenk iner. Sabit saniye yazma; ses değişince kayar.
- Yeni sahne geçişten ≥0,15 sn önce açılır, eskisi geçiş bitene kadar sürer; yoksa bir anlık koyu zemin görünür (`denetle()` yakalar).
- Oturan başlık **durur**; süzülme, nefes alma, sürekli yakınlaşma yok. Boş bekleyen sahneye olay ekle (kol iner, makine titrer).
- Okunacak her şey y=168–1330 arasında; 1330'un altı YouTube arayüzü, yalnız soluk desen. Altyazı y=1226'da, nesneler 1200'ün üstünde biter.
- Rastgelelik yok (`random.Random(tohum)` dışında): her render aynı çıkmalı.

## Deneme planı
27.12.2026 partisinden başlayarak haftada 1–2 short. Her biri için 48 saatlik izlenme ve izlenme oranı `research/strateji.md` "Haftalık güncelleme"ye
"hareket: evet/hayır" ile yazılır. En az 6 hareketli short olunca medyan izlenme oranı aynı haftaların diğer Ağırlık short'larıyla karşılaştırılır; belirgin üstün değilse bırakılır.

## Lisanslar
HyperFrames Apache-2.0 · GSAP "standard no charge" lisansı (ticari videoda ücretsiz) · Anton, Archivo Black OFL. İlk ikisi `kur.sh` ile iner, depoya girmez.
Kullanım istatistiği kapalı (`HYPERFRAMES_NO_TELEMETRY=1`). HeyGen bulut render'ı, ses/görsel modelleri ve Studio Pro ücretlidir, **kullanılmaz**.
