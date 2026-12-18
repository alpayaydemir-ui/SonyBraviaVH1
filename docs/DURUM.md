# DURUM — kanal yönetimi özeti (son güncelleme 18.12.2026)

Yeni oturum önce bunu okur; uzun sohbet geçmişine gerek yoktur. Ayrıntı: `CLAUDE.md`, `docs/PUBLISH.md`.

## Çalışma kuralları (Alpay)
- **Yazışma ve izin:**
  - Alpay'a yalnız Türkçe yazılır.
  - Commit ve push yetkisi var.
  - Yeni paket ya da ücretli servis için önce onay alınır.
  - Sır yazdırılmaz.
- **Bitiş özeti:** her aşama 5 satırlık Türkçe özetle biter.
- **Kanallar arası skill paylaşımı serbest:** KeyfiZar ↔ OmniFacts (`CLAUDE.md` 4c). Lemo-Opuscar gerektiğinde kullanılır (4b).
- **Seri blokları (18.12, Alpay):** kanal bilimle sınırlı değil; her 10 video bir seri, sonraki 10 başka seri (shorts ve uzun ayrı). 10 short serisi + 5 uzun seri, sayaç ve plan `research/strateji.md` §3b; haftalık rutin aktif bloktan yazar ve sayacı günceller.
- **Kanal ayrımı (17.12):** shortlar birbirine benzemesin diye Lemo kategorileri bölündü (OmniFacts: Lemo 36–51, 58–61, 67–99) ve OmniFacts'e Manim motoru eklendi (`tools/manim/`). Konu: OmniFacts küresel/İngilizce, Türkiye'ye özgü olan KeyfiZar'ın. Ayrıntı `CLAUDE.md` 4b, araştırma `research/video-araclari-2026-12-17.md`.
- **Kredi tasarrufu:**
  - Alt oturum yalnız büyük üretim işlerinde açılır; görev tek mesajda, kendi başına anlaşılır yazılır.
  - Uzun işler arka planda, tek bildirimle beklenir.
  - Bekleme için hatırlatma (`send_later`) kurulur; yoklama yapılmaz.

## OmniFacts (İngilizce, @OmniFacts_1907)
- **Yayın düzeni (UTC):**
  - Uzun video Çar + Paz 20:00 (13.12'den beri; Pazar = Three.js/3D yuvası).
  - Otomatik Shorts her gün 17:00 (uzun bölümlerden; `shorts/plan.json`, `shorts.yml`, kayıt `publish/shorts.json`). İlki ep006-r01, 07.12.
  - İkinci short saati 23:00: hukuk serisi ep030–ep036, 07–13.12.
- **Kota:** YouTube günde ≤4 yükleme (1600 birim/yükleme, 10k/gün; sıfırlanma 08:00 UTC).
- **Yükleme yolları:**
  - Klasik bölüm: `episodes/**` push → Modal.
  - Dış üretim: `"build":"external"` + `media/epNNN` dalı + `daily-publish.yml` `mode=upload-file`.
  - `media/*` dallarını `cleanup-branches.yml` siler.
- **Yayında ve zamanlı:**
  - Uzun: ep003–ep020, ep014–ep019 kuyrukta. ep020 Şükran Günü (Lemo 62). ep028–ep029 diğer sohbetten. ep037 "We Fact-Checked 10 'Dumb' US Laws" → 16.12.
  - Shorts: deyimler ep021–ep027 (30.11–06.12), yasalar ep030–ep036.
- **Advent Calendar (08–31.12, 14:00 UTC):** 24 short, ep041–ep064 (Gün N = ep(040+N), tarih N+7 Aralık), dış üretim. Not: `research/advent-2026-12-07.md`.
  - Oynatma listesi otomatik (08.12): `"playlist"` alanı ep041–ep064'te; yükleme sonrası eklenir, eskiler `daily-publish` `mode=playlist-sync` ile (`docs/PUBLISH.md`). Liste: https://www.youtube.com/playlist?list=PLML9rtKlaN9A (elle sıralı değil → API sıra veremiyor; Studio’da “Yayın tarihi (eskiden yeniye)” önerilir).
  - Yüklendi: ep041–ep044, ep047, ep048. Kalanların videosu `media/epNNN` dallarında; günde en çok 2 `upload-file`, sırayla (bir iş bitmeden ikincisi gönderilmez: `publish-queue` grubunda bekleyen iş yenisiyle iptal olur).
- **Haftalık rutin:** `trig_01EjdqJHDrEq7bcctVtWG58k`, Pazar 07:00 UTC, Sonnet. Depoyu kendisi bağlar, 2 uzun + 4 short yazar, `research/strateji.md`'yi günceller, gündem ve mevsim adımı var, başlık kalıbı tekrar etmez.
- **Büyüme planı (29.11):**
  - Önce short.
  - Uzun video haftada 2 (13.12, Alpay kararı).
  - Seri ve oynatma listeleri.
  - Kalıp başlık yasak (YouTube Temmuz 2026 tekrarlayan içerik kuralı).
  - Hedef: Partner Programı. 01.02.2027'den itibaren 1k abone + 8k saat ya da 90 günde 20M short izlenmesi.
- **Shorts görünümü (03.12):** müzik altlığı + efekt; her ~3 sn hareket; 3 görünüm her gün sırayla döner; isteğe bağlı Commons klipleri (`clips`). Şimdilik yalnız ep006-r01'de klip var.
- **Lemo-Opuscar Shorts dönemi (11.12):** otomatik Shorts 14.12–26.12 (`assets/clips/<id>-lemo.mp4`, `"frame": "full"`), Advent ep053–055 ve ep059–062 (yayın 20.12–22.12 ve 26.12–29.12) her biri farklı Lemo stilinde; ep056–058 bu işin dışında. Tablo: `research/lemo-shorts-2026-12-11.md`.
- **Anlatıcı sesi (08.12):** Alpay A/B'de B2'yi seçti: preset `N` (exag 0.6, cfg 0), yalnız ep065+ için. ep002–064 `Q`da kalır (`voices.LEGACY_LAST_EPISODE`), yeniden sentez yok; ep001 istisna (`NEW_VOICE_EPISODES`, `N`). Not: `research/voice-accent-2026-12-08.md`.
- **ep001/ep002 (09.12):** ep001 hiç yayınlanmamıştı → yeni uzun video olarak yeniden yazıldı ("Underwater Waterfalls, Lakes and Mountains: 10 Ocean Secrets", ses `N`), push ile Modal build + kuyruk (ep040'tan sonra). ep002 yayında (bH3kzzsB0iM): yalnız #6 görsel ipucu + `"build": "external"` (yeniden build/yükleme yok). Eski ep001 test fixture'ı: `tests/fixtures/ep001`. Not: `research/ep001-ep002-refresh-2026-12-09.md`.
- **Three.js parti 1 (10.12):** ep065 tutulma / ep066 $1 milyar / ep067 piramitler, her birinde 3 adet 3B klip (uzun bölümde `item.clip: "local:<ad>"`, yeni), build edildi ve kuyrukta (sabit gün: ep066 13.12, ep067 20.12, ep065 27.12); 6 short plan.json sonunda (06–11.01.2027). Not: `research/threejs-batch1-2026-12-10.md`.
- **Uzun video 10 dk + sabit gün (10.12):** `check` hedefi 5–10 dk (sert sınır 10, item 60–137 kelime; skill güncel, ep065–067 yeniden render yok). Kuyrukta `queued` kayda elle `publish_at` = sabit gün (`docs/PUBLISH.md`); ep066 13.12, ep067 20.12, ep065 27.12 Pazar 20:00 UTC, Pzt/Çar/Cum sırası (ep019→ep001, sonra haftalık rutin 28.12/30.12/01.01) aynen.
- **Yeni düzen + strateji (13.12):** analiz #6/#8'e göre (izlenmenin %95,7'si Shorts, deyim short'ları ~1,2–1,4k, uzun video ort. ~8) uzun video Çar+Paz'a indi (`schedule.LONG_WEEKDAYS`); deyim serisi "Idiom Origins" haftada 3–4, 23:00 UTC (ep073–080, #8–15, 15–31.12; oynatma listesi alanı var) + gündem short'u ep081 (29.12) ve ep082 (02.01). Yaşayan strateji ve konu havuzu: `research/strateji.md`; parti notu ve yükleme planı: `research/idioms-2026-12-13.md`. **Videoları henüz render edilmedi/yüklenmedi** (media dalı + `upload-file --at` gerekli).
- **Gen Z Shorts "Only Real Ones Know" (16.12):** ep130–ep143 (3 quiz "/5", argo/meme kökeni, internet tartışmaları, telefon bilimi), Lemo stilleri 61/52/69/62/58 dönüşümlü, `"build": "external"`, videolar `media/ep130`–`media/ep143` dallarında, oynatma listesi "Only Real Ones Know: Gen Z Quiz & Internet Facts". **Yüklenmedi/zamanlanmadı** (lider yükler). Not: `research/genz-shorts-2026-12-16.md` (trendler, stiller, 20 konu havuzu).
- **90s Magazine Quiz (16.12):** yeni günlük Shorts serisi ep083–ep096 (7 quiz "score /5" + 7 "Then vs Now", gerçek ve kaynaklı veriler, uydurma dergi alıntısı yok), şablon `tools/mag90/` (spec → episode.json + Chatterbox + Whisper + render + `qc.py`), videolar `media/ep083`–`media/ep096` dallarında, oynatma listesi "90s Magazine Quiz: Retro Facts, Then vs Now". **Yüklenmedi/zamanlanmadı** (lead). Quiz bölümleri 44–56 sn (hedef 25–40), sonraki partide kısaltılacak. Not: `research/90s-magazine-2026-12-16.md`.
- **Three.js (06.12, Alpay onayı):** `tools/three3d/` ile 3B klip → plan.json'da `"local:<ad>"` klip. İlk: ep011-r09 Venüs (09.12). Yeni uzay sahnesi `venus.html`'e eklenir. ep011-r09'da (09.12) kendi Three.js 3D klibimiz var (`local:` klipler, `tools/three3d`, 06.12 denemesi).

## KeyfiZar (Türkçe; depolar keyfizar-cell/icerik-uretim özel, keyfizar-cell/bist-tarama herkese açık)
- **Haftalık parti:** her Pazar 7 short (`keyfizar-haftalik` skill'i).
- **Ses:** XTTS + BelgeselSesi.wav (Drive). TTS metninde "Keyfizar" tek kelime; kuyruk kesimi `ses_duzen.py`.
- **bist-tarama kuralları:** her değişiklik dal → PR → squash ile girer; `SISTEM_DURUMU.md` aynı commit'te güncellenir.

## Açık işler
- [Alpay] **YouTube Analytics izni:**
  - Cloud Console'da Analytics API → Enable.
  - Bilgisayardaki yerel Claude Code oturumunda `python -m omnifacts.analytics authorize`.
  - O zamana kadar `weekly-analytics.yml` hata vermeden atlar.
- [Alpay, isteğe bağlı] Studio'da shortlara uzun videoyu "İlgili video" olarak bağla. ep023 "hosses" ve ep036 açılış sesini dinle.
- **Bu oturumdaki hatırlatmalar:**
  - `trig_01D3xCbAQvXKEn1LK93AyStS` (06.12 01:30 UTC): ep006-r01 yüklendi mi?
  - `trig_01HT6ab9i16rR462HfPmQk2A` (06.12 09:00 UTC): ep036 yüklemesi.
  - `trig_01CRpmUAs5TmRcQkyAXewGZt` (13.12 06:00 UTC): 2 haftalık performans değerlendirmesi.
- **Beklemede (Alpay isterse):**
  - Kalan 29 otomatik shorta konuyla eşleşen klip seçimi.
  - Social Media Skills eklentisi denemesi.
  - cinecode (sarpstar, MIT) ile ses ve müzik denemesi.
- **Reddedilenler:**
  - v2.video: şimdilik gerek yok.
  - Open-Sora, Agnes, Seedance, open-generative-ai, AI-Content-Studio: ücretli ya da riskli.
