# Sahne motoru — çok çekimli short görüntüsü (ücretsiz, CPU, 24.12.2026)

**Ne için:** kamera açısı değişen çok çekimli görüntü: 3B karakter sahnesi, derinlikli fotoğraf, harita, yüzde/sayı sahnesi.

Neden var: 24.12.2026'da iki kanaldan 15 short ölçüldü (`kadraj_say.py`). Çoğunda **aynı kadraj 15–37 saniye** duruyor,
yalnız yazı değişiyor. Bu klasör, tek JSON'la **kamera açısı değişen** görüntü üretir. İki kanal da kullanabilir;
renk, konu ve yazı tipi kanala göre ayrılır (aynı görünüm iki kanalda kullanılmaz).

```bash
bash kur.sh                       # bir kez, ~1 dk (kitaplık + CC0 varlıklar + derinlik modeli; depoya girmez)
node render.mjs --sayfa sahne3d.html --veri ornek/karakter.json --kare 1.9 --boyut 540x960 --out dene.png   # önce kare
node render.mjs --sayfa sahne3d.html --veri ornek/karakter.json --sure 6 --boyut 720x1280 --buyut 1080x1920 --out sahne.mp4
python3 kadraj_say.py sahne.mp4   # çıkış 1 = görüntü çok sabit
```
Çıktı **sessizdir**; ses, altyazı, filigran ve bitiş kartı kanalın kendi hattıyla eklenir. Uzun iş arka planda, tek bildirimle.

| Sayfa | Ne yapar | Ne zaman | 30 sn'lik short (720p → 1080p, 30 fps, 4 çekirdek) |
|---|---|---|---|
| `sahne3d.html` | Hazır karakter + 76 hazır hareket (koş, düş, otur, kalk, sevin, yumruk, büyü…) + şehir parçaları; 5+ kamera açısı | deyim, fıkra, tuhaf yasa, "ne oldu?" hikâyesi | ~7 dk |
| `foto25d.html` | Tek fotoğraftan derinlikli kamera; aynı fotoğraftan 3 ayrı çekim | belgesel, tarih, arşiv, Top 5 | ~8 dk |
| `harita.html` | Küreden şehre uçuş, çizilen güzergâh, şehir adları, hareketli emoji | rota, savaş, göç, ülke/şehir karşılaştırması | ~2–5 dk |

**foto25d:** önce `python3 derinlik.py foto.jpg foto.png` (~2 sn), sonra JSON'da `cekimler: [{t, foto, derinlik, bas:[x,y,yakınlık], son:[…]}]`.
`guc` 0.03 varsayılan; 0.05 üstünde kenarlar yırtılır, insan yüzünde ≤ 0.02. Fotoğraf uzun kenarı ≥ 1500 px olsun.
**sahne3d:** `oyuncular[].hareketler: [{t, ad, tek, hiz}]`, `yol: [{t, yer:[x,y,z], ry}]`, `cekimler: [{t, kamera, kamera2, hedef, izle, fov, sars, sert}]`.
`goster: []` eldeki silahları gizler. Karakterler ortaçağ kıyafetli ve yüzleri sabittir; duygu hareket, kamera ve yazıyla verilir.
**harita:** sınırlar **günümüz** sınırıdır; tarihî konuda ekrana "günümüz sınırları" yazılır. Ülke adları İngilizce (`"Turkey"`).
Yazıyı karakterin yüzüne getirme; Shorts güvenli bölgesi: alttan %27 ve sağdan %17 boş.

## Lisanslar (24.12.2026'da kaynağından okundu)
| Varlık | Lisans | Atıf |
|---|---|---|
| KayKit Adventurers + City Builder Bits (Kay Lousberg) | CC0 | gerekmez |
| Noto Animated Emoji (Google) | CC BY 4.0 (ikincil kaynaktan; Google sayfası buradan açılamadı) | açıklamaya "Animated emoji: Google Noto, CC BY 4.0" |
| Depth Anything V2 **Small** | Apache-2.0 | gerekmez. **Base/Large/Giant CC BY-NC → kullanılmaz** |
| three.js, lottie-web | MIT | — |
| d3-geo, topojson-client, world-atlas (Natural Earth) | ISC / kamu malı | — |
| Bebas Neue | OFL | — |

Fotoğrafın kendi lisansı ayrıca aranır; örnek `ornek/foto.json` için kendi fotoğrafını `varlik/foto.jpg` olarak koy.
