# Kodla video araçları taraması (17.12.2026)

Amaç: KeyfiZar ve OmniFacts short'ları birbirinin kopyası gibi görünüyordu (iki kanal da aynı Lemo stillerini ve
benzer "90'lar dergi testi" fikrini kullanıyordu). Lemo-Opuscar'a ek, ücretsiz ve kodla çalışan araç arandı.

| Araç | Lisans | Durum | Karar |
|---|---|---|---|
| lemomo-ai/lemo-opuscar | kod MIT, STYLE.md CC BY-NC | 99 stil, 15 kategori (12.11.2026) | Kullanılıyor; kategoriler kanallara bölündü |
| ManimCommunity/manim 0.22.1 | MIT | Eki. 2026 sürümü; bu ortamda denendi (3 sn dikey ≈ 2,5 sn) | **OmniFacts** motoru (`tools/manim/`) |
| redotvideo/revideo 0.11.0 | MIT | Tem. 2026 sürümü; denendi (12 sn ≈ 6 sn); PostHog telemetrisi `DISABLE_TELEMETRY=true` ile kapanır | **KeyfiZar** anket şablonu (stil 112) |
| motion-canvas/motion-canvas 3.17.2 | MIT | Şub. 2025'ten beri sürüm yok | Alınmadı (Revideo onun bakımı süren çatalı) |
| digitalsamba/claude-code-video-toolkit | MIT | Remotion + bulut GPU (Modal/RunPod) | Alınmadı: GPU kullanıma göre faturalı, onay ister |
| calesthio/OpenMontage | AGPL-3.0 | Remotion; ElevenLabs/OpenAI anahtarlarıyla daha çok araç | Alınmadı: AGPL + ücretli anahtarlar |
| Vincentwei1021/video-shotcraft | Apache-2.0 | Remotion tabanlı, 150 "shot recipe" | Alınmadı: Remotion lisansı (bireye ücretsiz, şirkete ücretli); fikir kaynağı olabilir |

Kaynaklar: depoların README/LICENSE dosyaları (raw.githubusercontent.com), npm ve PyPI sürüm kayıtları.
