# Araç radarı

**Ne için:** GitHub ve Hugging Face'te yeni ücretsiz araç adaylarını haftada bir listeler.

GitHub ve Hugging Face'te iki kanalın videolarına yarayabilecek ücretsiz araçları haftada bir tarar (Alpay isteği 25.12.2026).

- **Çalışma:** `.github/workflows/depo-radari.yml`, Çarşamba 21:41 UTC. Çıktı `research/depo_radari.json`; Perşembe "Haftalık araç taraması" görevi `hafta` listesini değerlendirir, en iyi 1–3 adayı önerir.
- **Betik:** `keyfizar-cell/bist-tarama` deposundaki `araclar/depo_radari.py` (kurallar dosyanın başında). Buraya kopyalanmaz, iş akışı oradan okur. Betik değişikliği o depoda yapılır.
- **Ayar:** `ayar.json`. Yeni konu `sorgular`'a, karar verilmiş araç `bilinen`'e yazılır. `docs/DURUM.md`'de adı geçen araç zaten listelenmez.
- Kod indirmez, çalıştırmaz. Her depo bir kez listelenir; kalanlar kuyrukta bekler.
- Uygunsuz içerik ve çatalı olmayan (yıldızı şişirilmiş) depolar elenir. Listeye girmek öneri değildir: lisans ve içerik okunmadan hiçbir şey kurulmaz.
