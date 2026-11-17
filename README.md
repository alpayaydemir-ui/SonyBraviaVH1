# OmniFacts

**OmniFacts** (@OmniFacts_1907) YouTube kanalı için video üretim hattı —
*"Fascinating facts you didn't know!"*

Her bölüm İngilizce bir **"Did you know? / Top 10 facts"** videosudur. Seslendirme
dört dilde [edge-tts](https://github.com/rany2/edge-tts) ile üretilir:

| Kod | Dil |
|-----|-----|
| `en` | İngilizce (ana dil) |
| `es` | İspanyolca (Latin Amerika) |
| `pt` | Portekizce (Brezilya) |
| `tr` | Türkçe |

Çıktı: tek bir 1920×1080 video + aynı uzunlukta 4 ses parçası. Ek ses parçaları
YouTube Studio'dan elle yüklenir.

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
.venv/bin/python -m omnifacts build episodes/ep001
```

> Not: Komut satırı arayüzü (`omnifacts/__main__.py`, `cli.py`) henüz yok; P4
> paketiyle gelecek.

## Klasör yapısı

```
pyproject.toml
src/omnifacts/
    __init__.py
    episode.py      # episode.json şeması, yükleme ve doğrulama (P1)
    tts.py          # edge-tts ile 4 dilde seslendirme (P2)
    visuals.py      # kart ve görsel üretimi (P3)
    render.py       # ffmpeg ile video/ses birleştirme (P3)
    cli.py          # `python -m omnifacts ...` (P4)
    metadata.py     # YouTube başlık/açıklama/etiket çıktıları (P4)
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
  "id": "ep001",
  "topic": "10 Mind-Blowing Ocean Facts",
  "title":       {"en": "...", "es": "...", "pt": "...", "tr": "..."},
  "description": {"en": "...", "es": "...", "pt": "...", "tr": "..."},
  "tags":        {"en": ["..."], "es": ["..."], "pt": ["..."], "tr": ["..."]},
  "intro":       {"en": "...", "es": "...", "pt": "...", "tr": "..."},
  "items": [
    {
      "rank": 10,
      "headline": {"en": "...", "es": "...", "pt": "...", "tr": "..."},
      "text":     {"en": "...", "es": "...", "pt": "...", "tr": "..."},
      "source": "https://..."
    }
  ],
  "outro":       {"en": "...", "es": "...", "pt": "...", "tr": "..."}
}
```

Alanlar:

- **`title`** — YouTube başlığı, her dilde ≤ 100 karakter.
- **`description`** — YouTube açıklaması, her dilde ≤ 5000 karakter.
- **`tags`** — dil başına boş olmayan etiket listesi; toplam ≤ 500 karakter
  (YouTube sınırı).
- **`intro` / `outro`** — açılış ve kapanış seslendirme metni.
- **`items`** — tam olarak 10 madde; `rank` 1..10 arası ve tekrarsız. Sıra
  dosyada önemli değil, yüklenince 10 → 1 sıralanır.
  - `headline` — kartta görünen kısa başlık, ≤ 60 karakter.
  - `text` — seslendirilen metin (EN için ~40–60 kelime ≈ 15–25 sn).
  - `source` — bilginin kaynağı, `http(s)` URL.

Doğrulama kuralları (`omnifacts.episode.load_episode`, hata durumunda
`EpisodeError` — mesajda alan ve dil yazar, ör. `items[3].headline.es: too long`):

- Her yerelleştirilmiş alanda `en`, `es`, `pt`, `tr` anahtarlarının hepsi olmalı
  ve boş olmamalı; bilinmeyen dil anahtarı kabul edilmez.
- Bilinmeyen üst düzey alan veya madde alanı kabul edilmez.
- Başlık ve açıklamada `<` ve `>` kullanılamaz (YouTube kuralı).

Seslendirme sırası (`Episode.segments()`): `intro`, `item10` … `item01`, `outro`
— toplam 12 segment.
