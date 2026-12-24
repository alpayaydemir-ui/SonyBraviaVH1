# Görsel çeşitlilik araştırması (24.12.2026)

## Bulgu
- Ölçülen 5 OmniFacts short'unda en uzun sabit kadraj: ep081 35,5 sn · ep147 21 sn · ep150 12,5 sn · ep170 6,2 sn · ep140 5,5 sn (`tools/sahne/kadraj_say.py`).
- Analytics: ortalama izleme 10–20 sn, izlenme oranı çoğunlukla %30–50. Sabit kadrajla ilişkisi **kanıtlanmadı**; denenecek varsayımdır.
- Konu etkisi görünümden büyük olabilir: hayvanlı deyim, tuhaf yasa ve "gerçekten oldu mu?" 550–1.426 izlenme; 90s/internet quizleri 44–151.

## Kural (yeni short'lar)
1. İlk 1,5 sn'de **olay** görünür (hareket eden özne), başlık kartıyla açılmaz.
2. Kadraj en geç 3 sn'de bir değişir: yeni açı, yeni yer ya da yeni özne. Yazının değişmesi sayılmaz.
3. Bir short'ta en az iki farklı görüntü kaynağı (ör. karakter + harita, fotoğraf + grafik).
4. Yayından önce `python3 tools/sahne/kadraj_say.py video.mp4`. ZAYIF çıkarsa çekim eklenir ya da rapora gerekçe yazılır. Ölçü kabadır.
5. Üst üste aynı şablon kullanılmaz. YouTube'un Temmuz 2026'da slayt gösterisi ve şablon hikâyeleri "inauthentic content" saydığı haberlerde geçiyor (arama özeti; asıl sayfa buradan açılamadı, doğrulanmadı).

## İçerik → görüntü
| İçerik | Görüntü |
|---|---|
| Deyim, tuhaf yasa, fıkra | `tools/sahne` karakter + şehir |
| Tarih, "really happened?" | derinlikli fotoğraf + harita uçuşu |
| Ülke/şehir, Top 5 | harita uçuşu + derinlikli fotoğraf |
| Uzay, bilim | `tools/three3d`, Manim |
| Quiz | seri ölçülmeden büyütülmez; soruda görsel ipucu (yalnız yazı değil) |

## Denendi, çalıştı
KayKit karakter ve şehir (CC0), Depth Anything V2 Small, d3-geo + Natural Earth, Noto hareketli emoji → `tools/sahne/`.

## Lisansı uygun, henüz denenmedi (ihtiyaç doğunca sırayla)
| Araç | Lisans | İş |
|---|---|---|
| Meta AnimatedDrawings | MIT | elle çizilmiş karakteri dans ettirme/yürütme |
| BiRefNet_lite | MIT (ağırlık da) | fotoğraftan özne kesme → katmanlı kolaj |
| gl-transitions | MIT | 100+ geçiş efekti |
| matter.js | MIT | düşen/yığılan nesne, "kaç tane eder?" karşılaştırması |
| Fluent Emoji 3D (Microsoft) | MIT | parlak 3B simge |
| flubber, rough-notation | MIT | şekil dönüşümü, elle altı çizilen yazı |
| Open Peeps | CC0 (tasarım) | birleştirilebilir çizgi insan |
| Z-Image-Turbo | Apache-2.0 | görsel üretimi; CPU süresi bilinmiyor |
| ACE-Step 1.5 | kod MIT; ağırlık lisansı doğrulanmadı | müzik |

## Kullanılmayacak
| Araç | Neden |
|---|---|
| Depth Anything V2 Base/Large/Giant | CC BY-NC |
| RMBG-2.0 (BRIA) | açık lisans değil → BiRefNet_lite |
| Yerel yapay zekâ videosu (Wan/LTX, CPU) | CPU'da pratik olduğuna dair kaynak bulunamadı; GPU ücretli |
