# Writing guide: voice, retention, structure

## Voice (written for the ear)

- Warm documentary narrator, talking to one person ("you").
- Short sentences. 8–14 words on average; a 2–4 word punch line now and then
  ("No horns." "Ten minutes of falling.").
- Contractions (it's, you'd, don't). No parentheses, no footnotes, no "e.g.".
- Numbers the way people say them; give one unit and, if helpful, a familiar
  comparison ("about 30 centimeters. That's almost a foot long."). Write a
  comparison only if it is either on the source page or simple arithmetic on
  numbers that are.
- Spell names so the TTS reads them well; avoid symbols inside narration
  (write "percent", "degrees Celsius", "minus 93").
- No hedging filler ("scientists say that maybe…") unless the source itself is uncertain;
  then say so plainly ("may", "evidence suggests").

## Retention rules (checked by `omnifacts check`)

| Part | Rule |
|---|---|
| Hook | ≤ 25 words (hard limit 30), first 8 s: two strongest facts + a tease of #1 |
| Intro | ≤ 28 words (≈10 s). Pattern: "This is OmniFacts, where every fact is backed by real science. Today: ten … Number ten." Never "Welcome". |
| Items | exactly 10, rank 10 → 1, 60–137 words each, build to the best fact at #1 |
| Teaser | one sentence at the end of #10…#2 that bridges to the next item without spoiling it |
| Midroll | after #5: one comment question ("Which one … so far? Tell me in the comments.") |
| Outro | ≤ 50 words (≈20 s, end screen): recap #1, subscribe, "And don't go anywhere, watch this next." |
| Total | 5–10 min at 150 words/min (≈ 750–1,500 words); over 10 min fails `check` |
| Headline | ≤ 45 characters, a claim, not a label ("Io Has Hundreds of Erupting Volcanoes") |
| Title | ≤ 70 chars, number + strong adjective + topic; es/pt translations |
| Visual change | every 6–10 s: the renderer cycles 4 images per item, so give a specific `image` hint (URL or ≥ 3 words, scientific name for living things) |

## Item recipe (≈ 70–80 words)

1. Opening hook line (question, scene, or surprising claim).
2. The fact with its key number, named source organisation if it adds trust.
3. One or two supporting details from the same page.
4. A closing punch line.
5. Teaser (separate field) to the next item.

## Image hints

See "Image hints: the rule" in `SKILL.md` (URL > scientific name + common name
+ context, 3–5 words, never one or two words) and sample them with
`scripts/preview_images.py`. Never use copyrighted media: the fetcher only
accepts NASA, NOAA and Commons files with PD / CC0 / CC BY / CC BY-SA licences.

## Description template (en; es/pt translated the same way)

```
<2–3 short teaser sentences>. Here are 10 <topic>, backed by <sources>.

👇 <comment question>

📚 Sources:
10. <url>
…
1. <url>

🔔 Subscribe for a new countdown of facts you didn't know: https://www.youtube.com/@OmniFacts_1907?sub_confirmation=1

#Tag1 #Tag2 #OmniFacts
```
No `<` or `>` characters (YouTube rejects them).
