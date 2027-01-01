# Arşiv filmi — Internet Archive'dan gerçek dönem görüntüsü (ücretsiz, anahtarsız)

**Ne için:** stok klip yerine gerçek dönem filmi bulma (1920–70: eğitim filmi, reklam, haber, NASA; Internet Archive).

Stok klip yerine 1920–70'lerin gerçek filmi: eğitim filmi, reklam, haber filmi, NASA kaydı. `stock-clips.yml` iş akışının üçüncü kaynağıdır
(`provider=archive`); GitHub'da çalışır, `episodes/` klasörüne dosya eklemek gerekmez. Fikir: `edigeh/broll-mcp` (MIT); kod buraya özeldir.

| Adım | `mode` | Alan | Çıktı dalı |
|---|---|---|---|
| 1. Ara | `search` | `query="telephone operator; sliced bread"` (ya da `clips.json` + `keys`), istenirse `years=1920-1960` | `clips/epNNN-search`: film başına zaman yazılı temas kâğıdı + `meta.json` |
| 2. Yakından bak (isteğe bağlı) | `frames` | `ids="AboutBan1935@280-340"` | `clips/epNNN-frames`: aralıktan 24 kare |
| 3. Kes | `fetch` | `ids="AboutBan1935@300+8 AboutBan1935@412.5+5"` | `clips/epNNN`: sessiz H.264, 1080 px yükseklik, kırpılmamış (çoğu 4:3) + `meta.json` |

**Kurallar**
- Yalnız **Prelinger, NASA ve ABD Ulusal Arşivi (FedFlix)** aranır; ayrıca filmin kaydında kamu malı/CC0 yazmalıdır (NASA'da yapımcı NASA olmalı).
  Ulusal arşiv filmlerinde ek şart: `catalog.archives.gov` kaydında "Use Restriction: Unrestricted" (araç kendisi sorar). CC0 etiketi yetmez:
  "Turkey" (1952, 1961, 1973) archive.org'da CC0, asıl kayıtta "Restricted - Possibly" → araç reddeder.
  Arşivin geri kalanındaki "public domain" etiketini yükleyen yazar: "Seytan" (1974) bile öyle işaretli. Listeye koleksiyon eklemek Alpay'ın kararıdır.
- `meta.json` → `attribution` metni açıklamaya yazılır, ekrana `ARCHIVE FILM · <yıl>` konur. NASA görüntüsü onay/reklam gibi kullanılmaz.
- Klipler **sessizdir**: filmin müziğinin hakkı ayrı olabilir.
- Görüntü iddianın kanıtı değildir: konu ve yıl `meta.json`'dan kontrol edilir, temsilî kullanımda "illustrative footage" yazılır.
- Kaynak çoğunlukla 640x480'dir; tam ekran yerine çerçeve içinde (eski TV, sinema perdesi) daha iyi durur.
- Eski filmlerde bugün uygunsuz sayılan sahneler olabilir; seçilen her klip baştan sona izlenir.

Yerelde: `python3 tools/arsiv/arsiv_klip.py search cikti --sorgu "roller coaster" --yil 1930-1960` (arama `archive.org` ister; kare ve klip için
`*.archive.org` sunucuları da açık olmalı, bulut oturumlarında kapalıdır → iş akışını kullan).
