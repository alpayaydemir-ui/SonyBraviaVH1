# Three.js trial: Venus 3D clips for Short ep011-r09 (2026-12-06)

First Three.js use (Alpay approved the free MIT `three` npm package, pinned 0.187.0 in
`tools/three3d/package.json`). Short: **ep011-r09 "On Venus, One Day Outlasts the Whole Year
#Shorts"**, automatic Shorts pipeline, planned slot 2026-12-09 17:00 UTC.

## How (smallest path: extra shots in the existing pipeline)
- `tools/three3d/venus.html` (scene) + `render.mjs` (Playwright, headless Chromium with
  SwiftShader WebGL; frame-exact `window.draw(t)`, JPEG frames piped to ffmpeg). 1200x1200,
  30 fps, 11 s each; ~30 s to render both clips. `npm ci` then
  `node render.mjs --scene spin|orbit --seconds 11 --out ../../assets/clips/venus-<scene>.mp4`.
- Output: `assets/clips/venus-spin.mp4`, `venus-orbit.mp4` + `.json` credit sidecars.
- `shorts/plan.json` → `"clips": ["local:venus-spin", "local:venus-orbit"]`. `shorts.local_clip`
  reads them; `assets/clips` is added to the Modal image (`cloud.IMAGE_DIRS`, optional dir).
  The Short keeps the narrator audio (parent TTS cache), music/SFX, -14 LUFS, captions,
  watermark, end card; clips alternate with the item's pictures (`assign_shots`).
- Square clip, not 1080x1920: the pipeline crops a panning 1080x1080 window out of a
  1200x1200 source and puts captions below it (y > 1360), so labels stay inside x 160–1040.
- First dry-run (Actions run 47696978461) showed: in-clip top titles collided with the hook/
  headline band (top ~150 px of the square) → labels moved to the bottom; the item's second
  picture is off-topic (NASA "Earth Day Blog Post", a butterfly) → new plan field
  `"skip_images": ["Earth Day Blog Post"]` drops it from this Short; duplicate video credit
  lines merged.
- Reusable for later space Shorts: add a `--scene` to `venus.html` (or a sibling page),
  render to `assets/clips/<name>.mp4` + `.json`, reference `local:<name>` in the plan.

## Scenes
- **spin**: textured Venus close-up, north up, turning backward (clockwise seen from the
  north pole), arrow along the equator; labels (bottom) "SPINS BACKWARD", "1 spin = 243 Earth days".
- **orbit**: top view, Venus goes once around the Sun (counter-clockwise) while a surface pin
  turns clockwise; bars "1 orbit (year) 225 days" fills, "1 spin (day) 243 days" stops at
  225/243 (~93 %); end text above the bars "Year over. Day not yet."

## Facts (fetched 2026-12-06)
- NASA NSSDCA Venus fact sheet (nssdc.gsfc.nasa.gov/planetary/factsheet/venusfact.html):
  sidereal orbit 224.701 d; sidereal rotation −5832.6 h = 243.0 d (negative = retrograde);
  length of day (solar) 2802.0 h = 116.75 d; obliquity 177.36°.
- NASA Venus facts (science.nasa.gov/venus/facts/): "your 'day' would be 243 Earth days long
  … longer even than a Venus year … which takes only 225 Earth days"; "the Sun would rise in
  the west and set in the east, because Venus spins backward"; "sunrise to sunset would take
  117 Earth days".
- **Nuance:** the title/narration "day" = one rotation (sidereal day, 243 d). The solar day
  (sunrise to sunrise) is ~117 d, shorter than the year. The narration follows NASA's wording
  and is unchanged (TTS cache); the clips label it "1 spin", which is exact.

## Licences
- Texture: NASA 3D Resources "Venus" (science.nasa.gov/3d-resources/venus/, credit
  NASA/JPL/Solar System Simulator; Magellan radar map) — NASA media, public domain. Downloaded
  at render time, not committed. On screen: "Video: OmniFacts 3D (Three.js), NASA/JPL texture /
  Public Domain"; description: Video credits line.
- Solar System Scope (CC BY 4.0) was considered; not needed.
- Stars: procedural points; font: Space Grotesk (OFL, assets/fonts).
