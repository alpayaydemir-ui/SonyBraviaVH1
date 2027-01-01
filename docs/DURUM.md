# DURUM — kanal yönetimi özeti (son güncelleme 24.12.2026)

Yeni oturum önce bunu okur; uzun sohbet geçmişine gerek yoktur. Ayrıntı: `CLAUDE.md`, `docs/PUBLISH.md`, `research/strateji.md`.
Bu dosya iki şeyi saklar: **alınan kararlar** ve **kullanmamaya karar verdiklerimiz**. Bitmiş işler ve eski hatırlatmalar buraya yazılmaz (geçmiş: git log).

## Çalışma kuralları (Alpay)
- Alpay'a yalnız Türkçe yazılır. Commit/push yetkisi var. Sır yazdırılmaz.
- Yeni paket, ücretli servis/araç/API → önce Alpay'ın açık "onaylıyorum"u.
- Kişisel veri herkese açık depoya yazılmaz (bu depo 12.12'den beri **herkese açık**; `pull_request_target` kullanılmaz).
- Her aşama 5 satırlık Türkçe özetle biter.
- Kredi tasarrufu: alt oturum yalnız büyük üretim işinde; görev tek mesajda, kendi başına anlaşılır. Uzun iş arka planda, tek bildirimle beklenir; yoklama yok. Yarım kalan ajan `SendMessage` ile sürdürülür.
- Paralel ajanlara **ayrı bölüm numarası aralığı** verilir (çakışma olmasın).

## Kararlar — OmniFacts (İngilizce, @OmniFacts_1907)
- **Yayın saatleri (UTC):**

  | İçerik | Saat | Sıklık |
  |---|---|---|
  | Uzun video | 20:00 | Çar + Paz (13.12; Paz = Three.js/3D yuvası); kuyruktan. **Yeni yazım 24.01.2027'ye kadar durdu** |
  | Otomatik short (`shorts.yml`, `shorts/plan.json`) | 17:00 | her gün |
  | Deyim short'u "Idiom Origins" | 23:00 | haftada 3–4 |
  | 90s Magazine Quiz | 11:00 | her gün (19.12–01.01: ep083–096) |
  | Gen Z "Only Real Ones Know" | 01:00 | her gün (17–30.12: ep130–143) |
  | Advent Calendar | 14:00 | 08–31.12 (bitti; hepsi yüklü) |
- **Kota:** günde ≤4 yükleme (1600 birim; 10k/gün; sıfırlanma 08:00 UTC). **27.12 ölçümü:** 26.12 kota gününde 31 video hatasız yüklendi, yani gerçek sınır 4'ün çok üstünde; 4 düzenli tempo içindir, gerekince aşılabilir (YouTube'un güncel resmî sayısı doğrulanmadı). Videolar boş günlerde önceden yüklenip zamanlanır. İki daily-publish koşusu aynı anda çalıştırılmaz.
- **Yükleme yolları:** klasik bölüm `episodes/**` push → Modal; dış üretim `"build":"external"` + `media/epNNN` dalı + `daily-publish.yml mode=upload-file` (`inputs[at]`). Liste eksikse `mode=playlist-sync`.
- **Oynatma listeleri (22.12):** her video bir listede. Yeni bölümde `"playlist"` zorunlu; eskiler `publish/playlist_map.json`, auto short ana bölümü izler.
- **Strateji (13.12, 2 haftalık analiz):** izlenmenin ~%96'sı Shorts → önce short; uzun video haftada 2; seriler ve oynatma listeleri; kalıp başlık yok. Yaşayan strateji ve konu havuzu `research/strateji.md` (haftalık rutin günceller).
- **Seri blokları (18.12):** kanal bilimle sınırlı değil; her 10 video bir seri (short ve uzun ayrı). Sayaç ve plan `research/strateji.md` §3b.
- **Uzun video arası (24.12, Alpay kararı):** 27.12, 03.01, 10.01, 17.01 partilerinde uzun bölüm yazılmaz, yalnız 4 short; kuyruktaki 9 uzun video yayınlanır. 24.01'de kalan sayı ve izlenmeyle Alpay'a sorulur (`research/strateji.md` §3b).
- **Konu ağırlığı (24.12, Alpay kararı):** haftada 4 short'un 3'ü hayvanlı deyim / tuhaf yasa / "gerçekten oldu mu?", 1'i çeşit. 90'lar, internet ve Gen Z quizinden **yeni parti yok**; planlanmış olanlar çıkar. Kural ve havuz `research/strateji.md` §3b, §6.
- **90s Magazine Quiz (16.12):** dergi görünümü + puan/"Then vs Now"; her bilgi gerçek ve kaynaklı. Şablon `tools/mag90/`. Sonraki partide quiz anlatımı kısalacak (şimdi 44–56 sn). Not: `research/90s-magazine-2026-12-16.md`.
- **Gen Z serisi (16.12):** genç kitleye quiz/argo-meme kökeni/internet tartışmaları; ücretsiz Lemo stilleri dönüşümlü. Not: `research/genz-shorts-2026-12-16.md`. 17.12 kanal ayrımından sonra yeni partide yalnız OmniFacts Lemo aralığı kullanılır.
- **Top 5 serisi (22.12):** ep170–ep189 (rekor / araba / müzik / film), ölçülebilir ölçüt + tarih şart; 01–20.01.2027 her gün 14:00 UTC planlandı (yüklenmedi). Şablon `tools/top5/`, not `research/top5-2026-12-22.md`.
- **Görsel motorlar:** Lemo-Opuscar (gerektiğinde, `CLAUDE.md` 4b; OmniFacts Lemo 36–51, 58–61, 67–99), Three.js (`tools/three3d/`, 06.12 onay), Manim (`tools/manim/`, 17.12), **hareketli grafik** (`tools/hareket/`, HyperFrames; 25.12 onay: 27.12 partisinden itibaren haftada 1–2 short'ta denenir, 6 short sonra izlenme oranı karşılaştırılır).
- **Anlatıcı (08.12):** Chatterbox preset `N` ep065+ (ep001 dahil); ep002–064 `Q`da kalır.
- **Uzun video süresi (10.12):** 5–10 dk (sert sınır 10). İstisna: konuk öykü videoları öykünün tamamı (Darağacı 13:48).
- **Konuk öykü videoları (Bülent Ersin):** kararlar ve reddedilenler `docs/STORY_VIDEO.md` (geri oynatma yok, öyküye göre film müziği, Pixabay + Wan AI, önce önizleme sonra "yükle").
- **Haftalık rutin:** `trig_01EjdqJHDrEq7bcctVtWG58k`, Pazar 07:09 UTC, Sonnet (Alpay kararı; model yalnız Alpay isterse değişir).
- **2027 özel günleri (26.12, Alpay onayı):** ABD ve dünya günleri için 26 short, günün kendisinde 15:00 UTC. Plan ve durum: `research/special-days-2027.md`. Ses için Modal kullanımı onaylı (tahmin yılda ≤1 $); yapay zekâ klip yok.
- **Kanallar (araç radarı bu satırı okur; yeni kanal buraya eklenir):** KeyfiZar (Türkçe deyim, tarih, belgesel), OmniFacts (İngilizce), Gündem Turco (Türkçe günlük haber ve veri grafikleri).
- **Ortak yetenekler (01.01.2027, Alpay isteği):** bütün kanalların şablon ve araçları burada da sormadan kullanılır; tek liste özel `icerik-uretim` deposunda `YETENEKLER.md` (`CLAUDE.md` 4c). Yeni araç klasörüne README ve `**Ne için:**` satırı yazılır, liste her sabah yenilenir.
- **Piksel nesne (01.01.2027, denendi):** nesneyi dönen 3B piksel çizime çeviren kendi motorumuz (`icerik-uretim/sablonlar/piksel-nesne`; yöntem `aimrdy/dotta-experiments`, MIT; deponun kendisi kullanılmıyor). Örnek: roket.
- **Arşiv filmi (26.12, Alpay isteği):** 1920–70'lerin gerçek filmi Internet Archive'dan `stock-clips.yml provider=archive` ile gelir (Prelinger, NASA, ABD Ulusal Arşivi; ücretsiz, anahtarsız). Kullanım ve kurallar: `tools/arsiv/README.md`.
- **Belgesel müziği (27.12, Alpay onayı):** ACE-Step 1.5 ile üretilen sözsüz özgün müzik (piyano, yaylı, marimba) dış üretimli short'larda kullanılır; ilki ep217. `tools/hareket/README.md` (`--muzik`). Özel gün ve anma videosunda parça konuya göre seçilir.
- **Araç radarı (25.12, Alpay isteği):** video araçları için GitHub ve Hugging Face her Çarşamba kodla taranır (`tools/radar/`), Perşembe taraması listeyi değerlendirip en iyi 1–3 adayı önerir. Bu belgede adı geçen araç yeniden listelenmez.
- **Hedef:** Partner Programı. 01.02.2027'den itibaren 1k abone + 8k saat ya da 90 günde 20M short izlenmesi.

- **Görsel çeşitlilik (24.12, Alpay isteği "ücretsiz alternatif bul, öğrensinler"):** yeni short'ta kadraj ≤3 sn'de bir değişir, ilk 1,5 sn'de olay görünür; `tools/sahne/` (3B karakter, derinlikli fotoğraf, harita uçuşu) ve denetçi `kadraj_say.py`. Kurallar: `research/gorsel-cesitlilik-2026-12-24.md`.

## Kararlar — KeyfiZar (Türkçe; özel `icerik-uretim` deposu. `bist-tarama` yalnız borsa, 24.12'de ayrıldı)
- Haftalık parti: 7 short (`keyfizar-haftalik`). Ses XTTS + BelgeselSesi.wav (depoya girmez). Beceriler `icerik-uretim/.claude/skills/`; değişiklik doğrudan `main`'e gider.
- X paylaşımı (11.12): X API ücretli → kullanılmaz. Her akşam 20:41 (İstanbul) tek tıklık paylaşım bağlantıları Gmail ile gider (`trig_01SqoPAiUj34CdDidPWzFXAs`; 24.12'de kendi küçük oturumuna taşındı, bu sohbete bağlı değil).
- Kanallar arası skill paylaşımı serbest; Lemo kategorileri ve görünüm şablonları kanala aittir (`CLAUDE.md` 4b/4c).

## Kullanmamaya karar verdiklerimiz
- **Ücretli araçlar (onaysız):** Midjourney, Leonardo.ai, ElevenLabs, Epidemic Sound, CapCut (90'lar fikir dosyası, 16.12) → kodla görsel, Chatterbox, kendi müzik/SFX altyapımız. X API (ücretli) → e-posta ile paylaşım bağlantısı.
- **Lemo ✦ ücretli stiller:** Manga Panels, Text Flash Cuts, Comic History. Aynı Lemo stili art arda kullanılmaz. Lemo `STYLE.md`/docs depoya kopyalanmaz.
- **İçerik:** uydurma kaynak/alıntı (ör. "According to 1996 Cosmo"), gerçek dergi/marka adını sahte kaynak gibi kullanmak, "kıskandır/toksik flört" ve cinsiyet kalıbı esprileri.
- **Yayın:** haftada 3+ uzun video (18 uzun video toplam ~140 izlenme; short'lara kaydırıldı).
- **Araçlar:** v2.video (gerek yok); Open-Sora, Agnes, Seedance, open-generative-ai, AI-Content-Studio (ücretli ya da riskli); yt-dlp ile tek tek video verisi (YouTube bot engeli; yalnız düz kanal listesi çalışır).
- **Görsel (24.12):** Depth Anything V2 Base/Large (CC BY-NC), RMBG-2.0, CPU'da yerel yapay zekâ videosu.
- **Ses dosyaları:** BelgeselSesi.wav ve narrator_ref.wav asla commit'lenmez.

## Açık işler
- **Funny American Idioms ep150–ep169 (22.12):** videolar `media/epNNN` dallarında, henüz yüklenmedi; plan günde 1, 01:00 UTC, 31.12.2026–19.01.2027 (`research/funny-idioms-2026-12-22.md`, `tools/idioms/`).
- YouTube Analytics çalışıyor: haftalık rapor GitHub issue olarak açılıyor (#6, #8, #10, #12).
- [Alpay] Yayından önce dinlenecekler: ep079/ep080 ("auld lang syne"), ep081 (Latince), ep085 "booyah", ep091 "Tamagotchi", ep093 "Dolly", ep130/ep140 "three".
- Zamanlanmış görevler: `trig_01LCq2RqfsFEy2F4qWemYUBs` 90s+GenZ günlük yükleme (09:41 UTC, bitince kendini kapatır); deyim yüklemeleri 26.12 (ep079+ep081) ve 28.12 (ep080+ep082).
- **Sonraki ek parti:** 90s + Gen Z yerine Ağırlık serileri (24.12 kararı). Günlük yuvalar 20.01.2027'ye kadar dolu; ek parti Alpay isteyince üretilir.
- Beklemede (Alpay isterse): kalan 7 Three.js fikri; Social Media Skills eklentisi; cinecode ile ses/müzik denemesi.
