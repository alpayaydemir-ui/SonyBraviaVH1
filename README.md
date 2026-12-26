# OmniFacts

**OmniFacts** (@OmniFacts_1907) YouTube kanalı için video üretim hattı —
*"Fascinating facts you didn't know!"*

Her bölüm İngilizce bir **"Did you know? / Top 10 facts"** videosudur. Video
**yalnızca İngilizce** seslendirilir (tek ses izi, İngilizce altyazı videoya gömülü).
İspanyolca ve Portekizce ses YouTube'un **otomatik dublaj** (auto-dubbing) özelliğiyle
gelir; Türkçe dublajın İngilizceden desteklenip desteklenmediği Studio'da kontrol edilir.
`es` / `pt` / `tr` için yalnızca başlık ve açıklama çevirileri üretilir
(`translations_<dil>.txt`, Studio'da çeviri olarak eklenir).

| Kod | Kullanım |
|-----|-----|
| `en` | seslendirme, başlık/açıklama/etiketler, altyazı (zorunlu) |
| `es` | başlık/açıklama çevirisi; ses: YouTube otomatik dublaj |
| `pt` | başlık/açıklama çevirisi; ses: YouTube otomatik dublaj |
| `tr` | başlık/açıklama çevirisi; dublaj desteği belirsiz |

Eski çok dilli mod (`--langs en,es,pt,tr`, bölümde o dillerde seslendirme metni
varsa; ör. ep001) hâlâ çalışır: ek ses parçaları üretir, Studio'dan elle yüklenir.
Arka planda yalnızca kamu malı / CC lisanslı fotoğraflar kullanılır.

## Kurulum

Gereksinimler: Python ≥ 3.11, `ffmpeg` (PATH'te). Debian'da sistem `pip`'i
"externally managed" olduğu için sanal ortam kullanılır:

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
```

Kontroller:

```bash
.venv/bin/mypy
.venv/bin/pytest
```

İnternet gerektiren testler `@pytest.mark.network` ile işaretlidir ve varsayılan
olarak atlanır; çalıştırmak için: `.venv/bin/pytest -m network`.

## Kullanım

```bash
.venv/bin/python -m omnifacts build episodes/ep002 --out out/ep002
```

Adımlar (10): bölümü yükle → görsel setleri (`assets.fetch_image_sets`, segment başına
≤ 4) → EN seslendirme (`tts`) → müzik (`music`) → arka planlar + kaplamalar
(`visuals.render_backgrounds` / `render_overlays`, stil `--style` ya da
`styles.style_for_topic`) → altyazı (`captions.build_ass`) → video
(`render.render_video(backgrounds=, overlays=, captions=)`) → küçük resim → mux →
metadata + `UPLOAD.md`. Hata olursa hangi adımda olduğu yazılır (çıkış kodu 1).
Yeni modül/fonksiyonlardan biri yoksa eski yola düşülür (segment başına tek fotoğraf,
klasik kartlar, gömülü altyazı yok) ve uyarı yazılır.

| Seçenek | Anlamı |
|---|---|
| `--out DIR` | Çıktı klasörü (varsayılan `out/<id>/`) |
| `--langs en` | Seslendirme dilleri; varsayılan yalnızca `en` (tek ses izi). Eski çok dilli mod: `--langs en,es,pt,tr` (bölümde o dillerin metni olmalı) |
| `--no-per-lang` | Çok dilli modda dil başına ayrı mp4 üretme |
| `--music auto\|none\|DOSYA` | `auto` (varsayılan): konuya göre mood ile sentezlenmiş müzik; `none`: yalnızca seslendirme; `DOSYA`: kendi telifsiz parçan |
| `--voice LANG=MOTOR:SES[@HIZ]` | Dil bazında anlatıcı; tekrar edilebilir. Ör. `--voice en=kokoro:am_michael@1.05` |
| `--no-images` | Fotoğraf aramasını atla (düz arka planlar) |
| `--no-captions` | İngilizce altyazıyı videoya gömme (`subs_en.srt` yine yazılır) |
| `--style AD` | Görsel stil (`omnifacts.styles`); varsayılan konudan seçilir |

Görsel araması ağ hatası verirse ya da hiç görsel bulunamazsa uyarı yazılır ve
görselsiz devam edilir.

Çıktı klasörü:

```
omnifacts_<id>_main.mp4     video + EN ses (varsayılan tek ses izi; çok dilli modda ek akışlar)
omnifacts_<id>_<dil>.mp4    çok dilli modda dil başına tek sesli yedek video
audio_<dil>.m4a             seslendirme + müzik (~-16 LUFS)
subs_<dil>.srt              altyazılar (YouTube'a ayrıca yüklenir)
thumbnail_en.png            küçük resim
metadata_en.txt             başlık / açıklama (bölümler + Image credits) / etiketler
translations_<dil>.txt      başlık + açıklama çevirisi (Studio → Diller)
UPLOAD.md                   adım adım YouTube Studio rehberi (otomatik dublaj dahil)
images/                     fotoğraflar + credits.json (önbellek; reddedilen adaylar ve nedenleri)
build/                      müziksiz (kuru) seslendirme, tts önbelleği, müzik altlığı,
                            arka planlar/kaplamalar, subs_en.ass, video_silent.mp4
```

## Ses motorları

`omnifacts.voices` — varsayılanlar `DEFAULT_VOICES`:

| Dil | Varsayılan | Not |
|---|---|---|
| `en` | `kokoro:am_michael` | yerel, Apache-2.0, sakin ve sıcak erkek ses |
| `es` | `edge:es-MX-JorgeNeural` | çevrimiçi |
| `pt` | `edge:pt-BR-AntonioNeural` | çevrimiçi |
| `tr` | `edge:tr-TR-AhmetNeural` | çevrimiçi (Kokoro'da Türkçe yok) |

- **kokoro** — Kokoro-82M, yerel CPU (~0,65× gerçek zaman). EN, ES, PT.
- **edge** — Microsoft Edge çevrimiçi sesleri; resmi bir lisansı yok, yedek olarak.
- **chatterbox** — yerel ses klonlama (MIT), `pip install '.[clone]'`. Bu 4 çekirdekli
  CPU'da ~13× gerçek zamandan yavaş, yaklaşık 3,5 GB RAM ister; asla varsayılan değil.

Lisanslar, örnek sesler ve dinleme notları: [samples/README.md](samples/README.md).

## Görseller ve lisans politikası

`omnifacts.assets.fetch_images` her madde (ve mümkünse intro) için bir fotoğraf seçer.
Yalnızca API anahtarı gerektirmeyen, telifsiz kaynaklar:

- **NASA Image and Video Library** — kamu malı; üçüncü taraf hak sahibi (©,
  "courtesy of", NASA dışı "credit:") geçen sonuçlar reddedilir.
- **Wikimedia Commons** — yalnızca kamu malı, CC0, CC BY, CC BY-SA.
- **NOAA** — kamu malı; yalnızca `item.image` içinde doğrudan URL olarak.

**İstisna — dış üretimli hikâye videoları (Alpay onayı, 2026-12-02):** sahne betimleyen
kısa video klipler **Pixabay** ya da **Pexels**'ten (ikisinin lisansı da ücretsiz, ticari kullanım
serbest) gelebilir; `stock-clips.yml` + depo sırrı `PIXABAY_API_KEY` / `PEXELS_API_KEY`; gerçek dönem filmi için aynı iş akışında anahtarsız `provider=archive` (`tools/arsiv/README.md`). Atıf zorunlu değildir ama açıklamaya yazılır.

Ücretli / "all rights reserved" görsel kullanılmaz. Seçilen her görselin
atfı `images/credits.json`'a, YouTube açıklamasının *Image credits* bölümüne ve
`UPLOAD.md`'ye yazılır; kartta küçük bir kaynak satırı görünür. `episode.json`'da
isteğe bağlı `"image"` (madde) / `"intro_image"` (üst düzey) alanlarıyla arama
metni veya sayfa URL'si verilebilir.

## Müzik

`omnifacts.music` — dış ses dosyası kullanmaz, telif sorunu yoktur:

- `make_ambient(duration, out, mood=..., seed=...)` — ffmpeg ile sentezlenen sakin
  pad/drone (yavaş LFO'lu sinüsler, lowpass, `aecho` yankı, başta/sonda fade),
  48 kHz stereo. Her ses farklı, oransız periyotlarla nefes alır; tekrar hissi azdır.
- `mix_music(voice, music, out, music_db=-20, duck=True)` — müzik konuşma altında
  seslendirmeden ~20 dB aşağıda, konuşma aralarında 8 dB yükselir
  (`sidechaincompress`). Çıkış, seslendirmeyle **sample-exact** aynı uzunluktadır;
  toplam ses ~-16 LUFS.

Kendi parçanı kullanmak için: `--music parcam.mp3` (yalnızca telifsiz/lisansı uygun
parçalar; atıf gerekiyorsa açıklamaya ekle).

## Trend aracı

```bash
.venv/bin/python -m omnifacts trends "deep sea creatures" --queries 6
```

`yt-dlp` arama metadatası ile konudaki popüler videoları, başlık kalıplarını ve
anahtar kelimeleri inceler (video indirmez); raporu `research/<konu>-<tarih>.md`
olarak yazar. Aynı araç `python -m omnifacts.trends` olarak da çalışır.

## API ile yükleme

`build` çıktısı YouTube Data API v3 ile yüklenebilir (Studio'da elle yükleme adımları
`UPLOAD.md` içinde).

Bir kez kurulum:

1. `.venv/bin/pip install -e '.[upload]'` (`google-api-python-client`,
   `google-auth-oauthlib`, `google-auth-httplib2`).
2. Google Cloud Console'da proje → *YouTube Data API v3*'ü etkinleştir → OAuth consent
   screen (External; kanal sahibi hesabı *Test users*'a ekle) → *Credentials* → *OAuth
   client ID* → **Desktop app** → JSON'u indir ve
   `~/.config/omnifacts/client_secret.json` olarak kaydet (`chmod 600`). Dosya yoksa
   komut bu adımları Türkçe olarak yazar.

```bash
.venv/bin/python -m omnifacts upload out/ep002 --dry-run   # ağ/OAuth yok: gövde + doğrulama
.venv/bin/python -m omnifacts upload out/ep002             # gerçek yükleme (gizli)
```

- İlk çalıştırmada tarayıcı açılır; hesap seçiminde **OmniFacts** kanalını seç. Token
  `~/.config/omnifacts/token.json` dosyasına yazılır (dizin 700, dosya 600), süresi
  dolunca yenilenir. Secret ve token'lar hiçbir çıktıda yazılmaz.
- Bağlanılan kanal `channels.list(mine=True)` ile gösterilir; @OmniFacts_1907 değilse
  yükleme durur (`--expect-channel` ile değiştirilebilir).
- Gönderilenler: video (resumable, ilerleme yüzdesi, ağ hatasında üstel geri
  çekilmeyle yeniden deneme), `metadata_en.txt` başlık/açıklama/etiketleri (sınırlar:
  başlık ≤ 100, açıklama ≤ 5000, etiketler toplam ≤ 500 karakter), kategori 28 (Science
  & Technology), dil `en`, çocuklara özel değil, `containsSyntheticMedia` (AI
  seslendirme), yalnızca **es** ve **pt** başlık/açıklama çevirileri
  (`translations_*.txt`; TR gönderilmez), `thumbnail_en.png` (2 MB üstüyse JPEG'e
  küçültülür), `subs_en.srt` (İngilizce altyazı, taslak değil).

| Seçenek | Anlamı |
|---|---|
| `--dry-run` | Ağa ve OAuth'a dokunmadan gövdeyi, dosya boyutlarını, doğrulamayı yaz |
| `--privacy private\|unlisted\|public` | Gizlilik (varsayılan **private**) |
| `--publish-at 2026-11-20T18:00:00+03:00` | Zamanlanmış yayın (privacy private olur) |
| `--client-secret YOL` | OAuth istemci dosyası (varsayılan `~/.config/omnifacts/client_secret.json`) |
| `--token YOL` | Token önbelleği (varsayılan `~/.config/omnifacts/token.json`) |
| `--expect-channel KANAL` | Beklenen kanal: `@handle`, kanal adı ya da id |
| `--force` | `upload_result.json` olsa bile yeni bir video olarak yükle |
| `--resume` | `upload_result.json` içindeki videonun yalnızca başarısız/eksik adımlarını (küçük resim, altyazı) yeniden dene; video yeniden yüklenmez (`--dry-run` ile ağsız önizleme) |

Sonuç `OUT_DIR/upload_result.json` dosyasına yazılır (video id, URL, gizlilik, küçük
resim ve altyazı durumu, zaman); aynı klasör `--force` olmadan tekrar yüklenmez.
Küçük resim `HTTP 403` ile reddedilirse kanal telefonla doğrulanmamıştır:
https://www.youtube.com/verify adresinden doğrula, sonra `--resume` çalıştır.

Kota: günlük 10000 birim; bir yükleme ~1600 (küçük resim 50 + altyazı 400 ile ~2050),
yani günde en fazla ~4 video. Kota dolarsa (`quotaExceeded`) komut bunu açıkça yazar.

> **Yayın kilidi:** Google denetiminden (YouTube API Services audit) geçmemiş Cloud
> projeleriyle yüklenen videolar YouTube tarafından **private** kilitlenir; herkese açık
> yayın için projenin denetimden geçmesi gerekir.

Elle kalan: Studio → *Diller* → **otomatik dublajı aç (İspanyolca ve Portekizce)** ve
yayınlamadan önce dinle; **Türkçe kapalı kalsın** (Türkçe içerik ayrı kanalda). Bitiş
ekranı da Studio'dan eklenir.

## Klasör yapısı

```
pyproject.toml
src/omnifacts/
    __init__.py
    episode.py      # episode.json şeması, yükleme ve doğrulama (P1)
    tts.py          # 4 dilde seslendirme, SRT, loudnorm (P2)
    voices.py       # ses motorları: kokoro / edge / chatterbox (P5)
    assets.py       # telifsiz fotoğraf arama + atıflar (P6)
    visuals.py      # kart ve küçük resim üretimi (P3, P6)
    render.py       # ffmpeg ile sessiz video (P3)
    music.py        # sentez müzik + ducking karışımı (P8)
    trends.py       # YouTube trend araştırması (P7)
    styles.py       # görsel stiller (P9)
    captions.py     # SRT -> ASS kelime kelime altyazı (P10)
    cli.py          # `python -m omnifacts build|trends` (P4, P8, P12)
    metadata.py     # YouTube başlık/açıklama/etiket + çeviri çıktıları (P4, P12)
samples/            # ses motoru örnekleri + lisans tablosu
episodes/
    ep001/
        episode.json   # bölüm içeriği (elle yazılır, git'te tutulur)
        build/         # ara çıktılar (git'e girmez)
out/                   # nihai çıktılar (git'e girmez)
tests/
```

## `episode.json` formatı

```json
{
  "id": "ep002",
  "topic": "10 Terrifying Facts About Space",
  "title":       {"en": "...", "es": "...", "pt": "...", "tr": "..."},
  "description": {"en": "...", "es": "...", "pt": "...", "tr": "..."},
  "tags":        {"en": ["..."]},
  "hook":        {"en": "..."},
  "intro":       {"en": "..."},
  "items": [
    {
      "rank": 10,
      "headline": {"en": "..."},
      "text":     {"en": "..."},
      "teaser":   {"en": "..."},
      "source": "https://...",
      "image": "orbital debris"
    }
  ],
  "midroll_prompt": {"after_rank": 5, "text": {"en": "..."}},
  "outro":       {"en": "..."}
}
```

Alanlar (`?` = isteğe bağlı):

- **`title`** — YouTube başlığı, ≤ 100 karakter (EN için hedef ≤ 60).
- **`description`** — YouTube açıklaması, ≤ 5000 karakter. Bölümler, kaynaklar,
  görsel atıfları ve hashtag'ler otomatik eklenir.
- **`tags`** — boş olmayan etiket listesi; toplam ≤ 500 karakter (YouTube sınırı).
- **`hook`?** — soğuk açılış, intro'dan **önce** okunur; ≤ 30 kelime (≈ 12 sn).
  Ayrı segment (`key="hook"`, `kind="hook"`); bölümlerde "0:00 Intro" ile birleşir.
- **`intro` / `outro`** — açılış (≤ ~10 sn, "Welcome to…" yok) ve kapanış
  (≤ ~20 sn; son 20 sn end screen için sade kalır).
- **`items`** — tam olarak 10 madde; `rank` 1..10 arası ve tekrarsız. Sıra
  dosyada önemli değil, yüklenince 10 → 1 sıralanır.
  - `headline` — kartta görünen kısa başlık, ≤ 60 karakter.
  - `text` — seslendirilen metin (ilk cümlede şaşırtıcı iddia, kısa açıklama,
    somut karşılaştırma).
  - `teaser`? — tek cümlelik merak köprüsü; maddenin metninin sonuna eklenir
    (ayrı segment değil). Seslendirmede `#4` yerine "number four" yaz.
  - `source` — bilginin kaynağı, `http(s)` URL.
  - `image`? — görsel arama metni ya da sayfa URL'si.
- **`midroll_prompt`?** — `after_rank` numaralı maddeden sonra okunan yorum çağrısı;
  o maddenin metnine (teaser'dan önce) eklenir.
- **`intro_image`?** — intro için görsel arama metni / URL.
- **`build`?** — yalnızca `"external"`: video pipeline dışında render edilir;
  Cloud build bu bölümü atlar, yükleme `schedule upload-file` ile (docs/PUBLISH.md).

Doğrulama kuralları (`omnifacts.episode.load_episode`, hata durumunda
`EpisodeError` — mesajda alan ve dil yazar, ör. `items[3].headline.es: too long`):

- Her yerelleştirilmiş alanda `en` zorunlu (`REQUIRED_LANGS`); `es`, `pt`, `tr`
  isteğe bağlı ama varsa boş olamaz; bilinmeyen dil anahtarı kabul edilmez.
- Seslendirilen tüm alanlar (`hook`, `intro`, madde `text`/`teaser`,
  `midroll_prompt.text`, `outro`) aynı dil kümesine sahip olmalı
  (`Episode.narration_langs`); `headline`'da bu dillerin hepsi bulunmalı, fazlası
  (bölüm etiketlerinin çevirisi için) serbest.
- Bilinmeyen üst düzey alan veya madde alanı kabul edilmez.
- Başlık ve açıklamada `<` ve `>` kullanılamaz (YouTube kuralı).

Seslendirme sırası (`Episode.segments()`): [`hook`], `intro`, `item10` … `item01`,
`outro` — 12 ya da 13 segment. Teaser ve midroll ayrı segment değildir.
