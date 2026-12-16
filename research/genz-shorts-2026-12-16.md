# Gen Z Shorts series: "Only Real Ones Know" (16.12.2026)

Target: Gen Z / Gen Alpha (13–24). 95% of channel views come from Shorts. Series ep130–ep143, playlist
"Only Real Ones Know: Gen Z Quiz & Internet Facts". `"build": "external"`; video on `media/epNNN`.

## Trend research (dates and sources)
- **"2026 is the new 2016" nostalgia** took off in early January 2026 (Know Your Meme dates the phrase to Dec 2025).
  Snapchat said "2016" lens searches rose 613% year on year (via NBC).
  - https://www.fastcompany.com/91476290/2026-is-the-new-2016-trend-meaning-why-tiktok
  - https://knowyourmeme.com/memes/2016-trend-2026-is-the-new-2016
  - https://www.goodmorningamerica.com/living/story/2026-2016-social-media-users-turn-back-clock-129277952 (16.01.2026)
  - https://www.thefader.com/2026/01/16/2016-trend-nostalgia-missing-trump (pushback, 16.01.2026)
  - Use: ep140 "2016 quiz". Then-vs-now framing works.
- **"Millennial vs Gen Z" marketing meme**, late April to May 2026 (Baskin-Robbins 01.05, Petco 04.05).
  - https://knowyourmeme.com/memes/millennial-vs-gen-z-marketing
  - https://interaksyon.philstar.com/trends-spotlights/2026/05/08/313126/millennial-genz-marketing-trend-local-brands-entities/
  - https://www.ypulse.com/newsfeed/2026/05/07/brands-are-joking-about-the-difference-between-gen-z-and-millennial-social-media-managers/
  - Use: only with real data (study or survey). No stereotypes.
- **Participatory formats** (score yourself, "team A or team B", "comment your verdict") fit the YouTube Culture & Trends
  findings on Gen Z participation. Every episode ends with a binary or score question as comment bait.

## Episodes, Lemo-Opuscar styles, main sources
No style appears in two consecutive videos. None of these 5 styles appears in earlier Lemo notes.
Style numbers follow the current `style.json` numbering. No ✦ paid style was used.

| Ep | Title | Lemo style | item.source |
|---|---|---|---|
| ep130 | Internet history quiz | 61 Rhythm Game Show | smithsonianmag (first SMS) + stanford.edu, moma.org, time.com |
| ep131 | Rizz | 52 1930s Rubber Hose Cartoon | corp.oup.com Word of the Year 2023 |
| ep132 | Bluetooth / Harald | 69 Sci-fi Hologram HUD | smithsonianmag + bluetooth.com |
| ep133 | GIF or JIF | 62 CRT ASCII Terminal | merriam-webster wordplay |
| ep134 | Save icon = floppy | 58 16-bit Pixel RPG | cs.stanford.edu |
| ep135 | Game history quiz | 61 Rhythm Game Show | scientificamerican (Tetris) + smithsonianmag, si.edu, Guinness |
| ep136 | Meme (Dawkins 1976) | 52 1930s Rubber Hose Cartoon | merriam-webster wordplay |
| ep137 | GPS and relativity | 69 Sci-fi Hologram HUD | astronomy.ohio-state.edu (7/45/38 µs per day) |
| ep138 | Period in texts | 62 CRT ASCII Terminal | discovere.binghamton.edu + NPR |
| ep139 | Apollo computer vs phone | 58 16-bit Pixel RPG | nasa.gov history (AGC) |
| ep140 | 2016 quiz | 61 Rhythm Game Show | science.nasa.gov Juno + LIGO, IUPAC, pokemongo.com |
| ep141 | OK (1839) | 52 1930s Rubber Hose Cartoon | smithsonianmag + merriam-webster |
| ep142 | Hot dog sandwich | 62 CRT ASCII Terminal | merriam-webster wordplay + dictionary |
| ep143 | Hello vs ahoy | 69 Sci-fi Hologram HUD | wordorigins.org + hagley.org |

Verification notes:
- ep137: the Ohio State slide says "sec", but the context shows microseconds.
  11 km = c × 38 µs, calculated by us.
- ep138: the study is small (126 students); the researcher called it "very modest". This caveat is said in the narration.
- ep142: the Sausage Council's exact words ("category unto its own") come from secondary coverage.
  The video paraphrases them instead of quoting them.
- ep143: Edison's letter is dated 15.08.1877. "Hello" was in print by 1826 (Norwich Courier).
  The video says Edison popularized the word, not that he invented it.
- ep141: the scene's newspaper label avoids "Herald", because the Boston Herald was founded in 1846.
- ep139: memory figures are rounded (2K words erasable ≈ 4 KB, 36K words fixed ≈ 72 KB).
  The "2 million ×" figure compares 8 GB with 4 KB.

## Production
Our own pipeline:
- local Chatterbox narrator (preset N), with every line checked by faster-whisper;
- numpy music and foley mixed to -14 LUFS / TP -2;
- Lemo renderer `video.mjs` at 1080x1920, 30 fps;
- `qc.py`.

The quiz timeline adds a 1.25 s countdown before each answer (3 ticks and a "correct" chime).

## 20 further ideas (ranked by expected reach)
1. "Only 1% get 5/5: emoji meanings quiz" (Unicode / Emojipedia data, MoMA set)
2. "Why is it called 'Wi-Fi'? It means nothing" (Wi-Fi Alliance naming story)
3. "Skull emoji vs crying laughing: what the data says" (Unicode / Emojipedia frequency data; real data only)
4. "Your phone's camera sees infrared: try the remote test" (NASA / physics source)
5. "Slang origin: 'no cap'" (Merriam-Webster / OED)
6. "Minecraft quiz: only real ones get 5/5" (official Mojang facts)
7. "Why the QWERTY keyboard is weird" (Smithsonian)
8. "2016 vs 2026: phone specs then and now" (official spec sheets)
9. "Slang origin: 'slay'" (Merriam-Webster; check for sensitive history)
10. "Why the @ sign is called 'at'" (Smithsonian / MoMA acquired @)
11. "Space quiz: only 1% get 5/5" (NASA)
12. "The word 'emoji' isn't from 'emotion'" (Merriam-Webster)
13. "Why your phone battery hates the cold" (DOE / battery university .edu)
14. "Slang origin: 'GOAT'" (Merriam-Webster)
15. "First tweet, first Instagram post, first TikTok: quiz" (company archives, Smithsonian)
16. "Why 'brain rot' was Oxford's Word of the Year 2024" (corp.oup.com)
17. "Touchscreens can't feel gloves: here's why" (physics .edu)
18. "Gen Z vs Millennials: who texts more?" (Pew Research data only)
19. "Why is it called a 'bug' in code?" (Smithsonian, Grace Hopper logbook; label the myth)
20. "Is cereal a soup? The dictionary test" (Merriam-Webster definitions; debate format like ep142)
