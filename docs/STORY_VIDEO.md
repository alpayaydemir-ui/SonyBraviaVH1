# Hikâye videosu reçetesi (konuk öykü → OmniFacts EN + KeyfiZar TR)

Örnekler (Bülent Ersin, izinli): ep028/ep029 + KeyfiZar 049 "Geceleri Uyurken" (05.12.2026);
ep068/ep069 + KeyfiZar 061/060 "Darağacı" (16.12.2026, `tools/story/ep068.json`). Baştan keşif yapma, buradan devam et.

## Alpay'ın kararları (tekrar sorma)
- **Görüntü:** kodla çizim YOK (sulu boya, ışık kutusu, çift pozlama ve Wikimedia fotoğrafı + Ken Burns
  denendi, "yapay" bulundu). Hikâyeyi sahne sahne betimleyen **gerçek stok video**: Pixabay
  (README'de onaylı istisna). Metinle birebir örtüşmeli (yanlış klip = izleyici fark ediyor; ör. "ayak
  parmağındaki yüzük" sahnesine gelin elleri konmuştu).
- **Ücretli AI video yok** (Veo/Seedance teklif edildi, "ücretsiz kalsın").
- **EN ses:** Edge `en-US-BrianMultilingualNeural@0.92` (Chatterbox klonu Türk aksanlı bulundu; S1–S3
  hikâye ayarları da beğenilmedi). Edge resmî API değil: kalıcı kanal sesi olacaksa ayrıca konuş.
- **TR ses:** KeyfiZar standardı XTTS + BelgeselSesi (Modal `/voice/narrator_ref.wav`).
- **Metin:** yazarın metni kelimesi kelimesine; yalnız eksik Türkçe harfler düzeltilir. TTS için ayrı
  `say` alanı (sayılar yazıyla, okunuşu netleştiren virgüller); ekrandaki `text` değişmez.
- **Çerçeve:** öykü kurgu olarak sunulur; ardından kaynaklı "Could this really happen?" kapanışı
  (`"format": "story"`). Ciddi/yas içeriğinde KeyfiZar: yalnız filigran, sesli marka ve imza yok.
- **Terapi notu sahnesi:** öykü sonrası karartma + 3 sn sessizlik, insansız görsel (eski mektup),
  sabit ve dengeli satırlar, okundukça satır satır. (Yazan-kadın klibi + zıplayan yazı "saçma" bulundu.)
- Short teaser finali açık etmez; uzun videodan 2 saat sonra. Uzun video öykünün tamamı.
- **Yazar:** adı ve izni her açıklamada ("© Bülent Ersin, izinle").
- **Hassas dil (Darağacı):** hafif yumuşatma: "zenciler" → "siyahlar" / "Black people"; işkence metinde kalır,
  görüntüde asla gösterilmez. İnsanlar yüzsüz/uzaktan.
- **Görüntü karışımı:** Pixabay + Wan 2.2 AI sahneleri (Modal, onaylı). Karakterler her istemde aynı tanımla
  (kıyafet, yaş, ışık) → karakter bütünlüğü. Sahneler öykünün o anını göstermeli.
- **Müzik:** öykü bölümlerine göre yazılmış film müziği (ACE-Step); tek döngü fon müziği değil. TR seviyesi EN'den +2 dB.
- **Onay akışı:** önce düşük çözünürlüklü önizleme → Alpay "yükle" der → yükleme. Geçici dallar otomatik silinir (yetki var).

## Denendi, kullanılmayacak
- **Geri oynatma (boomerang)** ve aynı klibi döngüyle tekrar etmek: "insanlar geri gidiyor", tekrar geçişi belli.
  Klip yetmiyorsa AI devam klibi (I2V) ya da ikinci klip.
- **Aşırı ağır çekim:** AI > 1,5×, stok > 1,6× doğal görünmüyor.
- Kodla çizim / Ken Burns fotoğraf, ücretli AI video (Veo, Seedance), Chatterbox klonu EN öykü sesi (yukarıda).
- Yazan-kadın klibi + zıplayan yazı not sahnesinde.

## Akış (komutlar)
1. `episodes/epNNN/episode.json` (`format: story`, `build: external`) + `narration.json`
   (`lines: [{id, text, say?}]`) → `python -m omnifacts check`.
2. **Ses**
   - EN: `voice-samples.yml` `per_line=true`, `voices=edge:en-US-BrianMultilingualNeural@0.92` → dal `voice/epNNN-edge`.
   - TR: `xtts-narrate.yml` (`only=`, `whisper=medium`, `branch=`) → `voice/kz-epNNN*`. UYARILAR'daki "duyulan:" metnine bak:
     rakam ("18" ↔ "on sekiz"), "bende/ben de" yanlış alarm; fazladan kelime gerçek hata → o cümlenin `say`'ini değiştirip yalnız onu yeniden üret.
3. **Klipler:** `episodes/epNNN/clips.json` (satır id → sorgular) → `stock-clips.yml mode=search [keys=]`
   (kapak resimleri, `clips/epNNN-search`) → temas kartına bakıp seç → `mode=fetch ids=…` (`clips/epNNN`).
   Gerçek dönem filmi gerekirse aynı iş akışında `provider=archive` (Internet Archive; `tools/arsiv/README.md`).
   Fotoğraf gerekirse `tools/story/find_photos.py` (Commons, depo lisans filtresi; 429'da yavaşla).
4. **Kurgu:** `tools/story/build_story[_tr].py` (zaman çizelgesi + sentez müzik miksi) →
   `tools/story/build_clips[_tr].py` (klipler + ASS katmanı; `picks.json`: anahtar → Pixabay id,
   `id@1.8` = klibe 1,8 sn'den başla, `photo:ad` = durağan görsel; `STORY_PHOTOS` klasörü).
   EN: 2 geçişli ~1700k (≤95 MB). TR: `icerik-uretim/araclar/bitir.py --imza 0` (marka.py aynı depoda).
   **Yeni (Darağacı, ep068):** tek yapılandırma dosyalı `tools/story/story.py` (`tools/story/ep068.json` örnek):
   `story.py timeline <cfg> long|short en|tr <ses_klasörü> <çıktı> src` → `story.py render <cfg> <mod> <dil> <çıktı> <klipler> <fontlar> <out.mp4>`.
   Seçim sözdizimi: Pixabay id, `id@sn`, `ai:anahtar` (`<klipler>/ai/anahtar.mp4`), `photo:ad`. Satır listesi dile göre (`{"en":[…],"tr":[…]}`) olabilir.
   Render anahtarları yapılandırmadan okur (timeline.json'dan değil); seçim değişince yalnız render yeter.
   **AI klip (Wan 2.2 TI2V-5B, Apache-2.0):** `wan-clips.yml` (`spec=tools/story/ai/epNNN.json`) → Modal H100, klip başı ~190 sn ≈ 0,21 $
   (1280x704 / 704x1280, 5 sn). Stil satırında "well exposed, clearly visible details" olmazsa sahneler çok karanlık çıkar. Yüzsüz insan.
   **Önce `story.py plan <cfg>`** (bedava): her çekimin klip kapasitesini sayar; `SHORT` = klip satıra yetmiyor.
   Geri oynatma (boomerang) yok; ağır çekim sınırı AI 1,5×, stok 1,6× (1,15× üstü minterpolate).
   Kısa AI klibi uzatmak: son kare (`-sseof -0.3`) → `clips/epNNN-frames` dalı → spec'te `"init":"frames/…jpg"` +
   `wan-clips.yml frames=<dal>` (I2V devamı, ~0,21 $/klip) → iki klibi `trim=start_frame=1` ile birleştir (`anahtar_x`, 10 sn).
   Yarıda kalan Wan işi yeniden çalıştırılınca bitmiş klipler volume'dan GPU'suz gelir (`fetch_saved`).
   **Film müziği (ACE-Step 3.5B, Apache-2.0):** `wan-clips.yml script=music spec=tools/story/ai/epNNN_music.json` → Modal L40S,
   22 parça ≈ 0,19 $. Yapılandırmada `score` bloğu: `[satır_id, dosya.flac, kazanç_dB]`, `music_db` / `music_db_tr`
   (TR'de anlatım daha az duraklı → +2 dB). Bölüm başı 2 tohum üret, zarf/spektrograma bakıp seç.
5. **QC:** loudness −14, `blackdetect` (bilinçli karartmalar: morg sonrası ve not öncesi), not sahnesine bir kare.
6. **Yayın**
   - EN: `media/epNNN` dalı + `daily-publish.yml upload-file at=…`.
     Düzeltme: `hold` → `upload-file replace=true`; eski video gizli kalır, Studio'dan elle silinir.
   - TR: `icerik-uretim/videolar/NNN-ad/` (`video.mp4`, `meta.json`, `kapak.jpg`) + `stiller.md` satırı → tek push.
7. **Temizlik:** `cleanup-branches.yml` yüklenen bölümün `media/voice/clips` dallarını siler; `voice/kz-*` için `branches=` ile.

## Tuzaklar (yeniden yaşama)
- **Oturum sınırları:** bu oturum dal silemez (403) → Actions iş akışı. Actions artifact'leri inemez (blob host kapalı) → çıktıyı geçici dala push'la.
- **Runner belleği:** GitHub runner 8 GB. XTTS + Whisper birlikte bunu tüketir → satır başına ayrı süreç + `MALLOC_ARENA_MAX=2` (12 paralel parça).
- **Klip seçimi:** kendi sonunda kararan klip (göz) döngüde karanlık boşluk yapar → uzun satırı iki klibe böl.
  Dikey kırpmada kenardaki konu kaybolur (mum).
- **Ağ:** `SonyBraviaVH1` bulut ortamında açık hostlar: www.nhs.uk, pmc.ncbi.nlm.nih.gov, ki.se, commons/upload/thumb.wikimedia.org.
  Pexels yeni anahtar vermiyor; Pixabay anahtarı depo sırrı `PIXABAY_API_KEY`.
- **Actions kotası** (Aralık 2026): özel depoda ücretsiz 2000 dk/ay, XTTS tek başına 1789 dk yedi → "recent account payments have failed". Çözüm: depo 12.12.2026'da **herkese açık** yapıldı (Actions sınırsız/ücretsiz). Sır/anahtar asla depoya yazılmaz; `pull_request_target` tetikleyicisi eklenmez. Yedek yol: TR XTTS'i yerelde çalıştır —
  python3.11 venv (torch PyPI'dan; download.pytorch.org kapalı), `BelgeselSesi.wav` Drive "İçerik Üretim"den,
  açık olması gereken hostlar: huggingface.co, cdn-lfs.hf.co, us.aws.cdn.hf.co (+ `HF_HUB_DISABLE_XET=1`). CPU'da satır başı 2–4 dk.
  Uzun satır çökerse cümle cümle böl (p4d_a/b/c) ve 0,75 sn araya koyup birleştir.
- **100 MB sınırı (EN):** `split -b 90M video.mp4 video.mp4.part-`; `daily-publish` parçaları birleştirir.
  TR uzun: `bitir.py` 85 MB'a sıkıştırır → girdiyi önce 720p + hafif `hqdn3d`'ye indir.
- **Modal harcama sınırı:** "workspace disabled" / "exceeded its spend limit" bakiye değil çalışma alanı sınırı → Alpay Modal'da yükseltir. Modal 1.7 Python 3.10 imajı kabul etmiyor (3.11).
- **İş akışı tetikleme:** `gh workflow run` GraphQL kapalı olduğu için çalışmaz → `gh api repos/…/actions/workflows/X.yml/dispatches -f ref=main -f 'inputs[k]=v'`.
  İki `upload-file` art arda tetiklenirse ikincisi iptal olur (concurrency) → birincisi bitince yeniden tetikle.
- **Sürümler:** XTTS: torch 2.5.1 + transformers 4.46.2 (daha yenisi import hatası) + `six`.
