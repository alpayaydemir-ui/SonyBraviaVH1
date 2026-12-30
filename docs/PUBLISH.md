# Zamanlı yayın (GitHub Actions): uzun videolar, Shorts, analiz

Bilgisayar kapalıyken çalışan akış:

```
episodes/epNNN/episode.json push edilir
  └─ Cloud build iş akışı: omnifacts check → omnifacts cloud build (Modal) → schedule add
       └─ publish/queue.json'a "queued" olarak eklenir (bot commit'i)

Her gün ~13:00 UTC (TR 16:00) — Daily publish iş akışı:
  schedule run → sıradaki uzun video günü (Çar/Paz) en fazla 2 gün sonraysa:
              sıradaki "queued" bölümün build'i Modal'dan indirilir
              → YouTube'a GİZLİ (private) yüklenir, publishAt = o gün 15:00 New York
              → "scheduled" olur, queue.json commit edilir
  YouTube, zamanı gelince videoyu kendiliğinden herkese açık yapar.

Her gün ~15:00 UTC — Shorts iş akışı (aşağıda "Uzun bölümlerden kesilen Shorts"): uzun bölümlerden kesilen dikey
Short'lar, her gün 17:00 UTC'de bir tane.

Her pazartesi 13:30 UTC: önümüzdeki 7 günün listesi (uzun + Shorts) GitHub'da bir issue
olarak açılır (GitHub sana e-posta gönderir). Beğenmediğin videoyu yayından önce durdurursun.
Her pazartesi ~14:00 UTC: haftalık analiz raporu issue'su (aşağıda).
```

- **Uzun videolar haftada 2 gün: Çarşamba ve Pazar** (`schedule.LONG_WEEKDAYS`; Alpay kararı
  13.12.2026, Pazar = Three.js/3D yuvası; boşalan emek deyim ve tanıtım short'larına,
  `research/strateji.md`).
  Günlük iş her gün çalışır ama yalnızca sıradaki uzun video günü en fazla 2 gün
  sonraysa yükler (Pzt → Çar, Cum → Paz); ertesi gün yedek denemedir.
  Kanal başına günde en fazla 1 uzun video yüklenir; yayın her zaman **en erken ertesi gün**.
- Yayın saati: **15:00 America/New_York** — yaz saatinde TR 22:00, kışın TR 23:00 (yaz/kış saati geçişleri otomatik hesaplanır).
- Başlığı `#Shorts` ile biten kuyruk kayıtları (ör. `upload-file` ile giden deyim
  Short'ları) uzun video gününü kapatmaz ve günlük 1 uzun video sayısına girmez.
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

### Kuyruktaki bir bölüme sabit gün vermek (`publish_at`)

Çar/Paz dışında bir güne koymak için `publish/queue.json`'da `queued`
duran kayda elle `"publish_at": "2026-12-13T20:00:00Z"` (UTC, 15:00 New York) yaz, ayrı
commit'le push et. Günlük iş (13:00 UTC) o gün en fazla 2 gün kalınca bölümü sıranın önüne
alıp o saate zamanlar; o gün başka uzun video yüklemez (günde 1). Sabit gün, diğer bölümlerin
gün seçiminde dolu sayılır; diğerleri Çar/Paz sırasına devam eder. Tarih kaçmışsa
(≤ 15 dk) alan silinir, bölüm normal sıraya döner. `hold` sabit tarihi de siler.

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

**Düzeltilmiş sürümle değiştirmek (replace):** önce `hold`, sonra yeni videoyu `media/<bölüm>`
dalına koyup `upload-file` + `-f replace=true` (yerelde `--replace`). Yeni video yüklenir ve
zamanlanır; eski video gizli kalır, kimliği kuyruk notuna yazılır. Silmek için (geri alınamaz, önce Alpay'ın
onayı): `-f mode=delete-old -f episode=ep190`. Yalnız nottaki eski kimlik silinir; yeni sürüm
kanalda yoksa ya da eski video yayında / planlıysa işlem durur.

### Dışarıda render edilmiş tek bir videoyu yüklemek (upload-file)

Modal'da üretilmemiş, yerelde hazırlanmış bir video (ör. ep020 animasyon filmi) için.
Başlık, açıklama, etiketler ve es/pt çevirileri normal bölümler gibi
`episodes/epNNN/episode.json`'dan üretilir; yapay zekâ beyanı (`containsSyntheticMedia`),
"çocuklar için değil" ve kanal kontrolü aynıdır. Bölümler (chapters) ve görsel atıfları
(*Image credits*) eklenmez — filmde CC BY görsel varsa aşağıdaki `metadata_en.txt` ile ver.

1. `episode.json`'a `"build": "external"` ekle, sonra main'e push et. Cloud build bu bölümü
   atlar (Modal build yok, kuyruğa eklenmez; iş özetinde "harici build" notu çıkar).
   `omnifacts check` alanı kabul eder. Bu alan olmadan push edersen Modal da bir video
   üretip kuyruğa ekler → aynı bölüm iki kez yüklenebilir.
2. Videoyu ve küçük resmi geçici bir `media/epNNN` dalına koy (yalnızca medya, main'e
   birleşmez; dosya ≤ 95 MB):

   ```bash
   git worktree add --orphan -b media/ep020 ../media-ep020
   ```

   ```bash
   cd ../media-ep020 && mkdir -p media/ep020 && cp ~/film/video.mp4 ~/film/thumbnail.jpg media/ep020/ && git add media && git commit -m "media ep020" && git push origin media/ep020
   ```

   Zorunlu: `media/epNNN/video.mp4`. Küçük resim: `thumbnail.jpg` (ya da `.png`; > 2 MB
   ise JPEG'e sıkıştırılır). İsteğe bağlı, varsa üretilenin yerine aynen kullanılır:
   `metadata_en.txt`, `translations_es.txt`, `translations_pt.txt`, `subs_en.srt`
   (yoksa altyazı yüklenmez).
3. İş akışını çalıştır — şimdi herkese açık:

   ```bash
   gh workflow run daily-publish.yml -f mode=upload-file -f episode=ep020
   ```

   ya da zamanlı (gizli + publishAt, en az 15 dk sonrası):

   ```bash
   gh workflow run daily-publish.yml -f mode=upload-file -f episode=ep020 -f at=2026-11-27T15:00:00-05:00
   ```

   Site/telefon: Actions → Daily publish → Run workflow → mode: `upload-file`, episode,
   isteğe bağlı at.
4. Bölüm kuyruğa `published` (ya da `scheduled`) olarak video id ile yazılır ve
   `queue.json` commit edilir; günlük iş onu bir daha yüklemez. Kuyrukta zaten yüklenmiş
   (video id'li ya da `scheduled`/`published`/`held`) bir bölüm reddedilir; `queued`
   duran bir kaydı ise devralır. O gün başka video yüklendiyse uyarır ama yükler; bu
   yükleme günlük 1 video sayısına girer (o günkü zamanlı yükleme ertesi güne kalır).
5. Medya dalı (ve `voice/`, `voice-samples/`, `clips/` dalları) bölüm kuyrukta `scheduled`/`published`
   olunca `cleanup-branches.yml` tarafından otomatik silinir (her Daily publish işinden sonra; elle:
   `gh workflow run cleanup-branches.yml`). Elle silmek gerekirse:

   ```bash
   git push origin --delete media/ep020
   ```

Yerelde aynısı: `.venv/bin/python -m omnifacts schedule upload-file ep020 --media DIR [--at ISO]`.

**Shorts** (dikey, 20–45 sn; ilk parti ep021–ep027): `episode.json`'a `"format": "short"` +
`"build": "external"` eklenir; tek item (rank 1) olur, `check` short kurallarını uygular (başlık
`#Shorts` ile biter, 60–110 kelime, ES/PT çeviri; deyim kaynakları phrases.org.uk, wordorigins.org,
OUP vb. kabul edilir). Shorts kendi saatine (17:00 UTC) `upload-file --at` ile zamanlanır;
kuyruktaki başlığı `#Shorts` ile biten kayıt uzun videonun gününü ve günlük yükleme sayısını
tutmaz. Kota yine ortaktır: aynı Pasifik gününde günlük işle birlikte en çok 4 short yükle.
"Şimdi herkese açık" yükleme de aşağıdaki kilide tabidir: video `private` kalırsa
Studio'dan kontrol et.

**Hikâye bölümü** (`"format": "story"` + `"build": "external"`, ilki ep028): konuk yazarın
metni + kaynaklı "gerçekten olabilir mi?" kapanışı. `items` yalnızca kapanıştaki bilgi parçalarıdır
(1–5 adet, her biri 30–110 kelime, izin listesinden kaynaklı); hikâye metni videoda kalır.
`check` açıklamada yazar atfı arar ("story by", "written by" ya da "based on").

**Anlatıcı sesi (narrate.yml):** dış üretimli videonun sesi için `episodes/epNNN/narration.json`
(`{"lines": [{"id", "text"}]}`) yaz, push et, sonra
`gh workflow run narrate.yml -f episode=epNNN`. Modal'da yalnızca önbellekte olmayan satırlar
seslendirilir (Shorts satır önbelleği); her satırın `mp3` + kelime zamanlı `json`'u
`narration-epNNN` artifact'i ve geçici `voice/epNNN` dalı olarak iner
(`git fetch origin voice/epNNN`; iş bitince `git push origin --delete voice/epNNN`).
Hikâye okuma tonu için `-f style=S1|S2|S3` (`voices.STORY_PRESETS`: cümle cümle, uzun
duraklamalı; dal `voice/epNNN-S2`), başka satır dosyası için `-f file=narration_trial.json`.

### Oynatma listeleri (otomatik)
`episode.json`'a isteğe bağlı `"playlist": "<tam başlık>"` (≤150 karakter, `<` `>` yok;
`check` doğrular). Her başarılı yüklemeden sonra (`run` ve `upload-file`) kanal o başlıkta bir
liste arar (`playlists.list mine=true`), yoksa **herkese açık** oluşturur (açıklama:
`publish/playlists.json`, başlık → `description`), videoyu ekler (`playlistItems.insert`,
~50 birim); zaten listedeyse eklemez. Sıra: bölüm adına göre (ep041 < ep042), geç yüklenen
gün araya girer. Hata yüklemeyi bozmaz: uyarı + kuyrukta `playlist: hata` notu.
Token'ın `youtube.force-ssl` izni yeterli, yeniden yetki gerekmez.
Önceden yüklenmişleri eklemek: `daily-publish.yml` → `mode=playlist-sync` (episode boş = hepsi
ya da `ep041 ep042`). Dış üretim (`"build": "external"`) bölümünde alanı eklemek cloud-build'i
tetikler ama iş bölümü atlar (Modal yok, yeniden yükleme yok).
**Kanal denetimi (salt okunur):** `daily-publish.yml mode=audit` kanalı kayıtla karşılaştırır: tekrar yükleme, kayıtsız/eksik video, yanlış saat, aynı saatte iki yayın, liste hataları (`src/omnifacts/audit.py`).

Alanı olmayan eski bölümler `publish/playlist_map.json`'dan okunur (dosyayı değiştirmek build tetiklemez); otomatik short `epNNN-rNN` ana bölümün listesine girer, `playlist-sync` `shorts.json`'u da kapsar ve yalnız `remove` altında açıkça yazılı videoları listeden çıkarır.

## Uzun bölümlerden kesilen Shorts (shorts.yml)

Her uzun bölümün bir maddesi tek başına 1080x1920 bir Short olur (~35–45 sn):

```
hook sorusu (yeni satır, bir kez seslendirilir)
  → maddenin anlatımı (uzun videonun Modal'daki ses önbelleğinden; "Next, …" köprüsü kesilir)
  → kapanış (3 sabit CTA'dan biri, bir kez seslendirilir, önbellekte durur)
```

- Görüntü: planda `clips` varsa maddeyi **birebir gösteren** Wikimedia Commons videoları
  (ör. tardigrad mikroskop çekimi; render anında lisans filtresi: PD / CC0 / CC BY / CC BY-SA,
  yazar adı şart) her iki çekimden birinde, aradakilerde maddenin lisanslı görselleri.
  Uygun klip yoksa ya da indirilemezse yalnız görseller kullanılır (render durmaz, uyarı
  `short_info.json`'da). Konuyu göstermeyen "temsili" klip **eklenmez**.
- Kendi 3D klibimiz (Three.js denemesi, 06.12): `clips` içinde `"local:<ad>"` →
  `assets/clips/<ad>.mp4` + `<ad>.json` (author, license, source_url; doku lisansı). Üretim:
  `tools/three3d` (`npm ci`, `node render.mjs --scene … --out ../../assets/clips/<ad>.mp4`;
  1200x1200 kare, 30 fps, etiketler x 160–1040 içinde). Ayrıntı:
  `research/threejs-venus-short-2026-12-06.md`. Klipte üst ~200 px'e yazı konmaz (hook/başlık
  bandı). Uzun bölümde (10.12): madde alanı `"clip": "local:<ad>"` → klip maddenin 2. çekimi
  olur (1920x1080, 12 sn; `--page <sayfa> --size 1920x1080`); `check` eksik klip/kredide
  durur, 4'ten fazla klipte uyarır. Not: `research/threejs-batch1-2026-12-10.md`. Konu dışı bir madde görseli `"skip_images": ["<başlık parçası>"]` ile bu Short'tan çıkarılır.
- Hareket: ~3,3 sn'de bir kesme (2–4,5 sn; mümkünse cümle arasındaki duraklamaya oturur);
  her çekimde kare görsel/klip ile bulanık arka plan ters yönde kayar (paralaks), görselde
  Ken Burns. İlk 2–3 sn'de kinetik hook kartı (büyüyerek gelir, bir kelime renkli).
- Çeşitlilik (şablon görünmesin): 3 görünüm yayın gününe göre döner, art arda iki gün
  aynı olmaz — `top` (üst bant, sarı, "space" müziği), `card` (görsel üstünde kutulu kart,
  camgöbeği, "ocean"), `words` (kelime kelime konuşmayla gelir, mercan, "neutral").
  Altyazı rengi, hook düzeni, müzik tonu ve kamera hareketleri birlikte değişir.
- Ses: anlatım + `music.py` ile sentezlenen fon müziği (konuşmada kısılır) + 2–4 hafif
  efekt (açılışta "pop", hook→madde kesmesinde ve cümle arasındaki bir kesmede "whoosh",
  bitiş kartında "pop"; hepsi ffmpeg ile üretilir, yalnız sessiz anlarda). Hedef **-14 LUFS**,
  gerçek tepe ≤ -1 dBTP (render -2'ye normalleştirir; -0,3 üstü reddedilir).
- Ekranda görsel/klip atfı (sol üst), köşede "OmniFacts" işareti, üstte madde başlığı,
  kelime kelime altyazı ve bitiş kartı ("FULL TOP 10 / LINK BELOW / FOLLOW OMNIFACTS").
  Altyazı ve yazılar Shorts arayüzünün kapladığı yerlerin dışında: sağ %12 ve alt %18 boş.
- Süre 15–60 sn dışında render reddedilir, 20–45 sn dışında uyarı verir.
- Açıklama: hook, maddenin ilk iki cümlesi, **uzun videonun bağlantısı**
  (`publish/queue.json`'daki video id), kaynak, görsel ve video atıfları, `#Shorts`.
  Shorts akışında açıklamadaki bağlantı tıklanmaz: Studio'da Short'a **"İlgili video"**
  olarak uzun videoyu bağlamak (API'de yok, elle, Short başına 10 sn) izlenmeyi artırır.
- Başlıklar planda elle yazılır, `#Shorts` ile biter, ≤ 100 karakter; iki başlık aynı üç
  kelimeyle başlayamaz (tekrarlayan içerik politikası).

**Plan:** `shorts/plan.json` — en güçlü hook'lar önce. Her kayıt: `id` (`epNNN-rRR`),
`parent`, `rank`, `hook` (soru, `?` ile biter), `title`, isteğe bağlı `clips` (en çok 4
Commons dosya adı, `"File:….webm"`/`.ogv`; eklemeden önce klibe bakıp konuyla birebir
eşleştiğini doğrula). Kontrol (ücretsiz):

```bash
.venv/bin/python -m omnifacts.shorts check
```

**Takvim:** 7 Aralık 2026'dan itibaren her gün **17:00 UTC** (TR 20:00) bir Short. Bir
Short yalnızca ana uzun videosu o saate kadar zamanlanmış/yayınlanmışsa seçilir; art arda
iki gün aynı bölümden Short çıkmaz (başka aday varsa). Shorts iş akışı (`shorts.yml`) her gün
çalışır, sıradaki Short en fazla 2 gün sonraysa yükler (private + publishAt) ve
`publish/shorts.json`'a yazar. Sıradakiler: `python -m omnifacts.shorts next` (haftalık
önizleme issue'sunda da var).

**Üretim (Modal):** sıradaki Short render edilmemişse sıradaki 7'si birlikte render
edilir: yeni hook/CTA satırları tek bir GPU başlatmasıyla seslendirilir (yalnızca o satırlar,
≈0,03–0,05 $), Short'lar CPU'da paralel üretilir (Short başına ≈0,01 $). Uzun videonun
anlatımı yeniden sentezlenmez. Volume: `/shorts/<kanal>/<id>/` (mp4, `subs_en.srt`,
`credits.txt`, `short_info.json`), satır önbelleği `/shorts/<kanal>/tts/`, klip önbelleği
`/shorts/<kanal>/clips/`. Görünüm yayın gününe bağlı olduğundan bir Short'un günü kayarsa
o Short CPU'da yeniden render edilir (≈0,01 $, GPU yok). Hook ya da başlık
değişirse o Short bir sonraki çalışmada yeniden render edilir.

**Deneme (yükleme yok, kayıt yok):**

```bash
gh workflow run shorts.yml -f mode=dry-run -f id=ep006-r01
```

Çıktı: iş özetinde süre/ses yüksekliği/boyut, `short-dry-run` artifact'ında kontak sayfası,
mp4, metadata ve altyazı. Render volume'da kalır; gerçek yükleme aynı dosyayı kullanır.

**Durdurmak / tekrar zamanlamak:**

```bash
gh workflow run shorts.yml -f mode=hold -f id=ep006-r01
```

```bash
gh workflow run shorts.yml -f mode=release -f id=ep006-r01 -f at=2026-12-20T17:00:00Z
```

## Haftalık analiz raporu

`weekly-analytics.yml` her pazartesi ~14:00 UTC son 7 günün (YouTube verisi ~2 gün geriden
gelir) raporunu issue olarak açar: video başına izlenme, toplam izlenme, ortalama izleme
süresi ve yüzdesi, kazanılan abone, API veriyorsa gösterim ve tıklama oranı, trafik
kaynakları (Shorts akışı / ana sayfa / arama …) ve önceki haftaya göre değişim. Ücretsiz:
YouTube Analytics API + Data API'den 1 birim.

Token'da analiz izni yoksa iş **hata vermez**: özete "atlandı" notu yazar, issue açmaz.
Elle deneme (issue açmadan): Actions → Weekly analytics → Run workflow.

### Bir kerelik: analiz iznini ver (sahibin yapacağı, ~3 dakika)

1. Google Cloud Console'da OmniFacts projesini seç ve **YouTube Analytics API**'yi aç:
   https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com → **Enable**.
2. Kendi bilgisayarında depo klasöründe `git pull` yap (`gh auth status` giriş yapmış olmalı).
3. Şu komutu çalıştır:

   ```bash
   .venv/bin/python -m omnifacts.analytics authorize
   ```

4. Açılan tarayıcıda **OmniFacts kanalını (marka hesabını)** seç; "doğrulanmamış uygulama"
   uyarısında *Advanced → devam* de; tüm izinlerde **İzin ver**. Komut yeni token'ı
   `~/.config/omnifacts/token-omnifacts.json` dosyasına yazar ve GitHub secret'ı
   `YT_TOKEN_JSON_OMNIFACTS`'ı **kendisi** günceller (token ekrana yazılmaz, sohbete
   yapıştırılmaz).
5. Kontrol: Actions → **Weekly analytics** → Run workflow → özette tablo görünür.

Yeni token yükleme iznini de içerir: günlük yüklemeler aynen sürer. gh yoksa ya da secret
yazılamazsa komut elle yapılacak tek satırı söyler
(`gh secret set YT_TOKEN_JSON_OMNIFACTS < ~/.config/omnifacts/token-omnifacts.json`).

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
altyazı 400 + kanal kontrolü 1; `upload-file` altyazısızsa ≈ 1 651); `hold`/`release` ≈ 51 birim.
Bir Short ≈ 2 001 birim (küçük resim yok). En yoğun gün: uzun video + Short ≈ 4 050 birim;
bir yeniden deneme de sığar. Haftalık analiz raporu Data API'den yalnızca 1 birim harcar
(YouTube Analytics API'nin kotası ayrıdır). Aynı gün `upload-file` ile çok sayıda video
yüklemek kotayı doldurabilir: o günün zamanlı yüklemesi ertesi güne kalır.
Kota Pasifik saatiyle gece yarısı sıfırlanır.

## Python sürümü

Actions Python 3.13 kullanır ve yalnızca `check`, `cloud` ve `schedule` (ör. `upload-file`) çalıştırır;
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

## Görsel kontrolü ve konu dışı görsel atma (uzun bölüm)
Render edilen kareler Modal GPU olmadan *Actions → Inspect build* (`episode=ep145`) ile bakılır: kontakt sayfaları artifact olur (3 gün).
Konu dışı bir görsel `episode.json` içinde `"skip_images": ["<başlık parçası>"]` ile atılır (yeni arama yapılmaz, anlatım değişmediği için GPU açılmaz).
