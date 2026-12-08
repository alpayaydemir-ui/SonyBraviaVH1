# Narrator accent A/B (08.12.2026)

**Problem:** Alpay likes the narrator's timbre, but the clone carries the reference speaker's Indian
accent. He wants a neutral American English narrator. This is a listening test only: the
production voice is **not** changed.

## How the samples are made
- Workflow `.github/workflows/voice-ab.yml` (workflow_dispatch) calls the Modal GPU function
  `modal_app.voice_ab_samples`. It uses the production path: Chatterbox **Multilingual**
  (`chatterbox-tts==0.1.7`), `language_id="en"`, seed 1907, `PARAGRAPH_PHRASING`, `CHATTERBOX_POSTFX`.
  Nothing is cached or written to the volume.
- `voice-samples.yml` did not fit: it covers free CPU engines (Edge, Kokoro) only, with no Chatterbox
  and no Modal.
- The same text is used in every sample (about 20 s, ep037 hook + intro + start of item 10):
  > Ice cream in your back pocket. A donkey asleep in a bathtub. A state voting on pi. Only some of
  > these laws are real. This is OmniFacts, where every claim gets checked. Today: ten famous dumb
  > laws, and which ones are real. Number ten. Supposedly, Minnesota bans hanging men's and women's
  > underwear on the same clothesline.
- Post-processing: ffmpeg `loudnorm` (dynamic) to I=-14 LUFS, TP=-1.0 dBTP, LRA 11, then MP3 192k;
  one corrective pass if the result is off by > 0.2 LU.
  The first run's linear two-pass mode left -14.3…-15.3 LUFS (TP ceiling), so it was replaced and re-run.
- Output: GitHub pre-release `voice-ab-2026-12-08` (private repo, not the YouTube channel), plus a
  7-day Actions artifact.

## Variants
| File | Reference | exaggeration | cfg_weight | temperature | Why |
|---|---|---|---|---|---|
| `a_current.mp3` | narrator_ref.wav (volume) | 0.8 | 0.4 | 0.85 | Baseline: production preset **Q** |
| `b1_cfg03.mp3` | narrator_ref.wav | 0.6 | 0.3 | 0.8 | Less accent bleed from lower CFG; calmer |
| `b2_cfg0.mp3` | narrator_ref.wav | 0.6 | 0.0 | 0.8 | CFG off: least accent transfer, timbre kept |
| `c_builtin.mp3` | none: Chatterbox's shipped `conds.pt` | 0.5 | 0.5 | 0.8 | Built-in default voice, no clone |
| `d_ljspeech.mp3` | LJSpeech LJ001-0001 + LJ001-0002 (~11.9 s) | 0.5 | 0.5 | 0.8 | Clean public-domain US-English reference |

Basis: the Chatterbox README "Tips" (https://github.com/resemble-ai/chatterbox):
- "outputs may inherit the accent of the reference clip's language. To mitigate this, set
  `cfg_weight` to `0`";
- for a fast speaker, lowering `cfg_weight` to about 0.3 improves pacing;
- the defaults (0.5 / 0.5) work well for most prompts.

## D reference: licence
- LJ Speech Dataset 1.1, Keith Ito and Linda Johnson. Licence: **Public Domain**
  (https://keithito.com/LJ-Speech-Dataset/, "License: Public Domain"; checked 08.12.2026).
  The audio comes from LibriVox recordings, which are public domain.
- The clips are taken at run time from the HF mirror `MikhailT/lj-speech` through the
  datasets-server rows API. The mirror's card says cc-by-4.0, but the original source declares
  the dataset public domain.
- Clips used: `LJ001-0001` (9.66 s) + 0.3 s gap + `LJ001-0002` (1.90 s), resampled to 24 kHz mono.
  The clip is not committed to the repo.
- Note: the LJSpeech reader is a **female** speaker. If a male American voice is wanted, LibriVox
  (public domain) is the next candidate. No celebrity or voice-actor imitation is used.

## Cost
- One L4 container: model load (~1 min) + 5 × ~20 s of audio. That is about 3–5 minutes at
  ≈$0.00026/s, so ≈ **$0.05–0.08**.
- The `prefetch_models` CPU call costs less than $0.01.

## Switching later (one line)
- `src/omnifacts/voices.py`:
  - `NARRATOR_PRESETS` (line 241 onwards) holds exaggeration, cfg_weight and temperature per preset;
  - `NARRATOR_PRESET = "Q"` on line 254 picks the English default.
- To change the voice, add a preset (e.g. `"U": NarratorPreset(0.6, 0.0, 0.8)`) and set
  `NARRATOR_PRESET = "U"`.
- A new reference clip is uploaded with `omnifacts.cloud setup`, which writes it to
  `/voice/narrator_ref.wav` on the volume. It is never committed.
- Changing the preset changes `cache_id`, so every new or changed episode is re-synthesised.
  Published episodes stay as they are.

## Result
- Alpay chose **B2** (08.12.2026). It is production preset `"N"` (exaggeration 0.6, cfg_weight 0,
  temperature 0.8, seed 1907, same reference clip), set as `NARRATOR_PRESET = "N"`.
- ep001–ep064 stay on `"Q"` (`voices.LEGACY_PRESET`, `LEGACY_LAST_EPISODE = 64`, `voices.preset_for`).
  This covers long builds, Shorts lines and `narrate.yml`.
- Checked: all 64 narration fingerprints are unchanged, so there is no re-synthesis and no
  re-upload. New episodes (ep065+) get `"N"`.
