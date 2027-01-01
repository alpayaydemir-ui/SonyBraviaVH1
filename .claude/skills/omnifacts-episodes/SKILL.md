---
name: omnifacts-episodes
description: Write a batch of OmniFacts "Top 10 / Did you know?" episodes (episodes/epNNN/episode.json) with web-verified sources, pass `python -m omnifacts check`, then commit and push so the cloud workflow renders them. Use when asked to write, plan or refill the weekly OmniFacts episode batch, or "N new episodes".
---

**Kanal:** yalnız OmniFacts; kaynak doğrulama yöntemi (`references/sources.md`) hepsine açık

# OmniFacts episode batch

Goal: write N new episodes (default **2 = one week**: long videos go out Wed/Sun,
docs/PUBLISH.md; Shorts are cut from them automatically, `shorts/plan.json`) that pass
the checker, with every fact verified on the web. No paid tools. **Never invent
a source, a number or a quote.** If you can't verify a fact, drop it.

Read first: `episodes/ep003/episode.json` (reference episode),
`src/omnifacts/episode.py` (schema), `src/omnifacts/check.py` (rules),
`references/writing-guide.md` (voice, retention, template) and
`references/sources.md` (allowed sources and how to verify).

## 1. Pick topics (trend research + no repeats)

1. List what exists: `ls episodes/` and read every `topic` / `title.en`
   (`python -c "import json,glob;[print(p, json.load(open(p))['topic']) for p in sorted(glob.glob('episodes/*/episode.json'))]"`).
2. **Trend + seasonal calendar.** Look 1–3 weeks ahead (the batch publishes next week):
   - Seasonal hooks: Christmas / winter holidays (Dec), New Year (Dec 31–Jan 1),
     Super Bowl (early Feb), Valentine's Day (Feb 14), St. Patrick's Day (Mar 17),
     Easter, Earth Day (Apr 22), summer / heat, Halloween (Oct), Thanksgiving (US, Nov),
     plus real events: eclipses, meteor showers, launches, anniversaries.
     At most one seasonal episode per batch; it must be published **before** the date.
   - First the free tools and notes: `research/` (latest note only), then
     `python -m omnifacts trends "<theme>" --queries 4 --per-query 30 --out research/`
     for 3–5 candidate themes (yt-dlp, ~1 min each). Read "Top 30 by views",
     "Title patterns" and "title ideas". Only then the web (WebSearch, standard first).
   - Write the chosen calendar hook into the batch note in `research/`.
3. Choose N topics. Rules:
   - **Long-video pause (Alpay, 24.12.2026; `research/strateji.md` §3b):** the weekly batches of
     27.12, 03.01, 10.01 and 17.01 contain 4 shorts and no long episode. On 24.01.2027 report the
     remaining long queue and its views, ask Alpay, and write no long episode before the answer.
   - **Topic weight (Alpay, 24.12.2026; `research/strateji.md` §3b, wins over the block rule):** of
     each week's 4 shorts, 3 come from the priority block (S2 "really happened?", S11 weird laws,
     S1 animal idioms only) and 1 from the variety block. No new 90s, internet or Gen Z quiz batches.
   - **Series blocks (Alpay, 18.12.2026; `research/strateji.md` §3b):** every 10 videos
     are one series, the next 10 another; shorts and long videos are counted separately.
     Write this week's shorts (3 + 1) and long episodes from the **active blocks** in the
     §3b counter table; when a block reaches 10/10, move to the next series in its "Plan"
     column. Never two science blocks in a row; at least 2 of every 3 blocks are
     non-science (history, places, mysteries, inventions, money, everyday origins, mind
     tricks, idioms). Update the counter table in the same commit. At most 1 seasonal
     short per week outside the block (not counted). Long series must be photo-showable
     (rule below); shorts are code-drawn, so any series works.
   - No topic, title or fact (item headline) already used in `episodes/`.
     A new angle on an old theme is fine (ep001 ocean facts → ep003 deep-sea creatures).
   - **Titles and thumbnails must vary** (YouTube's July 2026 inauthentic /
     repetitive-content policy): no title pattern twice in a batch and never one of the
     last 6 published titles' patterns (`grep '"title"' publish/queue.json | tail -6`).
     Retire "10 X That Sound Fake (But Are Real/True)" — it is already used 4 times.
     Mix forms: a question ("Why Does Venus Spin Backwards?"), a superlative
     ("The Deepest Places Humans Have Ever Reached"), a story ("The Volcano That
     Cancelled Summer"), a number without "Top 10", a "vs." Don't start two titles of a
     batch with the same two words. Thumbnail text (style) should differ from the
     previous episode too: pick another style or another hero image.
   - **Pick only topics you can show.** The image fetcher drops photos of people,
     food, labs and interiors, so a topic whose pictures are naturally people
     (astronaut life, nutrition, diets, health experiments, inventors, sports)
     renders with no images and lands in `needs_review` (ep009 astronauts did).
     Every one of the 10 items needs a showable nature, space, landscape or
     living-creature picture (an animal, a planet, a volcano, a fossil, an
     artefact). For each candidate fact ask: "which outdoor/space/creature
     photo shows this?" No clear answer → swap the fact, or the topic.
4. Next id = highest `epNNN` + 1, zero-padded to 3 digits.

## 2. Research and verify every fact (WebSearch + WebFetch)

For each episode collect 10 facts (aim for 11–12 candidates, keep the best 10):
1. `WebSearch` with `allowed_domains` set to authoritative sites (see
   `references/sources.md`) to find the page.
2. **Open the page** (WebFetch, or `curl` + strip HTML) and find the sentence
   that states the fact and every number you'll narrate. Keep the quote in your notes.
3. If the page is blocked (403/CAPTCHA: ocean.si.edu, britannica.com, amnh.org,
   loc.gov, cell.com often are), do not cite it from memory or from a search
   snippet alone; find another allowed page that you can open, or drop the fact.
4. Every number, date, name and superlative in the narration must be on the
   cited page. Extra detail from a second verified page in the same episode is OK.
5. One item = one source URL (https, allow-listed domain, the specific page, not a homepage).

Write a short research note: `research/batch-YYYY-MM-DD.md` (topics, why, per
item: source + the supporting quote, ≤15 words).

## 3. Write each `episodes/epNNN/episode.json`

Follow `references/writing-guide.md`. Shape (see ep003 for a full example):
- `id`, `topic` (plain English, drives the visual style), `title` {en, es, pt}
  (en ≤ 70 chars), `description` {en, es, pt} (hook sentence + comment question +
  numbered source list + subscribe link + 3 hashtags), `tags` {en: [...]}.
- `hook` (≤ 25 words), `intro` (≤ 28 words, no "Welcome"), `intro_image`.
- `items`: 10 objects in order rank 10 → 1, each with `headline` {en ≤ 45 chars,
  es, pt}, `text` {en, 60–137 words; whole episode 5–10 min, hard cap 10}, `teaser` {en, one sentence; not on #1},
  `source`, `image`.
- `playlist`: **required** in every new episode, the exact title of one channel playlist (series list, or a theme key in `publish/playlists.json`).
- `midroll_prompt`: `{"after_rank": 5, "text": {"en": "…? Tell me in the comments."}}`
- `outro` (≤ 50 words ≈ 20 s; recap the #1 fact, subscribe, "watch this next").
- Narration is English only (es/pt/tr audio comes from YouTube auto-dubbing);
  es/pt are for title, description and headlines. TR is optional.

### Image hints (`image`, `intro_image`): the rule

The fetcher searches NASA Images + Wikimedia Commons with the hint and keeps a
picture only if ≥ 50 % of the hint's keywords are in its title or categories.
Short hints fail badly: "anglerfish" → a monkfish dish, "vampire squid" →
Munch's painting *Vampire* ("vampire" alone is 1 of 2 keywords = 50 %).

Priority:
1. **URL** of one exact, licence-safe picture when search can't find the
   subject: `https://images.nasa.gov/details/<id>`,
   `https://commons.wikimedia.org/wiki/File:<name>` (licence PD, CC0, CC BY,
   CC BY-SA) or a NOAA page. Verify it exists. A URL gives one sure image; the
   other 3 per item come from the headline, so prefer text when text works.
2. **Text, 3–5 words: scientific name + common name (+ one context word).**
   Living things: `Vampyroteuthis infernalis vampire squid`,
   `Falco peregrinus peregrine falcon`. Places/objects: proper name + type +
   region: `Grand Prismatic Spring Yellowstone`, `Gjermundbu helmet Viking iron`.
   Space: target + body + mission: `Enceladus plumes Cassini geysers`.
   The scientific name must be at least half of the keywords, so no long tails
   ("… deep sea MBARI" dilutes it below 50 %).
3. **Never** one or two words, abstract words ("amazing", "facts"), or words
   with famous other meanings on their own (vampire, mercury, nemo, crown).

`omnifacts check` fails a hint that is neither a NASA/Commons/NOAA URL nor ≥ 3
words, and warns when an item of a living-things topic has no scientific name.

**Sample every episode before committing — mandatory** (dry run, no download,
~2–4 min per episode because Commons rate-limits). An item with 0 images makes
the cloud run stop at `needs_review`; an item with 0 hits here must be fixed
(rewrite the hint, use an exact NASA/Commons URL, or replace the fact with one
that has a showable picture) and the script re-run until no item shows 0:
```
.venv/bin/python .claude/skills/omnifacts-episodes/scripts/preview_images.py episodes/epNNN
```
For each hint it lists the top NASA/Commons candidates that pass the licence,
people and relevance filters. Rewrite any hint marked ✗ (fewer than 2 hits)
or whose hits are off-topic (food, paintings, people, a different place), then
run it again. For a URL hint it shows the one file it resolves to.

## 4. Choose the visual style

The render picks the style from the topic: `omnifacts.styles.style_for_topic(topic)`
(first keyword match wins; check it with
`python -c "from omnifacts.styles import style_for_topic as s; print(s('<topic>'))"`).

| Theme | Keywords that trigger it | Style |
|---|---|---|
| Space, moons, astronauts, tech | space, moon, planet, galaxy, nasa, universe, star | `hud-scifi` |
| Ocean, deep sea, weather, light, brain/sleep | ocean, sea, deep, weather, light, brain | `aurora` |
| Animals, food, fun/weird | animal, food, weird, funny, dog, cat | `neubrutal` |
| History, world, records, human body | history, world, record, body, war, myth | `kinetic-type` |
| Earth/geography (no keyword) | — | `vibrant-block` (default) |

Pitfalls: earlier keyword groups win, and matching is by substring. "Weird
History…" → `neubrutal` (weird beats history), "Strange History…" →
`kinetic-type`. "Planet Earth" → `hud-scifi`. Word the topic so the intended
style wins; `python -m omnifacts build --style NAME …` overrides it per run.
Only touch `_TOPIC_STYLES` in `styles.py` if a whole new theme needs a style,
append (don't reorder) and keep `tests/test_visuals.py` green.

Shorts and external builds: read `research/gorsel-cesitlilik-2026-12-24.md` first. The
picture (not just the text) must change at least every 3 s and show the event within
1.5 s; `tools/sahne/` makes multi-shot 3D characters, depth-parallax photos and map
flights for free. Check with `python3 tools/sahne/kadraj_say.py video.mp4`.
For stories made of events and objects (weird law, "did it really happen?", invention) use the
motion-graphics template `tools/hareket/` (`README.md` there): at most 2 of the week's shorts, on
trial from the 27.12.2026 batch. In the batch note mark which shorts suit it ("hareket: evet").

## 5. Check until it passes

```
python -m omnifacts check episodes/epNNN [episodes/epMMM …]
```
(same as `python -m omnifacts.check …`). Output is Turkish: ✓ pass, ⚠ advice,
✗ fail with the fix after "→". Exit code 1 if any ✗. Fix and re-run until every
new episode says GEÇTİ. Also run `.venv/bin/pytest -q tests/test_check.py`.

## 6. Commit and push

Only after `omnifacts check` passes **and** `preview_images.py` shows no item
with 0 images for every new episode.

```
git add episodes/epNNN … research/batch-YYYY-MM-DD.md
git commit -m "Add episodes epNNN–epMMM (<themes>)"
git push
```
The cloud workflow starts production when `episodes/**` changes on the pushed
branch. Commit only the files you created. In an interactive session, ask before
committing if the user hasn't said to.

## 7. Report (Turkish, short)

A table: numara, başlık, tema, stil, doğrulanan kaynak sayısı (x/10); the
checker summary line; anything dropped or uncertain; the commit hash.
