# OmniFacts büyüme stratejisi (yaşayan belge)

İlk sürüm 13.12.2026. Haftalık rutin en alttaki "Haftalık güncelleme" bölümüne **ekler**, üstü yalnız
karar değişince düzenlenir. Kaynaklar satır içinde; vendor blogları "yönlendirici", kesin veri değil.

## 1. Ne işe yarıyor (bizim sayılarımız)
Kaynak: analiz raporu issue #6/#8 (30.11–06.12).
- Haftalık izlenmenin **%95,7'si Shorts akışından** (3.983/4.160). YouTube araması %3, önerilen %0,1.
- Deyim short'ları (ep021–027) videoların neredeyse tüm izlenmesini ve aboneliğini getirdi:
  - Raining Cats and Dogs 1.426 izlenme, %51 izlenme oranı, +3 abone;
  - Hold Your Horses 1.329, %43;
  - Barking Up the Wrong Tree 1.248, %48, +1 abone.
- En iyi üçü de **hayvanlı** deyim ve "Why Do We Say …?" sorusu. Hayvansız olanlar 24–87'de kaldı.
  The Whole Nine Yards (soru kalıbı yok) en düşük oranı aldı: %26.
- İzlenme oranı ~%50 ve ortalama izleme süresi 13–20 sn. Kısa videoda tutunma daha kolay; yeni
  short'larda hedef 80–100 kelime (≈30–40 sn), sert sınır `check`: 110.
- Uzun videolar ortalama ~8 izlenme (18 video, 140 izlenme), %0–35 izlenme oranı, 0 abone.
  Uzun video şu an büyüme motoru değil. Short'tan uzun videoya köprü kurmak gerekiyor.

## 2. Dışarıdan öğrenilenler (Aralık 2026)
1. **Seri biçimi aboneye çevirir.** "Part N", sabit açılış ve tanınır bir başlık ailesi izleyiciyi
   arşive götürür. Sonraki bölümü açık bir merak boşluğuyla duyurmak abonelik nedeni yaratır.
   Kaynaklar: [vidIQ](https://vidiq.com/blog/category/youtube-shorts),
   [PostEverywhere](https://posteverywhere.ai/blog/youtube-shorts-strategy),
   [Metricool](https://metricool.com/how-to-grow-on-youtube/).
2. **Kanca ilk 1–2 sn'de, tek bir vaatle gelir.** Vaat hemen karşılanır; erken kopuş çoğunlukla
   karşılanmayan kancadan gelir ([Metricool](https://metricool.com/how-to-grow-on-youtube/),
   [vidIQ](https://vidiq.com/blog/category/youtube-shorts)).
3. **Uzunluk konusunda kesin veri yok.**
   - Adobe'nin 2026 içerik üretici anketi: 30 sn altı en çok tercih ediliyor. Abone için 30 sn altı ve 30–60 sn eşit (%34–%34).
   - 16.537 videoluk OverseerOS analizi: en yüksek medyan izlenme 16–30 sn aralığında.
   - Sonuç: kendi kanalımızda ölçeriz ([Adobe](https://www.adobe.com/express/learn/blog/youtube-shorts-length-study), [Piktochart](https://piktochart.com/blog/how-long-youtube-shorts/)).
4. **"Related video" bağlantısı yalnız Studio'dan konur.** Short'un altında, kanal adının altında
   tıklanabilir görünür. Yalnız aynı kanalın videosuna bağlanabilir. YouTube'un önerisi: açık bir
   çağrı ("tam hikâye bağlantıda") koymak ve konuyla ilgisiz videoya yönlendirmemek
   ([YouTube Yardım](https://support.google.com/youtube/answer/14075157),
   [YouTube blog](https://blog.youtube/creator-and-artist-stories/youtube-related-videos-traffic-guide/)).
   Data API bu alanı açmıyor → otomatik short'larda bağlantı açıklamada (zaten var), Studio'da elle.
5. **Shorts'ta bitiş ekranı yok.** Köprü işini related video, sabit yorum ve oynatma listesi görür.
   API yorumu sabitleyemez, sabitleme Studio'dan yapılır.
6. Arama tarafında "Why do we say …" ve "idiom origins" en sık kalıp (`omnifacts trends "idiom origins"`, 13.12):
   - Words Unravelled'ın "Why do we say X?" videoları 180–700 bin izlenmede;
   - Sam O'Nella'nın "Origins of Phrases" videosu 11,9 milyon izlenmede.

## 3. İçerik direkleri
| Direk | Pay | Biçim | Not |
|---|---|---|---|
| **Idiom Origins** (deyim kökeni) | haftada 3–4 short | 30–40 sn, efsane ↔ gerçek | Ana büyüme motoru. Hayvan, mevsim ve "mit çürütme" öncelikli |
| **Uzun video tanıtımı** | uzun bölüm başına 2–4 short | otomatik kesim (17:00) + related video | Açıklamada uzun video bağlantısı var. Studio'da related video elle |
| **Gündem / mevsim gerçeği** | haftada 1–2 short | 30–40 sn | Takvim olayı (meteor yağmuru, bayram, yıl dönümü); yayın olaydan 1–2 gün önce |
| **Uzun video** | haftada 2 (Çar + Paz) | 5–10 dk | Pazar = Three.js/3D yuvası |

## 4. Başlık ve kanca kuralları
- **Başlık ailesi değişir, seri kimliği sabit kalır.** Seri kimliği şu dört yerde durur:
  - konuşulan açılış ("Idiom Origins, part N.");
  - açıklamanın ilk satırı ("Idiom Origins #N ·");
  - oynatma listesi;
  - kapanıştaki bir sonraki bölüm duyurusu ("Follow for part N+1: …").

  Başlıkta "Part N" yazılmaz (Temmuz 2026 tekrarlayan içerik kuralı).
- Bir partide aynı iki kelimeyle başlayan iki başlık olmaz. Kalıplar sırayla değişir:
  - "Why Do We Say …?";
  - "Why Is X Called 'Y'?";
  - "The 'X' Myths, Busted";
  - "No, 'X' Isn't About …";
  - "What Does 'X' Even Mean?";
  - "'X' Started With …";
  - "A [yaş/yıl] … Explains 'X'".
- Kanca bir soru ya da yanlış bilinen bir hikâyedir ("Did ancient Egyptians really …?"). İlk cümlede
  deyimin kendisi geçer. Kanca en çok 16 kelime olur.
- Efsane her zaman "myth / legend / no evidence" diye etiketlenir. Köken bilinmiyorsa "unknown" denir.
- Kapanış sonraki bölümü adıyla duyurur. Yayın sırası değişirse kapanış da düzeltilir.
- Açıklama kalıbı:
  - kanca cümlesi;
  - 2–3 cümle özet;
  - yorum sorusu;
  - kaynaklar;
  - abone bağlantısı;
  - `#Shorts #idioms #english`.

## 5. Yayın takvimi (UTC; günde ≤4 yükleme, ≤4 yayın)
| Saat | Ne | Günler |
|---|---|---|
| 14:00 | Advent short | 08–31.12 her gün |
| 17:00 | Otomatik short (uzun bölümden) | her gün |
| 20:00 | Uzun video | **Çarşamba + Pazar** (13.12'den itibaren) |
| 23:00 | Idiom Origins / gündem short'u | haftada 3–4 (Pzt/Sal/Per/Cmt ağırlıklı) |

**Yükleme günü kotası:** `upload-file` yayın günü en geç 22:30 UTC'de, `--at` ile çalıştırılır. Günlük
toplam şöyle hesaplanır: otomatik short (1) + uzun video yüklemesi (Pzt ve Cum, 1) + Advent upload-file
+ deyim short'u. Bu toplam 4'ü geçemez. Advent'in iki yüklemeli günlerinde deyim yüklemesi ertesi sabaha kayar.

## 6. Konu havuzu (sıralı; ✓ = yazıldı)
| # | Konu | Neden | Durum |
|---|---|---|---|
| 1 | White elephant | Hediye değişimi sezonu, hayvan, "Siam kralı" efsanesi | ✓ ep073 15.12 |
| 2 | Don't look a gift horse in the mouth | Hediye, hayvan, MS 400 | ✓ ep074 17.12 |
| 3 | Old chestnut | "Chestnuts roasting" şarkısı, 1816 oyunu | ✓ ep075 19.12 |
| 4 | Break the ice | Kış, buzkıranlar | ✓ ep076 21.12 |
| 5 | Cat got your tongue? | Kedi, iki efsane | ✓ ep077 23.12 |
| 6 | Merry Christmas (neden "merry") | 24.12 arama zirvesi | ✓ ep078 24.12 |
| 7 | Dead ringer | Ürkütücü efsane, at yarışı | ✓ ep079 28.12 |
| 8 | Auld Lang Syne | 31.12 arama zirvesi | ✓ ep080 31.12 |
| 9 | Yeni yıl neden 1 Ocak? (gündem) | Yılbaşı haftası | ✓ ep081 29.12 |
| 10 | Quadrantidler 3–4.01.2027 (gündem) | Gökyüzü olayı, NASA kaynağı | ✓ ep082 02.01 |
| 11 | Mad as a hatter | Arama kalıbında yüksek (Words Unravelled 181 bin), cıva efsanesi | açık |
| 12 | Paint the town red | Arama kalıbında 694 bin; yılbaşı gecesi; birden çok rivayet | açık |
| 13 | Cold feet | Ocak, köken belirsiz (1896 Crane) | açık |
| 14 | Under the weather | Kış hastalık sezonu, denizcilik efsanesi | açık |
| 15 | Red-letter day | Takvim, yeni yıl; 1704 Sarah Knight | açık |
| 16 | Hair of the dog | 1 Ocak akşamdan kalma, eski kuduz inancı | açık, ton kontrolü |
| 17 | Wild goose chase | Hayvan; Shakespeare at yarışı | açık |
| 18 | Straight from the horse's mouth | Hayvan, at dişi (ep074 ile bağ kur) | açık |
| 19 | Let sleeping dogs lie | Hayvan, Chaucer | açık |
| 20 | Kill two birds with one stone | Hayvan, yaygın | açık |
| 21 | Bring home the bacon | Dunmow Flitch efsanesi | açık |
| 22 | Chew the fat | "Life in the 1500s" e-posta efsanesi (ep021 ile bağ) | açık |
| 23 | Saved by the bell | ep079 ile çift; boks kökeni | açık |
| 24 | Albatross around your neck | Coleridge, deniz kuşu | açık |
| 25 | Super Bowl / Groundhog Day (gündem, Şubat başı) | ABD takvimi | açık |

Kapsam dışı (idioms-2026-11-29.md): piece of cake, kick the bucket, sold down the river, paddy wagon,
rule of thumb, cold turkey. Hassas olan bury the hatchet konusu yalnız dikkatli bir dille ele alınır.

## 7. Ölçüm (her hafta)
- Her yeni short için şunlar not edilir:
  - 48 saatte izlenme;
  - izlenme oranı (%);
  - abone kazancı;
  - kalıp (soru / mit / sayı).
- 3 hafta üst üste <200 izlenme alan kalıp bırakılır, >1k izlenme alan kalıp tekrar denenir.
- Uzun videoda related video tıklaması Studio'dan izlenir. Haftada <10 izlenme sürerse uzun video sayısı yeniden tartışılır.

## Haftalık güncelleme
<!-- Haftalık rutin buraya en yeni üstte olacak şekilde 3–5 satır ekler: tarih, en iyi/kötü short (sayı),
     öğrenilen bir şey, havuza eklenen/çıkarılan konu. -->
- 13.12.2026: Strateji oluşturuldu. Uzun video Çar+Paz'a indi; Idiom Origins #8–15 (ep073–080) ve 2 gündem
  short'u (ep081–082) yazıldı. Videolar henüz render edilmedi ve yüklenmedi.
