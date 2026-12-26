# CLAUDE.md — OmniFacts (alpayaydemir-ui/SonyBraviaVH1)

İngilizce "Top 10 / Did you know?" kanalı. Bölüm yazımı: `.claude/skills/omnifacts-episodes/SKILL.md`.
Bulut üretimi: `docs/CLOUD.md`; yayın kuyruğu: `docs/PUBLISH.md`; genel: `README.md`. **Güncel durum ve açık işler: `docs/DURUM.md` (önce bunu oku).**
Konuk öykü / hikâye videosu (EN + KeyfiZar TR, stok klip, kararlar, tuzaklar): `docs/STORY_VIDEO.md` — önce onu oku.
Kullanıcıyla yazışma **Türkçe**; videolar ve `episode.json` İngilizce.

## İlke: tasarruf ≠ kalite kaybı
Önce **bedavaya** çıkan doğrulamayı yap. Pahalı adıma (GPU, web taraması, alt oturum) yalnızca
ucuz kontroller geçtikten sonra geç. Aşağıdaki **kalite tabanı hiçbir tasarruf için kısılmaz.**

### Kalite tabanı (asla atlanmaz)
- Her bilgi web'de doğrulanır ve kaynaklı yazılır. Emin olunmayan iddia ya çıkarılır ya da "efsane / rivayet" diye etiketlenir.
- Görseller yalnızca lisans filtresinden geçen kaynaklardan gelir (NASA/NOAA/Wikimedia, README "Görseller ve lisans politikası").
- Push'tan önce `python -m omnifacts check` geçer. Kod değiştiyse `.venv/bin/pytest` de tam geçer.
- Hassas konularda (din, etnik köken, trajedi) içerik gözden geçirilir.
- Sır/anahtar asla yazdırılmaz.

## 1. Bağlam (token) tasarrufu
- Bu dosyayı kısa tut: her turda yüklenir. Ayrıntı burada değil, bağlantı verilen belgede durur.
- Büyük dosyayı baştan sona okuma. Önce `Grep` ile ya da başlıkla bul, sonra `offset`/`limit` ile ilgili kısmı oku (README ~300, CLOUD/PUBLISH ~250 satır).
- Eski bölümleri tek tek açma.
  - Konu tekrarını `episodes/*/episode.json` içinde `title` alanını grep'leyerek kontrol et.
  - Biçim için **tek** örnek bölüm yeter (en yenisi).
- `research/` notlarından yalnızca ilgili/son tarihli olanı oku. Yeni araştırma da oraya yazılır ki bir dahaki sefere tekrar aranmasın.
- Komut çıktısını kırp (`| tail -40`, `-q`, `--tb=short`). Uzun Actions logunda yalnızca hatalı adımı oku.
- Testler: önce ilgili dosya (`pytest tests/test_x.py -q`), commit'ten önce bir kez tam set.

## 2. Araştırma tasarrufu
- WebSearch `standard` ile başlar. Sonuç zayıf, konu dışı ya da eskiyse `extended` kullanılır.
- Bağımsız aramalar tek turda paralel gönderilir.
- WebFetch yalnızca kaynak olarak yazılacak sayfa için yapılır. Aynı URL 15 dk önbellekte durur, tekrar çekme.
- Konu seçerken önce mevcut notlar ve trend aracı (`python -m omnifacts trends`), sonra web.

## 3. Alt oturum / model tasarrufu
- İş tek oturumda bitiyorsa alt oturum açma.
  - Açılırsa görev **tek mesajda, kendi başına anlaşılır** verilir: dosya yolları, kabul ölçütü, "Türkçe özet" isteği.
  - Konuşma bağlamı kopyalanmaz.
- Hız sınırı ya da yarıda kalma olursa yeni ajan başlatılmaz; aynı ajan `SendMessage` ile sürdürülür.
- Geniş dosya taraması gerekiyorsa `Explore`, düz iş için ana oturum.
- Haftalık rutin Sonnet ile çalışır (Alpay kararı). Model yalnızca Alpay isterse değişir.

## 4. Bulut (Modal GPU) ve Actions tasarrufu
- Yerelde tam build/render döngüsü yapılmaz; üretim bulutta. Elle parti için önce `python -m omnifacts.cloud build ... --dry-run` (bedava, maliyet tahmini).
- `episodes/**` değişen her push `cloud-build.yml`'ı tetikler:
  - Bir partideki bölümler **tek commit / tek push** ile gönderilir.
  - Yazım düzeltmeleri push'tan önce toplanır.
  - Belge/kod değişikliği ayrı commit'lenebilir; `episodes/` dışını değiştiren push build tetiklemez.
- Build edilmiş bölümün `episode.json`'ını değiştirmek yeniden build demektir.
  - Anlatım metni değişmezse ses parmak izi tutar, GPU açılmaz (≈0,05 $).
  - Metin değişirse yalnızca eksik satırlar sentezlenir.
  - Yine de yayınlanmış ya da zamanlanmış bölüme dokunmadan önce gerçekten gerekli mi diye bak.
- Ön kontrol (`preflight`, ≈0,05 $) kapatılmaz: bozuk bir partide tüm GPU'ları yakmayı önler.
- Takılan iş varsa `modal app stop omnifacts`. Modal hesabında bütçe sınırı açık kalır.
- Dış üretimli video (ör. Lemo stili) `"build": "external"` + `upload-file` yoluyla gider. Modal'a hiç uğramaz (`docs/PUBLISH.md`).

## 4b. Lemo-Opuscar stilleri (Alpay kararı 04.12.2026)
Kaynak: https://lemomo-ai.github.io/lemo-opuscar/ (github.com/lemomo-ai/lemo-opuscar). Kodla çalışan ücretsiz film stilleri; KeyfiZar'daki gibi **gerektiğinde** OmniFacts'te de kullanılır.
- **Ne zaman:** özel ya da öne çıkan içerik (mevsimlik, seri açılışı, tek konulu hikâye) ve short'larda görsel çeşitlilik. Her videoda değil; haftalık otomatik rutin klasik hattı kullanır.
- **Nasıl:** oturumda bir kez `git clone --depth 1` ile /tmp'ye indir, `npm install`. Video `"build": "external"` + `upload-file` yoluyla gider. Ses (Chatterbox anlatıcı), filigran, bitiş kartı ve yükleme bizim düzenimizle; Opuscar'ın kendi sesi kullanılmaz.
- **Lisans:** ürettiğimiz filmler bizim (ticari dahil). Kod MIT; `STYLE.md`/docs CC BY-NC → okunup uygulanır, **depoya kopyalanmaz**.
- **Yasak:** ✦ işaretli 3 ücretli stil (Manga Panels, Text Flash Cuts, Comic History) onaysız kullanılmaz.
- **Takip:** kullanılan stil (Lemo no + ad) `episode.json` açıklamasına değil, `research/` notuna ve commit mesajına yazılır. Aynı stil art arda iki videoda kullanılmaz. Şimdiye kadar: 62 Sci-Fi Sitcom Toon (ep020).
- **Kanal ayrımı (Alpay kararı 17.12.2026):** iki kanalın short'ları birbirinin kopyası gibi görünüyordu. Lemo kategorileri bölündü. Numaralar Lemo sırasıdır (KeyfiZar `stiller.md` no = Lemo no + 8).
  - **OmniFacts:** Graphic & Type, Line Diagrams, Games, Screens & Interfaces, Light & Lines, 3D & Miniature, Instruments & Evidence, Data & Maps = **Lemo 36–51, 58–61, 67–99**.
  - **KeyfiZar'ın (burada kullanılmaz):** Edit & Documentary, Painting, Sketch & Board, Traditional Crafts, Print, Cartoons, Film & Tape = Lemo 1–35, 52–57, 62–66. Yalnız Alpay açıkça isterse.
  - Konu ayrımı: OmniFacts küresel/İngilizce (internet, bilim, ABD/dünya karşılaştırması); Türkiye'ye özgü konu ve görünüm (optik form, Türk deyimi) KeyfiZar'ındır.
- **Manim (17.12.2026):** ManimCE (MIT) bilim/karşılaştırma/veri short'ları için OmniFacts'in ikinci kodla film motoru. Şablon ve kurulum: `tools/manim/README.md`. LaTeX kurulmaz; sayılar `Text` ile yazılır.
- Ortam: `fonts.gstatic.com` kapalıysa yazı tipleri raw.githubusercontent.com'dan; tarayıcı /opt/pw-browsers.

## 4c. Kanallar arası skill paylaşımı (Alpay kararı 04.12.2026)
KeyfiZar için kullandığımız skill ve araçlar OmniFacts'te, OmniFacts'inkiler KeyfiZar'da **her zaman, ayrıca onay sormadan** kullanılabilir. İstisna: Lemo stil kategorileri ve görünüm şablonları kanala aittir (4b kanal ayrımı; KeyfiZar'ın optik form anket şablonu burada kullanılmaz, OmniFacts'in mag90 dergi görünümü KeyfiZar'da kullanılmaz).
- **KeyfiZar tarafı:** özel `keyfizar-cell/icerik-uretim` deposunun `.claude/skills/` klasöründe (24.12.2026'da borsa deposundan ayrıldı; `bist-tarama` artık yalnız borsa):
  - `cinematic-film` ve betikleri: `kalite_kontrol.py`, `ses_duzen.py`, `render.py`, `marka.py`;
  - `hyperframes*`, `media-use`;
  - `keyfizar-haftalik` reçetesi.
  
  Oturumda yoksa `add_repo` (read) ile eklenip salt okunur klonlanır; dosyalar bu depoya kopyalanmaz, lisans/KAYNAK notları geçerli. Tek istisna `tools/xtts/ses_duzen.py`: Actions özel depoya erişemez.
- **OmniFacts tarafı:** `omnifacts-episodes` (kaynak doğrulama yöntemi), `src/omnifacts` (Chatterbox, müzik/SFX, Shorts hattı, upload-file), Lemo-Opuscar (4b).
- **Kanala özgü kalanlar (paylaşılmaz):**
  - dil (OmniFacts İngilizce, KeyfiZar Türkçe);
  - ses (OmniFacts Chatterbox anlatıcısı, KeyfiZar XTTS + BelgeselSesi.wav);
  - marka katmanları ve kanal adı yazımı;
  - yükleme hattı ve depo;
  - KeyfiZar'ın numaralı stil seçme kuralı (`stiller.md`).
- Ücretli araç onayı, kalite tabanı ve "depoya kopyalama yok" lisans kuralları iki kanalda da aynen geçerli.

## 4e. Araç işaret listesi (Alpay kararı 26.12.2026, bütün sohbetlerde ve yeni başlıklarda geçerli)
Bakılan bütün araçlar tek yerde işaretlidir: özel `keyfizar-cell/icerik-uretim` deposunda `arac_kutuphanesi.md` Bölüm 0 (oturumda yoksa `add_repo` read ile eklenir). ✅ kullanılıyor · 🟢 içeriğe uyunca **ayrıca sorulmadan** denenip kullanılır (ücretsiz, anahtarsız, lisansı uygun; kodu önce okunur) · 💰 "onaylıyorum" bekler · ❌ yeniden önerilmez. Yeni bakılan araç aynı gün oraya işaretlenir.
Bu kanala en uygun 🟢'ler: `petergpt/cpp-3d-styles` (film gibi 3B ışık, MIT), `artemnovitckii/claude-animation-skills` içinden yalnız `/breakdown`, `/map-route`, `/graph` (MIT), `three.quarks` (ateş, duman), `matter.js` (yığılan nesneler).

## 4d. Görsel çeşitlilik (24.12.2026)
Her yeni short'tan önce `research/gorsel-cesitlilik-2026-12-24.md` okunur: kadraj ≤3 sn'de bir değişir (yazı değişimi sayılmaz), ilk 1,5 sn'de olay görünür. Çok çekimli görüntü motoru `tools/sahne/` (`README.md`); yayından önce `python3 tools/sahne/kadraj_say.py video.mp4`.
Olay ve nesne içeren konularda (tuhaf yasa, "gerçekten oldu mu?", icat) hareketli grafik şablonu `tools/hareket/` (Alpay onayı 25.12.2026; partide en çok 2, deneme planı README'de).

## 5. Disk ve artıklar
- `out/` gitignore'da. Yüklenen videonun yerel kopyası, önizlemeler ve geçici klonlar (ör. `/tmp/opuscar-src`) iş bitince silinir.
- Lemo-Opuscar dosyaları depoya kopyalanmaz (STYLE.md CC BY-NC).
- Yeni paket ya da ücretli servis Alpay'ın onayı olmadan eklenmez. Ücretsiz yol varsa o seçilir.

## 6. Bitiş
Her aşama 5 satırlık Türkçe özetle biter: ne yapıldı, ne push'landı, maliyet (varsa $), kalan risk, sonraki adım.
