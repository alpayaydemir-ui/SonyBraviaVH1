# Three.js batch 1: ep065–ep067 long videos + 6 Shorts (2026-12-10)

First long videos with our own Three.js 3D clips (Alpay-approved line, see
`research/threejs-venus-short-2026-12-06.md`). Lemo-Opuscar was **not** used; classic
cloud pipeline, narrator preset `N`, styles from topic (space → hud-scifi, history →
kinetic-type, money → default).

## Episodes
| ep | title | 3D clips (item) | est. length |
|---|---|---|---|
| ep065 | 6 Minutes of Darkness on Aug 2, 2027: No Longer Eclipse Until 2114 | eclipse-path (#9), eclipse-align (#6), eclipse-sky (#5) | 7m12s |
| ep066 | What Does $1 Billion Actually Look Like? | money-million (#8), money-count (#2), money-pallets (#1) | 6m57s |
| ep067 | How the Pyramids Were Really Built: Ramps, Boats and Bread | pyramid-rise (#10), pyramid-ramps (#6), pyramid-casing (#2) | 6m58s |

Length: target was 8–10 min, but `check` caps at 5–8 min (150 wpm). No allowance was
added; the episodes sit at ~7 min (real narration + cards usually runs a bit longer).

## Fact decisions (sources in each item)
- **Eclipse title changed.** "Longest solar eclipse of the century" is false: the
  2009-07-22 eclipse (Saros 136) lasted 6m39s (NASA SEsaros136). 2027-08-02 = 6m23s at
  greatest duration (Egypt, 26.8°N 31.1°E, NASA SEgoogle), second
  longest of the century; no longer total eclipse until 2114-06-03 (6m32s, NASA SEcat5
  2101–2200). Item #3 tells this as the twist. Saros 139 (2024 family) reaches 7m29s in
  2186 (NASA SEsaros139). Path widths/times: NASA SE2027Aug02Tpath (258 km max width).
- **Backpack Short:** Treasury rr2748: $1M in $100s ≈ 22 lb, ~11 L, "fits in a
  backpack" framing as arithmetic (100 bundles × $10,000). Kept.
- **Counting Short:** "30+ years" → exact **31.7 years** (1e9 s ÷ 31,536,000 s/yr,
  NIST SP 811 App. B9, counting one per second non-stop).
- **$1B:** uscurrency.gov currency-facts: ~10 t, ~11.5 m³ (10 pallets). Generic
  "$10,000 BUNDLE" blocks only, no real banknote designs.
- **Slaves Short:** Harvard Giza Project FAQ: "contrary to popular belief" not slaves;
  20,000–30,000 Egyptians; paid in food (bread and beer); NatGeo: protein-rich diet;
  Herodotus' 100,000 called "fanciful". Phrased as current Egyptology, not absolute.
- **Ramps:** straight / zigzag / internal shown on screen as "Hypothesis 1–3", footer
  "hypotheses, not proven methods". Straight ramp "a mile or more" = Bob Brier in
  Smithsonian "Monumental Shift"; internal ramp: SciAm muon article ("these data suggest
  that the ramp is not there"). Hatnub steep ramp is Khufu-era but the Giza link unproven.
- **White casing:** NatGeo history magazine (Tura limestone, floated by boat) +
  Smithsonian ("polished white limestone", later stripped).
- Removed as unverified during writing: "stars come out", "most eclipses last 2–3 min",
  "4,000-year-old columns", washing machine / printer paper, "hundred is the largest in
  circulation" (Fed still counts $500–$10,000), "satellite radar and soil cores",
  "above the Grand Gallery".

## 3D clips (`tools/three3d`, Three.js 0.187.0, headless Chromium/SwiftShader)
- `common.js` shared helpers; pages `eclipse.html`, `money.html`, `pyramid.html`;
  `render.mjs --page <p> --scene <s> --size WxH`.
- Long video: 1920x1080, 12 s; Short: 1200x1200, 11 s (`-sq`), text kept out of the top
  band and inside x 160–1040.
- Textures (NASA, public domain): Earth `svs.gsfc.nasa.gov/3615` (earth_noClouds), Moon
  LRO `svs.gsfc.nasa.gov/4720`; downloaded at render time, not stored in the repo.
  Credited on screen and in `assets/clips/*.json` (→ description credits).
- Eclipse path uses the real NASA path table (101 rows, central line + limits).
- Simplifications: shadow umbra drawn ~2x wider than scale so it reads on screen;
  alignment diagram labelled "not to scale"; pyramid is a 40-layer model (real: ~200).
- Render time: about 2–5 min per 12 s clip on 4 CPU cores (shadows are the slow part).

## Long-video `local:` clip support (code)
- `episode.Item.clip` (`"local:<name>"` only) → `visuals.item_clip` inserts the clip as the
  item's 2nd shot; `render.py` takes video inputs (`-ss`/`-stream_loop`, no Ken Burns);
  `check.check_clips` fails on missing clip/credit, warns above 4 clips. Tests:
  `tests/test_item_clips.py`.

## Shorts (appended to `shorts/plan.json`, simulated with `shorts.upcoming`)
ep065-r06 06.01.2027, ep066-r08 07.01, ep067-r02 08.01, ep065-r05 09.01, ep066-r02 10.01,
ep067-r01 11.01 (17:00 UTC; ≤4 uploads/day). Long videos (queue order after the ep065
re-run): ep066 28.12, ep067 30.12, ep065 01.01, 20:00 UTC.

## Cost
Dry-run: $0.22 + $0.21 + $0.21 + preflight $0.05 = **$0.69**.

## Notes
- ep007 #4 already told the "not slaves" story (NatGeo source). ep067 #1 repeats the
  topic on purpose (task asked for it) with a different source (Harvard Giza FAQ) and
  new details (workforce size, pay in bread and beer, Herodotus).
- Two Shorts first estimated at 48–50 s (>45 s) → ep065 #5 and ep067 #2 texts trimmed.

## Cloud build (10.12)
- Run 48566566642: `check` could not find assets/clips (CI pip-installs the package) → check
  now looks in the working directory first.
- Run 48567981463: ep065 render failed, `xfade frame rate (1/0)` on the clip input with
  Modal's newer ffmpeg (local 6.1 passed) → clip chain ends with `fps`. ep066/ep067 were
  needs_review (0 pictures for #8/#5 and #7/#3) → new hints.
- Run 48574873534: ep066 ok $0.20, ep067 ok $0.22. Run 48574877777: ep065 ok $0.02 (narration
  cached from the failed run, $0.19), queue push conflicted → `enqueue` run 48581839295.
- Actual cost ≈ $0.63 + preflights. Contact sheets of the built videos were not checked here
  (videos on the Modal volume, no Modal token in this session).
