# Bulutta toplu üretim (Modal)

Bölümler [Modal](https://modal.com) üzerinde üretilir: anlatım GPU'da, görüntü işleme
(render) ucuz CPU'da. Bilgisayarın açık kalması gerekmez. Ücret, kullanılan saniye
kadardır. Haftalık parti, 7 bölümü paralel üretir.

Kod: `src/omnifacts/modal_app.py` (bulut tarafı), `src/omnifacts/cloud.py` (yerel komutlar).

## Kurulum (bir kez)

1. **Modal hesabı aç:** https://modal.com (GitHub ile girilebilir).
2. **Harcama sınırı koy:** Modal panelinde *Settings → Usage & Billing* altında aylık
   bütçe sınırı belirle (ör. 10 $). Böylece bir hata olsa bile fatura bu tutarı geçmez.
   `--max-usd` (aşağıda) yalnızca tek bir partiyi sınırlar. Asıl güvence bu panel sınırıdır.
3. **Paketleri kur:**
   ```bash
   .venv/bin/pip install 'modal>=1.0'
   ```
   (Bu, `pyproject.toml` içindeki `[cloud]` extra'sının karşılığıdır:
   `pip install -e '.[cloud]'`. Ancak Python 3.13'te kokoro yüzünden `-e .` çözülemez,
   bu yüzden doğrudan `modal` kurulur.)
4. **Modal'a giriş yap:** tarayıcı açılır, token `~/.modal.toml` dosyasına yazılır.
   Token'ı kimseyle paylaşma, repoya koyma.
   ```bash
   .venv/bin/modal token new
   ```
5. **Referans sesi yükle:** `assets/voice/narrator_ref.wav` yalnızca volume'a gider.
   İmaja girmez, git'e de girmez.
   ```bash
   .venv/bin/python -m omnifacts.cloud setup
   ```

## Komutlar

`python -m omnifacts.cloud …` ile çalışır. CLI'ye bağlandığında `omnifacts cloud …` da
olacak.

| Komut | Ne yapar |
|---|---|
| `setup` | Referans sesi volume'a yükler (`/voice/narrator_ref.wav`). İçeriği yazdırmaz. |
| `build EP_DIR [EP_DIR…]` | Partiyi başlatır. Bölümler paralel çalışır. İlerlemeyi gösterir, sonda tablo ve toplam $ verir. |
| `status` | Volume'daki build'leri listeler (durum, bitiş zamanı, süre, maliyet). |
| `fetch EP [--out out/]` | `/builds/omnifacts/EP/` klasörünü `out/EP/` altına indirir. Ara dosyalar (`build/`) yalnızca `--all` ile iner. |

`build` seçenekleri:

- `--style auto` (varsayılan: konuya göre seçilir) ya da bir stil adı, ör. `hud-scifi`
- `--channel omnifacts` (volume'da `/builds/<kanal>/` klasörü)
- `--max-usd 5`: tahmini toplam bu tutarı aşarsa **hiçbir şey başlatılmaz** (çıkış kodu 3)
- `--dry-run`: planı ve maliyet tahminini yazar. Ağa dokunmaz, Modal gerekmez.
- `--skip-preflight`: partiden önceki GPU ön kontrolünü atlar (aşağıya bak).
- `--only-images`: yalnızca görselleri indirir (önbellekte olanlar tekrar inmez) ve görsel
  kapısını kontrol eder. TTS ve render yapılmaz. Maliyeti dry-run gibi önceden yazılır;
  bölüm başına bir sentin altındadır.
- `--detach` (varsayılan) / `--no-detach`: detach açıkken bilgisayar kapansa da build'ler
  bulutta sürer. Sonucu `status` ve `fetch` ile alırsın. Yarıda durdurmak için:
  `.venv/bin/modal app stop omnifacts`

Örnek:

```bash
.venv/bin/python -m omnifacts.cloud build episodes/ep003 episodes/ep004 --dry-run
```

```bash
.venv/bin/python -m omnifacts.cloud build episodes/ep003 episodes/ep004
```

```bash
.venv/bin/python -m omnifacts.cloud fetch ep003
```

Çıkış kodları: `0` hepsi tamam, `1` en az bir bölüm başarısız, `2` hatalı argüman ya da
bölüm, `3` bütçe aşımı nedeniyle başlatılmadı, `4` ön kontrol başarısız, hiçbir bölüm
başlatılmadı, `5` hata yok ama en az bir bölüm `needs_review` (görseli eksik).

## Nasıl çalışır

**Önce görseller, tek sırada.** `fetch_images` (1 çekirdekli tek bir CPU konteyneri,
`max_containers=1`) partideki bölümlerin görsellerini **sırayla** arar ve indirir. İlk
gerçek partide 7 bölüm Wikimedia'yı aynı anda vurdu ve HTTP 429 aldı. Her bölümün
`images/` klasörü volume'da `/images/<kanal>/<ep>/` altında saklanır. Bu klasör sonraki
çalıştırmaların önbelleğidir: `assets.fetch_image_sets` hazır olanları tekrar indirmez.

**Görsel kapısı.** Her bölüm için `gate.json` yazılır. Her item segmentinde ve intro'da
en az 1 görsel olmalıdır. Hook ayrıca aranmaz, item'ların ilk fotoğraflarını ödünç alır;
bu yüzden bölümde herhangi bir görsel olması yeterlidir. Tek görselli item (nadir türler:
Pseudoliparis, Osedax, barreleye gibi) build edilir, status `ok` kalır; `build_info.json`
içindeki `warnings` listesine "item07: only 1 image(s), 2 recommended …" yazılır ve tabloda
"few images" notu çıkar. Render tek görseli 10 sn'den uzun segmentlerde farklı Ken Burns
hareketleriyle (zoom/pan) tekrar eder: her ≤10 sn'de yeni kadraj, art arda iki çekimde
aynı hareket olmaz (gerçek item'lar ≥17 sn, yani en az 2 kadraj). Kapıdan geçemeyen
bölüm GPU'ya ve render'a hiç gitmez. `build_info.json` dosyası `status: "needs_review"`
ve eksik segmentlerin listesiyle (`missing_images`) yazılır. Maliyeti birkaç sentin
altındadır. Hiçbir bölüm kapıdan geçemezse ön kontrol de atlanır.

**P19 / kuyruk:** yalnızca `build_info.json` içinde `"status": "ok"` olan bölümler
yüklenebilir. `needs_review` bölümler kuyruğa alınmamalı. Görselleri düzeltildikten sonra
`--only-images` ile kontrol edilip yeniden build edilir.

Ardından her bölüm için `build_episode` (küçük bir yönetici fonksiyon) iki aşamayı sırayla
çağırır:

1. **`synthesize_narration`: GPU (L4), 2 çekirdek, 8 GiB.** Chatterbox ile anlatımı üretir.
   Ses ve cümle önbelleği `/builds/<kanal>/<ep>/build/` altına yazılır.
2. **`render_episode`: yalnızca CPU, 4 çekirdek, 8 GiB.** Görselleri volume'dan
   **çevrimdışı** okur (görsel sunucularına hiç bağlanmaz). Normal `omnifacts build` akışını
   çalıştırır: görsel arama ve indirme, müzik, görseller, render, küçük resim, metadata.
   TTS adımı her cümleyi önbellekte bulur, bu yüzden model hiç yüklenmez. CPU imajında
   Chatterbox yoktur. Önbellekte eksik olursa saatlerce CPU'da sentez yapmaz, açık bir
   hatayla durur.

Partinin başında `prefetch_models` (CPU) model ağırlıklarını volume'a bir kez indirir.
GPU'lar sonra çevrimdışı (`HF_HUB_OFFLINE=1`) yükler. Böylece 7 GPU aynı anda aynı 3 GB'ı
indirmez. Referans ses volume'da yoksa parti GPU açılmadan durur.

**Ön kontrol (`preflight`).** Ardından tek bir GPU konteyneri Chatterbox'ı yükler ve gerçek
anlatıcı ayarlarıyla kısa bir cümle seslendirir. Bunu yaparken PerTh filigranının
yüklendiğini de kontrol eder. Maliyeti tahminen 0,05 $'dır ve plandaki toplama dahildir.
Başarısız olursa parti hiç başlamaz (çıkış kodu 4). Böylece bozuk bir imaj 7 bölüm boyunca
GPU yakmaz. `--skip-preflight` ile atlanabilir.

**Hızlı başarısızlık.** Model yüklenemezse (ImportError, TypeError gibi kalıcı bir kurulum
hatası) bölüm yeniden denemeden, gerçek sebebi yazarak hemen durur. Hata saklanır, her
segment modeli yeniden yüklemeye çalışmaz. Yalnızca ağ hataları (bağlantı, zaman aşımı,
OSError) yeniden denenir.

**Filigran (PerTh).** Chatterbox her çıktıya resemble-perth ile duyulmayan bir filigran
basar. Bu açık kalır. perth, `pkg_resources` modülüne ihtiyaç duyar ve bu modül
setuptools 81'de kaldırıldı. Yoksa perth sessizce `PerthImplicitWatermarker = None` yapar
ve model `'NoneType' object is not callable` hatasıyla düşer. GPU imajı bu yüzden
`setuptools<81` sabitler (`modal_app.PERTH_DEPS`). Yerelde de aynı durumda artık açık bir
hata mesajı çıkar.

**Yeniden build (GPU'suz).** GPU aşaması bitince `build/narration.json` dosyasına
anlatımın parmak izi yazılır: segment metinleri, diller ve anlatıcı ayarları (referans
sesin özeti dahil). Aynı bölüm yeniden build edildiğinde parmak izi tutuyorsa GPU
konteyneri hiç açılmaz. Render, volume'daki ses önbelleğini kullanır. Başlık veya
açıklama değişikliği parmak izini bozmaz; anlatılan metin değişirse bozar. Önbellek
eksik çıkarsa (CPU imajında Chatterbox yok, hızlı hata verir) bir kez GPU ile yeniden
denenir. Yarıda kalan bir TTS de yeniden başlatıldığında cümle önbelleğini kullanır,
yalnızca eksik kısmı sentezler. Plandaki `rebuild $` sütunu bu durumun tahminidir: 8–10
dakikalık bir bölüm için **≈0,05–0,06 $** (yalnızca render, görseller ve yönetici).

**Neden iki aşama?** GPU konteyneri saatte yaklaşık 0,96 $ tutar (L4 + 2 çekirdek +
8 GiB). 4 çekirdekli CPU konteyneri saatte yaklaşık 0,25 $ tutar. Render (ffmpeg + Pillow)
GPU kullanmaz. Tek aşamada GPU, render boyunca boşta faturalanırdı. 10 dakikalık bir
bölümde tahmin: iki aşamada **≈0,28 $**, tek aşamada **≈0,47 $**, yani yaklaşık %40 daha
ucuz.

### GPU seçimi: L4

- Chatterbox (~0,5 milyar parametre, fp32 ~3,2 GB) her iki kartın belleğine rahatça sığar.
- Üretim otoregresif ve tek akışlı (batch 1). Hızı büyük ölçüde çekirdek başlatma
  gecikmesi ve tek akışlı bellek okuması belirler. A10G'nin daha yüksek bellek bant
  genişliği bunu kabaca 1,2–1,5 kat hızlandırabilir. Ama saat ücreti %38 daha yüksektir
  (0,000306 $/s, L4 için 0,000222 $/s).
- Toplam süre birkaç saati değil dakikaları bulduğu için hız farkı önemsiz. Maliyet
  önemli. Bu yüzden **L4** seçildi. Değiştirmek için `cloud.py` içindeki `GPU = "L4"`
  satırını değiştir (`GPU_USD_PER_S` içindeki bir ad). İlk partinin `build_info.json`
  dosyalarındaki `gpu_seconds` değeri gerçek hızı gösterir.

## Volume yapısı (`omnifacts-data`)

```
/voice/narrator_ref.wav              özel referans ses (setup)
/cache/hf/                           HF_HOME: Chatterbox model ağırlıkları
/images/<kanal>/<epNNN>/             görsel önbelleği (sets/, credits.json) + gate.json
/builds/<kanal>/<epNNN>/             yükleme klasörü (mp4, thumbnail, srt, metadata, credits)
/builds/<kanal>/<epNNN>/build_info.json     özet: status "ok" ya da "needs_review"
/builds/<kanal>/<epNNN>/build_failed.json   başarısızsa (aynı biçim, status "failed")
/builds/<kanal>/<epNNN>/build/       ara dosyalar, TTS cümle önbelleği, episode.json kopyası
```

İmaja yalnızca `src/omnifacts/` ve `assets/fonts/` girer (`cloud.IMAGE_DIRS`). `voice`
klasörleri, `.wav`/`.mp3` dosyaları ve önbellekler filtrelenir. Bunu
`tests/test_cloud.py` kontrol eder.

### `build_info.json`

```json
{
  "schema": 2,
  "channel": "omnifacts",
  "episode": "ep003",
  "status": "ok",
  "style": "auto",
  "gpu": "NVIDIA L4",
  "started_at": "2026-11-23T03:00:00+00:00",
  "finished_at": "2026-11-23T03:21:40+00:00",
  "duration_s": 1300.0,
  "narration_s": 480.2,
  "gpu_seconds": 610.4,
  "cpu_seconds": 680.9,
  "estimated_usd": 0.2215,
  "cost_breakdown": {"images_cpu": 0.0018, "tts_gpu": 0.1728, "render_cpu": 0.0525,
                     "orchestrator": 0.0062},
  "outputs": ["UPLOAD.md", "audio_en.m4a", "images/credits.json", "metadata_en.txt",
              "omnifacts_ep003_main.mp4", "subs_en.srt", "thumbnail_en.png"],
  "warnings": [],
  "error": null,
  "narration_cached": false,
  "image_counts": {"intro": 3, "item10": 4, "item09": 2},
  "missing_images": []
}
```

`status` değerleri: `ok` (yüklenebilir), `needs_review` (görsel kapısı geçilmedi, render
yok, `missing_images` örn. `[{"segment": "item03", "have": 0, "need": 1}]`), `failed`
(`build_failed.json`). `narration_cached: true` anlatımın önbellekten geldiğini, GPU
kullanılmadığını gösterir.

`gpu_seconds` ve `cpu_seconds` fonksiyon gövdesinin süresidir. Maliyet hesabına her
konteyner için 40 sn soğuk başlatma ve kapanma payı eklenir.

## Maliyet tahmini

Modal liste fiyatları (saniye başına, https://modal.com/pricing ile karşılaştır):
L4 0,000222 $, CPU çekirdeği 0,0000131 $, bellek 0,00000222 $/GiB.

Tahmin varsayımları (`cloud.py`, ilk partiden sonra `build_info.json` ile düzeltilmeli):
konuşma hızı dakikada 150 kelime, GPU'da sentez gerçek zamanlı (1 sn ses = 1 sn GPU)
+ 120 sn model yükleme, render videonun 1,5 katı süre + 90 sn.

| Anlatım süresi | GPU | CPU | Tahmini $ / bölüm |
|---|---|---|---|
| 5 dk | 7 dk | 9 dk | ≈0,17 |
| 8 dk | 10 dk | 13,5 dk | ≈0,24 |
| 10 dk | 12 dk | 16,5 dk | ≈0,28 |
| 15 dk | 17 dk | 24 dk | ≈0,40 |

2 bölümlük haftalık parti (Çar/Paz, 13.12.2026'dan beri) tahminen **≈0,5–0,6 $**, ayda **≈2–2,5 $** tutar;
Shorts (haftada 7, `docs/PUBLISH.md` "Shorts") haftada ≈0,1 $ ekler. İlk partide
imaj kurulumu (birkaç dakika CPU) ve model indirmesi için birkaç sent daha eklenir. Volume
depolaması şu an ücretsiz kotanın içindedir.

## GitHub Actions'tan çalıştırma

Modal CLI ve SDK, token'ı `~/.modal.toml` yerine şu ortam değişkenlerinden de okur:

- `MODAL_TOKEN_ID`
- `MODAL_TOKEN_SECRET`

Kurulum:

1. Modal panelinde *Settings → API Tokens → New Token* ile CI'ya özel bir token oluştur.
2. GitHub deposunda *Settings → Secrets and variables → Actions* altına iki secret ekle:
   `MODAL_TOKEN_ID` ve `MODAL_TOKEN_SECRET`.
3. Workflow adımında bunları ortam değişkeni olarak geçir. Bu kısım P19'a ait, aşağıdaki
   yalnızca bir örnek:

```yaml
- run: pip install ".[upload,cloud]"   # Python 3.13: kokoro/torch atlanır
- run: python -m omnifacts cloud build episodes/ep010 episodes/ep011 --max-usd 5  # repo kökünden
  env:
    MODAL_TOKEN_ID: ${{ secrets.MODAL_TOKEN_ID }}
    MODAL_TOKEN_SECRET: ${{ secrets.MODAL_TOKEN_SECRET }}
```

Yerel tarafın Chatterbox/torch kurmasına gerek yoktur. `build` yalnızca `episode.json`
dosyasını doğrular ve Modal'ı çağırır. Referans ses Actions'a hiç gelmez, volume'da durur.
Token'ları asla `echo` ile yazdırma ve log'a düşürme.

### Proje kökü

İmaja eklenecek dosyalar (`src/omnifacts/`, `assets/fonts/`) ve `setup`'ın yüklediği
`assets/voice/narrator_ref.wav` proje kökünden alınır. Kök şu sırayla aranır:

1. `OMNIFACTS_ROOT` ortam değişkeni (bir checkout olmalı: `pyproject.toml`, `assets/`,
   `src/omnifacts/`),
2. çalışma dizini ve üst dizinleri,
3. modülün kendi kaynak ağacı (editable kurulum).

Normal `pip install .` ile paket site-packages'a kurulur ve yanında `assets/` olmaz. Bu
yüzden CI'da komutlar repo kökünden çalıştırılmalı ya da `OMNIFACTS_ROOT` verilmeli.
Kök bulunamazsa komut açık bir hata ve çıkış kodu 2 ile durur. `assets/voice/` hangi
kök bulunursa bulunsun imaja asla eklenmez.

Modal imajı Python 3.12'dir. pyproject'teki `kokoro>=0.9.4; python_version < '3.13'`
koşulu orada doğru çıkar, yani kokoro imaja kurulur. CI'daki 3.13 kurulumu kokoro'yu
(ve torch'u) atlar, bu yerel taraf için gerekmez.

## Bilinen sınırlar

- Bölüm klasöründen yalnızca `episode.json` buluta gönderilir. Bir maddede yerel bir
  görsel dosyası verilmişse (URL ya da arama terimi yerine) bulutta bulunamaz.
- Fiyatlar ve hız varsayımları tahmindir. İlk gerçek partiden sonra `cloud.py` içindeki
  `TTS_GPU_RTF` ve `RENDER_RTF` değerleri `build_info.json` dosyalarına göre ayarlanmalı.
