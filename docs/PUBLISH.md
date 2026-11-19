# Günlük zamanlı yayın (GitHub Actions)

Bilgisayar kapalıyken çalışan akış:

```
episodes/epNNN/episode.json push edilir
  └─ Cloud build iş akışı: omnifacts check → omnifacts cloud build (Modal) → schedule add
       └─ publish/queue.json'a "queued" olarak eklenir (bot commit'i)

Her gün ~13:00 UTC (TR 16:00) — Daily publish iş akışı:
  schedule run → sıradaki "queued" bölümün build'i Modal'dan indirilir
              → YouTube'a GİZLİ (private) yüklenir, publishAt = sıradaki boş gün 15:00 New York
              → "scheduled" olur, queue.json commit edilir
  YouTube, zamanı gelince videoyu kendiliğinden herkese açık yapar.

Her pazartesi 13:30 UTC: önümüzdeki 7 günün listesi GitHub'da bir issue olarak açılır
(GitHub sana e-posta gönderir). Beğenmediğin videoyu yayından önce durdurursun.
```

- Kanal başına günde **en fazla 1** yükleme. Yayın her zaman **en erken ertesi gün**: en az ~1 gün kontrol payın olur.
- Yayın saati: **15:00 America/New_York** — yaz saatinde TR 22:00, kışın TR 23:00 (yaz/kış saati geçişleri otomatik hesaplanır).
- Kota dolarsa bölüm `queued` kalır, ertesi gün tekrar denenir. Başka bir hata olursa `failed` olur (bkz. *release*).

## Bir kerelik kurulum

Hepsi kendi bilgisayarında, depo klasöründe (`gh` giriş yapmış olmalı: `gh auth status`).

### 1. Yerel token'ı al (bir kez tarayıcıyla)

Daha önce `python -m omnifacts upload` ile yükleme yaptıysan token zaten var:
`~/.config/omnifacts/token.json` (yeni adıyla `token-omnifacts.json`; eski ad da çalışır).
Yoksa herhangi bir build klasörüyle bir kez gerçek yükleme yap ya da yetkilendir:

```bash
.venv/bin/python -m omnifacts upload out/ep002 --profile omnifacts --dry-run
```

(`--dry-run` OAuth'a dokunmaz; token için bir kez gerçek bir yükleme gerekir.)

### 2. OAuth onay ekranını "In production" yap — önemli

Google Cloud Console → Google Auth Platform → **Audience** → *Publishing status*:
**Testing** durumunda refresh token **7 günde** geçersiz olur ve günlük iş bir hafta sonra
durur. **Publish app** ile *In production* yap (kişisel kullanım için Google doğrulaması
gerekmez; onay ekranında "doğrulanmamış uygulama" uyarısı çıkar, *Advanced → devam* de).
Sonra 1. adımı **tekrar** yap (eski token Testing'de alındıysa 7 gün sonra düşer):
`~/.config/omnifacts/token*.json` dosyasını silip yeniden yetkilendir.

### 3. Secret'ları GitHub'a koy

Değerler terminale yazdırılmadan, dosyadan okunarak gönderilir:

```bash
gh secret set YT_CLIENT_SECRET_JSON < ~/.config/omnifacts/client_secret.json
```

```bash
gh secret set YT_TOKEN_JSON_OMNIFACTS < ~/.config/omnifacts/token.json
```

(`token-omnifacts.json` varsa onu ver.) Modal token'ı (`modal token new` sonrası
`~/.modal.toml` içinde; `token_id` ve `token_secret`). `gh` değeri sorar, yapıştır:

```bash
gh secret set MODAL_TOKEN_ID
```

```bash
gh secret set MODAL_TOKEN_SECRET
```

Kontrol (yalnızca adlar listelenir, değerler asla):

```bash
gh secret list
```

### 4. Dalı main'e birleştir

Zamanlanmış (cron) iş akışları yalnızca varsayılan daldan (`main`) çalışır.
`omnifacts-pipeline` dalında `schedule:` tetikleyicisi hiç çalışmaz (elle *Run workflow* ve `episodes/**` push'u çalışır); dal main'e birleşince günlük iş başlar. İlk denemeyi elle yap:
GitHub → **Actions → Daily publish → Run workflow** → mode: `preview`.

### 5. Actions'ın commit atabilmesi

Repo → Settings → Actions → General → *Workflow permissions*: iş akışları kendi
`permissions:` bloklarıyla yalnızca gereken yetkiyi ister (`contents: write` kuyruk commit'i,
`issues: write` haftalık önizleme). main dalında commit'i engelleyen bir branch protection
kuralın varsa `github-actions[bot]`'a izin ver.

## Günlük kullanım

Yeni bölüm eklemek: `episodes/epNNN/episode.json` dosyasını commit edip push et. Cloud build
iş akışı kontrol eder, Modal'da üretir ve kuyruğa ekler. Elle: Actions → **Cloud build** →
Run workflow → episodes: `ep003 ep004`.

Build'ler Modal'da hazır ama kuyruğa eklenemediyse (ör. kuyruk commit'i düştüyse), yeniden
build yapmadan yalnızca kuyruğa almak için **mode: `enqueue`** seç:

```bash
gh workflow run cloud-build.yml -f mode=enqueue -f episodes="ep003 ep004"
```

Zaten kuyrukta olan bölümler atlanır.

Her iki modda da yalnızca Modal'daki `build_info.json` dosyası `status: ok` olan (yeni biçim,
schema ≥ 2) build'ler kuyruğa alınır. `needs_review` (görsel eksik, render yapılmadı),
bulunamayan, başarısız ya da eski biçimdeki build'ler atlanır; iş özetinde "Kuyruğa
alınmayanlar" altında örneğin `inceleme gerekiyor: ep005 (eksik segmentler: hook 0/1)` yazar.
Görselleri tamamlayıp yeniden build edince bölüm kuyruğa girer. Yerelde kontrolü atlamak için
`schedule add EP --no-build-check` kullanılabilir. İş akışları yalnızca `publish/queue.json`'u commit eder;
`pip install .`'in ürettiği `build/`, `*.egg-info` gibi artıklar commit'ten önce silinir.

Kuyruğa bakmak (yerelde, `git pull` sonrası):

```bash
.venv/bin/python -m omnifacts schedule list
```

```bash
.venv/bin/python -m omnifacts schedule preview
```

Örnek önizleme:

```
OmniFacts yayın takvimi — 18 Kasım Çarşamba → 24 Kasım Salı

• 19 Kasım Perşembe 15:00 New York (23:00 TR) — ep003 [omnifacts] — 10 Deep Sea Creatures … — zamanlandı
    Studio: https://studio.youtube.com/video/VIDEO_ID/edit
• 20 Kasım Cuma 15:00 New York (23:00 TR) — ep004 [omnifacts] — (başlık henüz yok) — kuyrukta (henüz yüklenmedi, tahmini)
```

### Bir videoyu durdurmak (hold) ve geri almak (release)

Yayından önce, tercihen haftalık önizlemeyi görünce:

```bash
gh workflow run daily-publish.yml -f mode=hold -f episode=ep003
```

Video gizli (private) kalır, zamanlaması kaldırılır, kuyrukta `held` olur. Studio'da
düzelt (ya da sil). Tekrar zamanlamak (sıradaki boş gün 15:00 New York):

```bash
gh workflow run daily-publish.yml -f mode=release -f episode=ep003
```

Belirli bir zaman için: `-f at=2026-11-28T15:00:00-05:00`. Henüz yüklenmemiş (`queued`)
bir bölüme `hold` yüklemeyi atlatır; `release` onu tekrar kuyruğa alır. `failed` bir bölüm
`release` ile tekrar `queued` olur.

Aynısı GitHub sitesinden: Actions → Daily publish → Run workflow → mode / episode.
Telefondan da yapılabilir (GitHub uygulaması → Actions).

Yayın saati geçmiş bir videoyu bu araç gizlemez; Studio'dan elle *Private* yap.

## ⚠ Denetlenmemiş projede publishAt kilidi

Google'ın **YouTube API Services denetiminden (audit)** geçmemiş bir Cloud projesiyle API
üzerinden yüklenen videolar YouTube tarafından **private olarak kilitlenebilir**; bu durumda
`publishAt` zamanı gelse bile video herkese açık olmaz ve Studio'dan açmak da işe
yaramayabilir. ep002'de bu kilit görülmedi (elle herkese açık yapılabildi), ama Google bunu
sonradan uygulayabilir.

Belirtisi: zamanı geçmiş bir video hâlâ *Private* ve Studio'da "kilitli/kısıtlı" uyarısı.
Haftalık önizlemeden sonraki ilk yayın gününde bir kez kontrol et. Kilit görürsen denetim
başvurusu yap: https://support.google.com/youtube/contact/yt_api_form — o zamana kadar
günlük iş videoları yüklemeye ve zamanlamaya devam eder, ama yayınlanmaları başvuru
sonuçlanana kadar elle yapılmalı.

## Kota

Günlük kota 10 000 birim. Bir yükleme ≈ 2 051 birim (video 1 600 + küçük resim 50 +
altyazı 400 + kanal kontrolü 1); `hold`/`release` ≈ 51 birim. Günde 1 video bol bol yeter.
Kota Pasifik saatiyle gece yarısı sıfırlanır.

## Python sürümü

Actions Python 3.13 kullanır ve yalnızca `check`, `cloud` ve `schedule` çalıştırır;
`kokoro` (Python < 3.13 ister) orada kurulmaz. Seslendirme ve render Modal'da Python 3.12
imajında yapılır.

## Güvenlik

- Secret'lar yalnızca GitHub Secrets'ta durur; iş akışları onları sadece ihtiyaç duyan
  adıma ortam değişkeni olarak verir, hiçbir adım yazdırmaz. Program da token/istemci
  sırlarını her çıktıda `***` ile maskeler ve CI'da token'ı diske yazmaz.
- CI'da tarayıcı açılamaz: token geçersizse iş net bir hata ile durur; 1–3. adımları
  tekrarla.
- `publish/queue.json` repoya commit edilir; içinde yalnızca bölüm adı, durum, zaman,
  video id, başlık ve kısa notlar vardır — kişisel veri ya da secret yoktur.
