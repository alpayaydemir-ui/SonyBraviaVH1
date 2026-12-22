"""Vertical Shorts cut from the long countdown episodes (docs/PUBLISH.md "Uzun bölümlerden kesilen Shorts").

One Short = one countdown item of a long episode, 1080x1920, ~30-45 s:

    hook question (new line, TTS once)  →  the item's narration (reused from the long
    video's TTS cache on the Modal volume, teaser cut off)  →  CTA (3 fixed lines,
    synthesized once and cached)

Burned-in karaoke captions and texts stay out of the Shorts UI (right 12 %, bottom 18 %),
an "OmniFacts" corner mark, a kinetic hook card, an end card. Pictures: the item's
licence-checked images (``/images/<channel>/<ep>/``) and, when the plan names them,
matching Wikimedia Commons clips; all credited on screen and in the description. A cut
every ~3 s, a synthesized music bed + a few ffmpeg-made accents, -14 LUFS. Caption colour,
hook layout and music mood rotate by publish day (:data:`LOOKS`).

``shorts/plan.json`` lists the Shorts (hook + title, best first). ``publish/shorts.json``
is the bot's record (same format as ``publish/queue.json``: ``hold`` / ``release`` work
with ``python -m omnifacts.schedule --queue publish/shorts.json``). One Short a day at
17:00 UTC from :data:`START_DAY`, uploaded at most :data:`MAX_LEAD_DAYS` days ahead,
only when its parent long video is already scheduled/published (the description links
it) and preferably not from the same episode as the day before/after.

``python -m omnifacts.shorts run`` (daily workflow ``shorts.yml``) renders the next
batch on Modal when needed (:func:`modal_build`), downloads the next Short and uploads
it; ``--dry-run`` stops before the upload and writes a contact sheet + checks.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, time as dtime, timedelta
from pathlib import Path
from typing import Any

from omnifacts import schedule, upload
from omnifacts.schedule import Item, Queue, load_queue, save_queue
from omnifacts.upload import Console, QuotaError, UploadError

PLAN_PATH = Path("shorts/plan.json")
STATE_PATH = Path("publish/shorts.json")
CHANNEL = upload.DEFAULT_PROFILE
START_DAY = date(2026, 12, 7)  # Dec 1-6: idiom Shorts (upload-file)
SHORT_TIME = dtime(17, 0)  # UTC
MAX_LEAD_DAYS = 2
BATCH = 7  # Shorts rendered per Modal run (one GPU start for their hook lines)
VOLUME_SHORTS = "/shorts"
INFO_FILE = "short_info.json"
RENDER_VERSION = 3  # bump when the look changes: older renders are made again
CREDITS_FILE = "credits.txt"
W, H = 1080, 1920
FPS = 30
TARGET_S = (20.0, 45.0)  # a warning outside, an error beyond HARD_S
HARD_S = (15.0, 60.0)
WORDS_PER_SECOND = 2.5
GAP_S = 0.35  # silence between hook / item / CTA
CTAS: tuple[str, ...] = (
    "Want the full top ten? It's on OmniFacts, link below. Follow for more.",
    "That's just one of ten. Watch the full countdown, link below, and follow OmniFacts.",
    "The full countdown is on OmniFacts, link below. Follow for a new fact every day.",
)
END_CARD = ("FULL TOP 10", "LINK BELOW", "FOLLOW OMNIFACTS")
_ID_RE = re.compile(r"^(ep\d{3})-r(\d{2})$")
LOUDNESS = -14.0  # LUFS: Shorts play louder than the long videos (-16)
TRUE_PEAK = -2.0  # dBTP loudnorm target; AAC may add a few tenths, the check wants <= -1
LEAD_S = 0.3  # silence before the hook: room for the opening "pop"
MUSIC_DB = -16.0  # music under speech relative to the voice (music.mix_music)
MAX_CLIPS = 4
_CLIP_RE = re.compile(r"^File:[^|#<>\[\]{}]+\.(webm|ogv)$", re.IGNORECASE)
# our own rendered clips (tools/three3d): "local:<name>" = assets/clips/<name>.mp4 + .json
_LOCAL_CLIP_RE = re.compile(r"^local:([a-z0-9-]+)$")
LOCAL_CLIPS = Path("assets/clips")  # relative to the project root (Modal: /app)


@dataclass(frozen=True)
class Look:
    """One of the rotating looks: adjacent days never share caption colour, hook layout
    or music mood (anti-template)."""
    hook: str  # top: pop-in band / card: big boxed card over the picture / words: word by word
    accent: tuple[int, int, int]
    mood: str  # music.MOODS


LOOKS: tuple[Look, ...] = (
    Look("top", (255, 206, 60), "space"),
    Look("card", (90, 220, 255), "ocean"),
    Look("words", (255, 130, 95), "neutral"),
)


class ShortsError(RuntimeError):
    """A problem the user can act on; shown as is."""


@dataclass(frozen=True)
class Short:
    id: str
    parent: str
    rank: int
    hook: str
    title: str
    # Wikimedia Commons videos ("File:….webm") that show exactly what the item says;
    # licence-checked at render time, otherwise the item's pictures are used.
    clips: tuple[str, ...] = ()
    variant: int = 0  # index into LOOKS, set from the publish day (see with_look)
    # parts of picture titles to leave out (an off-topic picture of the long video's item)
    skip_images: tuple[str, ...] = ()

    @property
    def segment(self) -> str:
        return f"item{self.rank:02d}"

    @property
    def look(self) -> Look:
        return LOOKS[self.variant % len(LOOKS)]

    @property
    def cta(self) -> str:
        return CTAS[self.rank % len(CTAS)]


# --- plan -------------------------------------------------------------------------------------


def load_plan(path: Path = PLAN_PATH) -> list[Short]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ShortsError(f"{path}: okunamadı ({exc})") from None
    out = []
    for raw in data.get("shorts", []) if isinstance(data, dict) else []:
        try:
            clips, skip = raw.get("clips") or [], raw.get("skip_images") or []
            if not isinstance(clips, list) or not isinstance(skip, list):
                raise TypeError("clips")
            out.append(Short(str(raw["id"]), str(raw["parent"]), int(raw["rank"]),
                             str(raw["hook"]).strip(), str(raw["title"]).strip(),
                             tuple(str(c).strip() for c in clips),
                             skip_images=tuple(str(x).strip() for x in skip)))
        except (KeyError, TypeError, ValueError):
            raise ShortsError(f"{path}: bozuk kayıt {raw!r}") from None
    return out


def _words(text: str) -> int:
    return len(text.split())


def estimate_s(short: Short, item_text: str) -> float:
    return (_words(short.hook) + _words(item_text) + _words(short.cta)) / WORDS_PER_SECOND \
        + 2 * GAP_S + 1.0


def title_opening(title: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]", "", title.lower()).split()[:3])


def validate_plan(plan: Sequence[Short], episodes_dir: Path = schedule.EPISODES_DIR) -> list[str]:
    """Problems (English field names, Turkish text); empty when the plan is fine."""
    from omnifacts.episode import EpisodeError, load_episode

    problems: list[str] = []
    seen: set[str] = set()
    openings: dict[str, str] = {}
    episodes: dict[str, Any] = {}
    for s in plan:
        m = _ID_RE.match(s.id)
        if not m or m.group(1) != s.parent or int(m.group(2)) != s.rank:
            problems.append(f"{s.id}: id '<parent>-rNN' olmalı ({s.parent}, {s.rank})")
        if s.id in seen:
            problems.append(f"{s.id}: iki kez var")
        seen.add(s.id)
        if not s.hook.endswith("?") or len(s.hook) > 70:
            problems.append(f"{s.id}: hook soru olmalı (? ile biter), en fazla 70 karakter")
        if len(s.title) > upload.TITLE_MAX or not s.title.endswith(" #Shorts"):
            problems.append(f"{s.id}: başlık ≤ {upload.TITLE_MAX} karakter ve ' #Shorts' ile "
                            "bitmeli")
        if any(c in s.title + s.hook for c in "<>"):
            problems.append(f"{s.id}: başlıkta/hook'ta < > olamaz")
        if len(s.clips) > MAX_CLIPS or not all(_CLIP_RE.match(c) or _LOCAL_CLIP_RE.match(c)
                                               for c in s.clips):
            problems.append(f"{s.id}: clips en fazla {MAX_CLIPS} Commons videosu "
                            "('File:….webm' / '.ogv') ya da 'local:<ad>' olmalı")
        if len(s.skip_images) > MAX_CLIPS or not all(len(x) >= 4 for x in s.skip_images):
            problems.append(f"{s.id}: skip_images en fazla {MAX_CLIPS} başlık parçası "
                            "(en az 4 harf)")
        for c in s.clips:
            m_local = _LOCAL_CLIP_RE.match(c)
            if m_local:
                try:
                    local_clip(m_local.group(1), episodes_dir.parent / LOCAL_CLIPS)
                except ShortsError as exc:
                    problems.append(f"{s.id}: {exc}")
        opening = title_opening(s.title)
        if opening in openings:
            problems.append(f"{s.id}: başlık {openings[opening]} ile aynı başlıyor "
                            f"('{opening}…'); kalıp tekrarı yapma")
        openings.setdefault(opening, s.id)
        if s.parent not in episodes:
            try:
                episodes[s.parent] = load_episode(episodes_dir / s.parent)
            except (EpisodeError, OSError) as exc:
                problems.append(f"{s.id}: {s.parent} okunamadı ({exc})")
                episodes[s.parent] = None
        ep = episodes[s.parent]
        if ep is None:
            continue
        if ep.build is not None:
            problems.append(f"{s.id}: {s.parent} harici build; TTS önbelleği yok")
        item = next((i for i in ep.items if i.rank == s.rank), None)
        if item is None:
            problems.append(f"{s.id}: {s.parent} içinde rank {s.rank} yok")
            continue
        est = estimate_s(s, item.text["en"])
        if not TARGET_S[0] <= est <= TARGET_S[1] + 3:
            problems.append(f"{s.id}: tahmini süre {est:.0f} sn ({TARGET_S[0]:.0f}–"
                            f"{TARGET_S[1]:.0f} hedef)")
    return problems


# --- schedule ---------------------------------------------------------------------------------


def slot_on(day: date) -> datetime:
    return datetime.combine(day, SHORT_TIME, tzinfo=UTC)


def _parents(long_queue: Queue) -> dict[str, Item]:
    return {i.episode: i for i in long_queue.items
            if i.video_id and i.status in ("scheduled", "published") and i.publish_at}


def pick(plan: Sequence[Short], state: Queue, long_queue: Queue,
         now: datetime) -> tuple[Short, datetime] | None:
    """Next Short and its slot: the first free day ≥ max(START_DAY, tomorrow), the first
    plan entry (best hooks first) not done whose parent is live by then, preferring one
    whose parent is not on the day before or after."""
    by_day: dict[date, str] = {}
    for it in state.items:
        when = it.when()
        if when is not None and it.status in ("scheduled", "published"):
            by_day[when.date()] = it.episode.split("-r")[0]
    day = max(START_DAY, now.astimezone(UTC).date() + timedelta(days=1))
    while day in by_day:
        day += timedelta(days=1)
    slot = slot_on(day)
    done = {it.episode for it in state.items}
    parents = _parents(long_queue)
    ready = [s for s in plan if s.id not in done and s.parent in parents
             and parents[s.parent].when() <= slot]  # type: ignore[operator]
    if not ready:
        return None
    near = {by_day.get(day - timedelta(days=1)), by_day.get(day + timedelta(days=1))}
    return next((s for s in ready if s.parent not in near), ready[0]), slot


def upcoming(plan: Sequence[Short], state: Queue, long_queue: Queue, now: datetime,
             count: int) -> list[tuple[Short, datetime]]:
    """The next ``count`` picks (simulated on a copy of the record)."""
    sim = Queue(list(state.items))
    out = []
    for _ in range(count):
        got = pick(plan, sim, long_queue, now)
        if got is None:
            break
        out.append(got)
        sim.items.append(Item(CHANNEL, got[0].id, "scheduled", schedule._iso(got[1]), "sim"))
    return out


# --- description ------------------------------------------------------------------------------


def _sentences(text: str, n: int) -> str:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return " ".join(parts[:n])


def write_metadata(short: Short, episode: Any, parent: Item, credits: str, out: Path) -> Path:
    """``metadata_en.txt`` for :func:`upload.build_plan`: title, description (hook, two
    sentences, the long video, the source, image credits), tags."""
    from omnifacts.metadata import _yt_safe

    item = next(i for i in episode.items if i.rank == short.rank)
    long_title = parent.title or episode.title["en"]
    desc = "\n".join([
        short.hook,
        _sentences(item.text["en"], 2),
        "",
        f"▶ Full countdown — {long_title}:",
        f"https://youtu.be/{parent.video_id}",
        "",
        f"Source: {item.source}",
        "",
        credits.strip(),
        "",
        "#Shorts #DidYouKnow #OmniFacts",
    ])
    tags = [t for t in episode.tags["en"] if t.lower() != "omnifacts"][:10]
    tags += ["shorts", "OmniFacts"]
    while upload.tags_length(tags) > upload.TAGS_MAX:
        tags.pop(-3)
    path = out / upload.METADATA_FILE
    path.write_text(f"=== TITLE ===\n{_yt_safe(short.title)}\n\n=== DESCRIPTION ===\n"
                    f"{_yt_safe(desc)}\n\n=== TAGS ===\n{', '.join(tags)}\n", encoding="utf-8")
    return path


# --- audio + captions (run on Modal; plain functions, tested locally) -------------------------

Cue = tuple[float, float, str]


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def item_cut(cues: Sequence[Cue], item_text: str) -> tuple[float, list[Cue]]:
    """End (s) of the last cue of ``item_text`` inside the item segment's cues (the
    midroll prompt / teaser that follow are cut off) and those cues."""
    want = len(_norm(item_text))
    got = 0
    kept: list[Cue] = []
    for cue in cues:
        kept.append(cue)
        got += len(_norm(cue[2]))
        if got >= want:
            return cue[1], kept
    raise ShortsError("item metni ses önbelleğinin cümleleriyle eşleşmedi")


@dataclass(frozen=True)
class Part:
    kind: str  # hook / item / cta
    start: float
    end: float
    cues: tuple[Cue, ...]


def assemble_audio(clips: Sequence[tuple[str, Path, float, Sequence[Cue]]], out: Path,
                   work: Path, lead: float = 0.0) -> list[Part]:
    """(kind, clip, seconds to keep, cues) → one loudness-normalised ``out`` (.m4a) after
    ``lead`` seconds of silence; parts with absolute times."""
    import wave

    from omnifacts import tts

    parts: list[Part] = []
    wav = work / "short.wav"
    offset = round(lead * tts.SAMPLE_RATE)
    with wave.open(str(wav), "wb") as wf:
        wf.setnchannels(tts.CHANNELS)
        wf.setsampwidth(2)
        wf.setframerate(tts.SAMPLE_RATE)
        wf.writeframes(b"\0" * (offset * 2 * tts.CHANNELS))
        for i, (kind, clip, keep, cues) in enumerate(clips):
            gap = GAP_S if i < len(clips) - 1 else 0.6
            n = round((keep + gap) * tts.SAMPLE_RATE)
            n_keep = round(keep * tts.SAMPLE_RATE)
            pcm = tts._decode_padded(clip, n_keep) + b"\0" * ((n - n_keep) * 2 * tts.CHANNELS)
            wf.writeframes(pcm)
            start = offset / tts.SAMPLE_RATE
            parts.append(Part(kind, start, start + keep, tuple(
                (start + a, start + min(b, keep), t) for a, b, t in cues if a < keep)))
            offset += n
    tts._encode_loudnorm(wav, out, offset)
    return parts


Sfx = tuple[float, str]  # (peak time s, "whoosh" | "pop")


def sfx_times(parts: Sequence[Part], cuts: Sequence[float]) -> list[Sfx]:
    """2-4 quiet accents, only where nobody speaks: a pop under the opening hook card
    (in the lead-in silence), a whoosh on the hook→item cut, one whoosh on the item cut
    nearest its middle that falls between sentences, a pop when the end card lands."""
    by_kind = {p.kind: p for p in parts}
    item, cta = by_kind["item"], by_kind["cta"]
    out: list[Sfx] = [(0.04, "pop"), ((by_kind["hook"].end + item.start) / 2, "whoosh")]
    pauses = [(a[1], b[0]) for a, b in zip(item.cues, item.cues[1:]) if b[0] - a[1] >= 0.25]
    quiet = [c for c in cuts if item.start + 2 < c < item.end - 2
             and any(a + 0.05 <= c <= b - 0.05 for a, b in pauses)]
    if quiet:
        mid = (item.start + item.end) / 2
        out.append((min(quiet, key=lambda c: abs(c - mid)), "whoosh"))
    out.append(((item.end + cta.start) / 2, "pop"))
    return sorted(out)


def sfx_filtergraph(events: Sequence[Sfx], seed: int) -> str:
    """ffmpeg graph: input 0 (the voice + music bed) plus synthesized accents → ``[out]``.
    Whoosh = band-limited pink noise swelling into the cut; pop = a short falling sine."""
    fmt = "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo"
    chains = [f"[0:a]{fmt}[a0]"]
    for k, (t, kind) in enumerate(events):
        if kind == "whoosh":
            rise = 0.22
            src = (f"anoisesrc=color=pink:sample_rate=48000:duration=0.6:amplitude=0.5"
                   f":seed={seed + k},highpass=f=350,lowpass=f=4500,"
                   f"volume=eval=frame:volume='if(lt(t,{rise}),pow(t/{rise},2),"
                   f"exp(-(t-{rise})*14))',volume=-5dB")
        else:
            rise = 0.0
            f0 = 700 + 90 * ((seed + k) % 4)
            src = (f"aevalsrc='0.6*sin(2*PI*{f0}*t*(1-1.6*t))*exp(-32*t)':s=48000:d=0.2,"
                   "lowpass=f=3500,volume=-10dB")
        ms = max(0, round((t - rise) * 1000))
        chains.append(f"{src},{fmt},adelay={ms}|{ms}[s{k}]")
    ins = "".join(f"[s{k}]" for k in range(len(events)))
    chains.append(f"[a0]{ins}amix=inputs={len(events) + 1}:duration=first:normalize=0[out]")
    return ";".join(chains)


def finish_audio(voice: Path, look: Look, seed: int, events: Sequence[Sfx], out: Path,
                 work: Path) -> Path:
    """Voice (-16 LUFS .m4a) + a synthesized music bed in the look's mood (ducked under
    speech) + the accents → ``out`` at :data:`LOUDNESS` LUFS, :data:`TRUE_PEAK` dBTP,
    exactly as long as the voice."""
    from omnifacts import music, tts

    n = music.count_samples(voice)
    bed = music.mix_music(voice, music.make_ambient(n / music.SAMPLE_RATE, work / "music.wav",
                                                     mood=look.mood, seed=seed),  # type: ignore[arg-type]
                          work / "bed.wav", music_db=MUSIC_DB)
    premix = work / "premix.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(bed), "-filter_complex",
                    sfx_filtergraph(events, seed), "-map", "[out]", "-c:a", "pcm_s16le",
                    str(premix)], check=True, capture_output=True)
    tts._encode_loudnorm(premix, out, n, target=LOUDNESS, true_peak=TRUE_PEAK)
    return out


def srt_text(parts: Sequence[Part]) -> str:
    from omnifacts import tts

    cues: list[Cue] = []
    for p in parts:
        cues += tts.split_cues(list(p.cues))
    return tts.format_srt(cues)


_CAPTION_BOTTOM = 0.80  # baseline at 80 % of the height: the bottom 18 % stays free
_MARGIN_L, _MARGIN_R = 70, 150  # right 12 % (130 px) reserved for the Shorts buttons
_IMAGE_Y = 280  # top of the 1080x1080 picture (top band: hook / headline)


def emphasis_word(text: str) -> int:
    """Index of the word the hook card stresses: the longest one (ties: the later)."""
    words = [re.sub(r"[^A-Za-z0-9']", "", w) for w in text.split()]
    return max(range(len(words)), key=lambda i: (len(words[i]), i)) if words else 0


_CX = (_MARGIN_L + W - _MARGIN_R) // 2  # centre of the area free of the Shorts buttons
_POP = "\\fscx35\\fscy35\\t(0,160,\\fscx112\\fscy112)\\t(160,280,\\fscx100\\fscy100)"


def hook_text(parts: Sequence[Part], hook: str, look: Look, accent: str) -> tuple[str, str]:
    """(style, ASS text) of the kinetic hook card shown in the first ~2-3 s."""
    from omnifacts import captions as cap

    words = hook.split()
    hi = emphasis_word(hook)
    if look.hook == "words":  # each word slams in when it is spoken
        h = next(p for p in parts if p.kind == "hook")
        start = h.cues[0][0] if h.cues else h.start
        end = h.cues[-1][1] if h.cues else h.end
        timings = cap.split_times(start, end, words)
        out = []
        for i, wt in enumerate(timings):
            t0 = max(0, round((wt.start - 0.08) * 1000))
            col = f"\\1c{accent}" if i == hi else "\\1c&H00FFFFFF&"
            out.append(f"{{\\alpha&HFF&\\fscx55\\fscy55{col}\\t({t0},{t0 + 110},\\alpha&H00&"
                       f"\\fscx115\\fscy115)\\t({t0 + 110},{t0 + 200},\\fscx100\\fscy100)}}"
                       f"{cap._escape(wt.word)}")
            if i in (2, 5):
                out.append("\\N")
        return "Top", "{\\an8\\pos(%d,150)}" % _CX + " ".join(out).replace(" \\N ", "\\N")
    lines = cap.wrap_words(words, 16 if look.hook == "card" else 18)
    flat, i = [], 0
    for line in lines:
        ws = []
        for w in line:
            ws.append("{\\1c" + accent + "}" + cap._escape(w) + "{\\r}" if i == hi
                      else cap._escape(w))
            i += 1
        flat.append(" ".join(ws))
    body = "\\N".join(flat)
    if look.hook == "card":  # big boxed card over the picture, tilts in
        reset = "{\\r\\an5}"
        return "Card", ("{\\an5\\pos(%d,%d)\\frz-5\\t(0,220,\\frz0)" % (_CX, _IMAGE_Y + 540)
                        + _POP + "}" + body.replace("{\\r}", reset))
    return "Top", "{\\an8\\pos(%d,150)" % _CX + _POP + "}" + body.replace("{\\r}", "{\\r\\an8}")


def build_ass(parts: Sequence[Part], hook: str, headline: str,
              credit_lines: Sequence[tuple[float, float, str]], out: Path,
              look: Look = LOOKS[0]) -> Path:
    """Vertical ASS: kinetic hook card (look-dependent), headline during the item, karaoke
    captions of the item narration in the look's colour, the corner mark, on-screen
    credits and the end card."""
    from dataclasses import replace

    from omnifacts import captions as cap

    st = replace(cap.STYLES["default"], primary=look.accent)
    c = cap._ass_color
    white, accent, black = c((255, 255, 255)), c(st.primary), c((0, 0, 0))
    box = c((0, 0, 0), 0x50)
    total = parts[-1].end + 0.6
    margin_v = round(H * (1 - _CAPTION_BOTTOM))
    fmt = ("Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
           "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
           "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding")

    def style(name: str, size: int, primary: str, align: int, ml: int, mr: int, mv: int,
              border: int = 1, outline: float = 5, back: str | None = None) -> str:
        return (f"Style: {name},{st.font},{size},{primary},{white},{black},{back or c((0, 0, 0), 0x60)},"
                f"0,0,0,0,100,100,0,0,{border},{outline:g},3,{align},{ml},{mr},{mv},1")

    lines = [
        "[Script Info]", "; generated by omnifacts.shorts", "ScriptType: v4.00+",
        f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "ScaledBorderAndShadow: yes",
        "YCbCr Matrix: TV.709", "", "[V4+ Styles]", fmt,
        style("Caption", 74, accent, 2, _MARGIN_L, _MARGIN_R, margin_v),
        style("Top", 70, white, 8, _MARGIN_L, _MARGIN_R, 150),
        style("Card", 88, white, 5, _MARGIN_L, _MARGIN_R, 0, border=3, outline=22, back=box),
        style("Mark", 40, white, 7, 48, 0, 56, outline=3),
        style("Credit", 24, white, 7, 24, 0, _IMAGE_Y + 12, outline=2),
        style("End", 92, white, 5, _MARGIN_L, _MARGIN_R, 0, border=3, outline=24, back=box),
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    def event(s: float, e: float, name: str, text: str, layer: int = 0) -> None:
        if e > s:
            lines.append(f"Dialogue: {layer},{cap._ass_time(s)},{cap._ass_time(e)},{name},,"
                         f"0,0,0,,{text}")

    def lines_of(text: str, n: int) -> str:
        return "\\N".join(cap._escape(" ".join(w)) for w in cap.wrap_words(text.split(), n))

    event(0, total, "Mark", "Omni{\\1c" + accent + "}Facts")
    by_kind = {p.kind: p for p in parts}
    item, cta = by_kind["item"], by_kind["cta"]
    hook_style, hook_ass = hook_text(parts, hook, look, accent)
    event(0, item.start, hook_style, "{\\fad(0,150)}" + hook_ass, layer=2)
    event(item.start, item.end + GAP_S, "Top",
          "{\\fad(120,0)\\fscx80\\fscy80\\t(0,160,\\fscx100\\fscy100)\\1c" + accent + "}"
          + lines_of(headline.upper(), 20))
    for s, e, text in credit_lines:
        event(s, e, "Credit", cap._escape(text))
    for cue in item.cues:
        for screen in cap.cue_events(cap.SrtCue(cue[0], cue[1], cue[2]), max_chars=18):
            flat = [w for line in screen for w in line]
            if flat and flat[-1].end > flat[0].start:
                event(flat[0].start, flat[-1].end, "Caption",
                      cap._event_text(screen, st, flat[0].start), layer=1)
    a, b, f = END_CARD
    event(cta.start - GAP_S / 2, total, "End", "{\\fad(120,0)" + _POP + "}" + a + "\\N{\\1c"
          + accent + "}" + b + "\\N{\\fs60\\1c" + white + "}" + f, layer=2)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


# --- video ------------------------------------------------------------------------------------


SHOT_S = 3.3  # something new on screen every 2-4.5 s (plus the moving camera / footage)
SHOT_MIN, SHOT_MAX = 2.0, 4.5


def shot_bounds(forced: Sequence[float], pauses: Sequence[float],
                target: float = SHOT_S) -> list[float]:
    """Cut times: the ``forced`` ones (start, hook→item, item→end card, end) and, between
    them, cuts every ~``target`` s, snapped to a pause between sentences when one lies
    within [SHOT_MIN, SHOT_MAX] of the previous cut."""
    out = [forced[0]]
    for a, b in zip(forced, forced[1:]):
        t = a
        while b - t > SHOT_MAX:
            lo, hi = t + SHOT_MIN, min(t + SHOT_MAX, b - SHOT_MIN)
            near = [p for p in pauses if lo <= p <= hi]
            t = min(near, key=lambda p: abs(p - t - target)) if near \
                else min(t + target, b - SHOT_MIN) if b - t - target >= SHOT_MIN \
                else (t + b) / 2
            out.append(t)
        out.append(b)
    return out


@dataclass(frozen=True)
class Clip:
    """A licence-checked Commons video (see :func:`fetch_clips`)."""
    path: Path
    title: str
    author: str
    license: str
    source_url: str
    duration: float
    # our own 9:16 footage (local clip json "frame": "full", e.g. tools/lemo): shown full
    # frame on every shot, in step with the Short's timeline, instead of the panned square
    full: bool = False

    @property
    def credit_line(self) -> str:
        from omnifacts.assets import _shorten, clean_author

        return f"Video: {_shorten(clean_author(self.author) or 'Wikimedia Commons', 48)} / " \
               f"{self.license}"


@dataclass(frozen=True)
class Shot:
    path: Path
    seconds: float
    clip: bool = False
    offset: float = 0.0  # seconds into the clip
    move: int = 0
    full: bool = False  # 9:16 footage over the whole frame (Clip.full)


# zoompan moves (z, x) for pictures: in, out, pan right, pan left
_MOVES = (("1.0+0.14*on/{f}", "iw/2-(iw/zoom/2)"), ("1.14-0.14*on/{f}", "iw/2-(iw/zoom/2)"),
          ("1.2", "(iw-iw/zoom)*on/{f}"), ("1.2", "(iw-iw/zoom)*(1-on/{f})"))
_BG = (f"scale=270:480:force_original_aspect_ratio=increase,crop=270:480,boxblur=12:2,"
       f"scale=1188:2112,eq=brightness=-0.18,setsar=1")


def shot_args(sh: Shot, frames: int, out: Path) -> list[str]:
    """One shot → an intermediate (near-lossless) H.264 file of exactly ``frames`` frames:
    a blurred, slowly drifting full-frame copy (parallax) behind a square that moves —
    Ken Burns on a picture, a slow pan over real footage. One shot per ffmpeg run keeps
    the memory flat (all shots in one graph buffered ~8 GB)."""
    sec = frames / FPS
    fwd, back = f"t/{sec:.3f}", f"(1-t/{sec:.3f})"
    p, q = (fwd, back) if sh.move % 2 else (back, fwd)  # background and square: opposite
    drift = f"crop={W}:{H}:x='(iw-ow)*{p}':y='(ih-oh)/2'"
    if sh.clip and sh.full:
        src = ["-stream_loop", "-1", "-ss", f"{sh.offset:.3f}", "-t", f"{sec + 0.5:.3f}",
               "-i", str(sh.path)]
        graph = (f"[0:v]fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,"
                 f"crop={W}:{H},setsar=1,trim=end_frame={frames},setpts=PTS-STARTPTS,"
                 "format=yuv420p[v]")
        return ["ffmpeg", "-v", "error", "-y", *src, "-filter_complex", graph, "-map", "[v]",
                "-an", "-c:v", "libx264", "-threads", "4", "-preset", "veryfast", "-crf", "12",
                "-r", str(FPS), str(out)]
    if sh.clip:
        src = ["-stream_loop", "-1", "-ss", f"{sh.offset:.2f}", "-t", f"{sec + 0.5:.3f}",
               "-i", str(sh.path)]
        graph = (f"[0:v]fps={FPS},scale=1200:1200:force_original_aspect_ratio=increase,"
                 f"crop=1200:1200,setsar=1,split[c][d];[c]{_BG},{drift}[b];"
                 f"[d]crop={W}:{W}:x='(iw-ow)*{q}':y='(ih-oh)/2',"
                 "eq=contrast=1.05:saturation=1.1[f];")
    else:
        src = ["-loop", "1", "-framerate", str(FPS), "-t", f"{sec + 0.5:.3f}", "-i",
               str(sh.path)]
        z, x = (m.format(f=frames) for m in _MOVES[sh.move % len(_MOVES)])
        graph = (f"[0:v]split[c][d];[c]{_BG},{drift}[b];"
                 f"[d]scale=2160:2160:force_original_aspect_ratio=increase,crop=2160:2160,"
                 f"zoompan=z='{z}':d={frames}:s={W}x{W}:fps={FPS}"
                 f":x='{x}':y='ih/2-(ih/zoom/2)',setsar=1[f];")
    graph += (f"[b][f]overlay=0:{_IMAGE_Y}:shortest=1,trim=end_frame={frames},"
              "setpts=PTS-STARTPTS,format=yuv420p[v]")
    return ["ffmpeg", "-v", "error", "-y", *src, "-filter_complex", graph, "-map", "[v]",
            "-an", "-c:v", "libx264", "-threads", "4", "-preset", "veryfast", "-crf", "12", "-r", str(FPS),
            str(out)]


def final_args(shot_list: Path, audio: Path, ass: Path, fonts: Path | None,
               out: Path) -> list[str]:
    """The shots (concat list) with hard cuts + the ASS layer + the audio; H.264 + AAC."""
    ass_opt = f"ass='{ass}'" + (f":fontsdir='{fonts}'" if fonts else "")
    return ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(shot_list),
            "-i", str(audio), "-map", "0:v", "-map", "1:a", "-vf", f"{ass_opt},format=yuv420p",
            "-c:v", "libx264", "-threads", "4", "-preset", "medium", "-crf", "20", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)]


def render_video(shots: Sequence[Shot], audio: Path, ass: Path, fonts: Path | None,
                 out: Path, work: Path) -> Path:
    """Shot files one after another (frame counts from the running total, so the cuts
    stay on the audio's timeline), then the final pass."""
    work.mkdir(parents=True, exist_ok=True)
    listing, t, done = [], 0.0, 0
    for i, sh in enumerate(shots):
        t += sh.seconds
        frames = max(1, round(t * FPS) - done)
        done += frames
        part = work / f"shot{i:02d}.mp4"
        subprocess.run(shot_args(sh, frames, part), check=True, capture_output=True)
        listing.append(f"file '{part}'")
    shot_list = work / "shots.txt"
    shot_list.write_text("\n".join(listing) + "\n", encoding="utf-8")
    subprocess.run(final_args(shot_list, audio, ass, fonts, out), check=True,
                   capture_output=True)
    for i in range(len(shots)):
        (work / f"shot{i:02d}.mp4").unlink(missing_ok=True)
    return out



def probe(path: Path) -> dict[str, float]:
    """Duration, width, height, integrated loudness (LUFS) and true peak (dBTP)."""
    meta = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                           "stream=width,height:format=duration", "-of", "json", str(path)],
                          capture_output=True, text=True, check=True)
    info = json.loads(meta.stdout)
    loud = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af",
                           "ebur128=peak=true", "-f", "null", "-"], capture_output=True,
                          text=True, check=False)
    found = re.findall(r"I:\s+(-?[\d.]+) LUFS", loud.stderr)
    peak = re.findall(r"Peak:\s+(-?[\d.]+|-inf) dBFS", loud.stderr)
    stream = info["streams"][0]
    return {"duration": float(info["format"]["duration"]), "width": float(stream["width"]),
            "height": float(stream["height"]), "lufs": float(found[-1]) if found else 0.0,
            "true_peak": float(peak[-1]) if peak and peak[-1] != "-inf" else -99.0}


def check_render(stats: Mapping[str, float]) -> tuple[list[str], list[str]]:
    """(problems, warnings) of a rendered Short."""
    problems, warnings = [], []
    if (stats.get("width"), stats.get("height")) != (W, H):
        problems.append(f"boyut {stats.get('width')}x{stats.get('height')} ≠ {W}x{H}")
    d = stats.get("duration", 0.0)
    if not HARD_S[0] <= d <= HARD_S[1]:
        problems.append(f"süre {d:.1f} sn ({HARD_S[0]:.0f}–{HARD_S[1]:.0f} dışında)")
    elif not TARGET_S[0] <= d <= TARGET_S[1]:
        warnings.append(f"süre {d:.1f} sn (hedef {TARGET_S[0]:.0f}–{TARGET_S[1]:.0f})")
    lufs = stats.get("lufs", 0.0)
    if not LOUDNESS - 2 <= lufs <= LOUDNESS + 1.5:
        problems.append(f"ses yüksekliği {lufs:.1f} LUFS ({LOUDNESS:g} bekleniyor)")
    tp = stats.get("true_peak", -99.0)
    if tp > -0.3:
        problems.append(f"gerçek tepe {tp:.1f} dBTP (kırpılma riski)")
    elif tp > -1.0:
        warnings.append(f"gerçek tepe {tp:.1f} dBTP (≤ -1 hedef)")
    return problems, warnings



def contact_sheet(video: Path, out: Path, every_s: float = 3.0) -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf",
                    f"fps=1/{every_s:g},scale=270:-1,tile=6x3:padding=6:color=black",
                    "-frames:v", "1", str(out)], check=True)
    return out


# --- Modal side -------------------------------------------------------------------------------


def _voice(style: str | None = None, episode: str | None = None) -> Any:
    """The Shorts narrator of ``episode`` (voices.preset_for), or with ``style`` a
    :data:`voices.STORY_PRESETS` story reading."""
    from omnifacts import cli, tts, voices

    cfg = (voices.story_config(style) if style
           else voices.resolve_voices(None, cli.DEFAULT_LANGS, episode)["en"])
    return tts._Voice(cfg.voice, cfg.cache_id(), voices.make_synthesizer(cfg, "en"))


def cached_clip(work: Path, text: str, voice: Any) -> tuple[Path, list[Cue]] | None:
    from omnifacts import tts

    stem = tts._cache_stem(text, voice.voice, voice.engine_id)
    mp3, meta = work / f"{stem}.mp3", work / f"{stem}.json"
    if not (mp3.is_file() and mp3.stat().st_size > 0 and meta.is_file()):
        return None
    raw = json.loads(meta.read_text(encoding="utf-8"))
    return mp3, [(float(a), float(b), str(t)) for a, b, t in raw["cues"]]


def lines_dir(data: str, channel: str) -> Path:
    return Path(f"{data}{VOLUME_SHORTS}/{channel}/tts")


def missing_lines(texts: Sequence[str], work: Path, style: str | None = None,
                  episode: str | None = None) -> list[str]:
    voice = _voice(style, episode)
    return [t for t in dict.fromkeys(texts) if cached_clip(work, t, voice) is None]


def synthesize_lines(texts: Sequence[str], work: Path, style: str | None = None,
                     episode: str | None = None) -> int:
    """GPU: hook / CTA lines into the shared line cache (the item narration is reused)."""
    import asyncio

    from omnifacts import tts

    work.mkdir(parents=True, exist_ok=True)
    voice = _voice(style, episode)
    jobs = [(f"line{i}", "en", t) for i, t in enumerate(dict.fromkeys(texts))]
    asyncio.run(tts._synthesize_all(jobs, work, {"en": voice}))
    return len(jobs)


CLIP_MAX_BYTES = 90 * 1024 * 1024


def _clip_from_meta(path: Path, meta: Mapping[str, Any]) -> Clip:
    return Clip(path, str(meta["title"]), str(meta["author"]), str(meta["license"]),
                str(meta["source_url"]), float(meta["duration"]), meta.get("frame") == "full")


def _media_seconds(path: Path) -> float:
    proc = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                           "format=duration:stream=codec_type", "-of", "json", str(path)],
                          capture_output=True, text=True, check=False)
    try:
        info = json.loads(proc.stdout)
        return float(info["format"]["duration"]) if info.get("streams") else 0.0
    except (ValueError, KeyError, TypeError):
        return 0.0


def local_clip(name: str, root: Path | None = None) -> Clip:
    """Our own clip ``assets/clips/<name>.mp4`` (e.g. a Three.js render, tools/three3d) with
    its ``<name>.json`` credit (author, license, source_url; the texture's licence)."""
    root = Path(__file__).resolve().parents[2] / LOCAL_CLIPS if root is None else root
    video, meta_path = root / f"{name}.mp4", root / f"{name}.json"
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if not (video.is_file() and all(str(meta.get(k) or "").strip()
                                        for k in ("author", "license", "source_url"))):
            raise ValueError("mp4 ya da author/license/source_url eksik")
    except (OSError, ValueError) as exc:
        raise ShortsError(f"local:{name}: {exc}") from None
    seconds = float(meta.get("duration") or 0) or _media_seconds(video)
    return _clip_from_meta(video, {**meta, "title": f"local:{name}", "duration": seconds})


def fetch_clip(title: str, cache: Path) -> Clip:
    """One Commons video, licence-checked like the pictures (PD / CC0 / CC BY / CC BY-SA,
    a nameable author for CC), the ≤1080p WebM transcode, cached in ``cache``."""
    import hashlib
    import urllib.parse

    from omnifacts import assets

    m_local = _LOCAL_CLIP_RE.match(title)
    if m_local:
        return local_clip(m_local.group(1))
    key = hashlib.sha1(title.encode("utf-8")).hexdigest()[:16]
    video, meta_path = cache / f"{key}.webm", cache / f"{key}.json"
    if video.is_file() and meta_path.is_file():
        return _clip_from_meta(video, json.loads(meta_path.read_text(encoding="utf-8")))
    query = urllib.parse.urlencode({"action": "query", "titles": title, "prop": "videoinfo",
                                    "viprop": "url|derivatives|extmetadata", "format": "json",
                                    "formatversion": "2"})
    pages = assets._get_json(f"{assets.COMMONS_API}?{query}").get("query", {}).get("pages", [])
    if not pages or "videoinfo" not in pages[0]:
        raise ShortsError(f"{title}: Commons'ta yok")
    vi = pages[0]["videoinfo"][0]
    ext = vi.get("extmetadata", {})
    lic, why = assets.wikimedia_license_check(ext)
    if lic is None:
        raise ShortsError(f"{title}: {why}")
    author = assets.commons_author(ext, title)
    if not author and lic not in ("Public Domain", "CC0"):
        raise ShortsError(f"{title}: {assets.NO_ATTRIBUTION}")
    webm = [d for d in vi.get("derivatives", []) if "webm" in str(d.get("type", ""))
            and 720 <= int(d.get("height") or 0) <= 1080]
    src = min(webm, key=lambda d: int(d["height"]))["src"] if webm else str(vi["url"])
    cache.mkdir(parents=True, exist_ok=True)
    part = video.with_suffix(".part")
    part.write_bytes(assets.http_get(src, max_bytes=CLIP_MAX_BYTES))
    seconds = _media_seconds(part)
    if seconds < 4:
        part.unlink(missing_ok=True)
        raise ShortsError(f"{title}: video okunamadı")
    part.replace(video)
    meta = {"title": title, "author": author or "Wikimedia Commons", "license": lic,
            "source_url": str(vi.get("descriptionurl") or src), "duration": seconds}
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return _clip_from_meta(video, meta)


def fetch_clips(titles: Sequence[str], cache: Path,
                log: Callable[[str], None] = print) -> list[Clip]:
    """The usable clips; a clip that fails (licence, network, decode) is skipped: the
    Short then uses more of the item's pictures instead."""
    out = []
    for title in titles:
        try:
            out.append(fetch_clip(title, cache))
        except Exception as exc:  # noqa: BLE001 - footage is optional, never blocks a Short
            log(f"klip atlandı: {title}: {type(exc).__name__}: {exc}"[:300])
    return out


def assign_shots(bounds: Sequence[float], pictures: Sequence[Any], clips: Sequence[Clip],
                 variant: int = 0) -> list[tuple[Shot, str]]:
    """(shot, on-screen credit) per span of ``bounds``: with clips, real footage on every
    other shot (first one under the hook card), the pictures in between; each shot with
    another camera move / another part of the clip."""
    out: list[tuple[Shot, str]] = []
    k_clip = k_pic = 0
    full = bool(clips) and all(c.full for c in clips)
    for i, (a, b) in enumerate(zip(bounds, bounds[1:])):
        sec = b - a
        move = i + variant
        if full:  # our own 9:16 film: every shot, the clip time = the Short's time
            clip = clips[0]
            offset = a % clip.duration if clip.duration > 0 else 0.0
            out.append((Shot(clip.path, sec, True, round(offset, 3), move, True),
                        clip.credit_line))
        elif clips and i % 2 == 0:
            clip = clips[(k_clip + variant) % len(clips)]
            span = max(0.0, clip.duration - sec - 0.5)
            offset = (1.5 + 7.3 * (k_clip // len(clips)) + 2.9 * variant) % span if span else 0.0
            out.append((Shot(clip.path, sec, True, round(offset, 2), move), clip.credit_line))
            k_clip += 1
        else:
            pic = pictures[k_pic % len(pictures)]
            out.append((Shot(pic.path, sec, False, 0.0, move), pic.credit_line))
            k_pic += 1
    return out


def render_short(spec: Mapping[str, Any], episode: Any, *, parent_tts: Path, lines: Path,
                 images_root: Path, out: Path, tmp: Path,
                 clips_dir: Path | None = None) -> dict[str, Any]:
    """CPU: one Short into ``out`` (mp4, subs_en.srt, credits.txt, short_info.json)."""
    import zlib

    from omnifacts import cli, render
    from omnifacts.assets import fetch_image_sets
    from omnifacts.metadata import credits_section

    short = Short(**{**spec, "clips": tuple(spec.get("clips") or ()),
                     "skip_images": tuple(spec.get("skip_images") or ())})
    voice = _voice(episode=short.parent)
    seg = next(s for s in episode.segments() if s.key == short.segment)
    item = next(i for i in episode.items if i.rank == short.rank)
    narr = cached_clip(parent_tts, seg.text["en"], voice)
    if narr is None:
        raise ShortsError(f"{short.parent}/{short.segment}: uzun videonun ses önbelleği yok "
                          "(episode.json build'den sonra mı değişti?)")
    cut, item_cues = item_cut(narr[1], item.text["en"])
    voice_clips = []
    for kind, text in (("hook", short.hook), ("cta", short.cta)):
        got = cached_clip(lines, text, voice)
        if got is None:
            raise ShortsError(f"{short.id}: {kind} satırı seslendirilmemiş")
        voice_clips.append((kind, got[0], max(b for _, b, _ in got[1]) + 0.1, got[1]))
    voice_clips.insert(1, ("item", narr[0], cut + 0.15, item_cues))
    tmp.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    parts = assemble_audio(voice_clips, tmp / "voice.m4a", tmp, lead=LEAD_S)
    total = parts[-1].end + 0.6
    sets = fetch_image_sets(episode, images_root, per_segment=cli.IMAGES_PER_SEGMENT,
                            offline=True).get(short.segment, [])
    sets = [p for p in sets
            if not any(x.lower() in p.title.lower() for x in short.skip_images)]
    if not sets:
        raise ShortsError(f"{short.id}: görsel yok ({short.segment})")
    notes: list[str] = []
    footage = fetch_clips(short.clips, clips_dir, notes.append) \
        if short.clips and clips_dir is not None else []
    by_kind = {p.kind: p for p in parts}
    item_p, cta_p = by_kind["item"], by_kind["cta"]
    pauses = [(x[1] + y[0]) / 2 for x, y in zip(item_p.cues, item_p.cues[1:])
              if y[0] - x[1] >= 0.25]
    bounds = shot_bounds([0.0, item_p.start - GAP_S / 2, cta_p.start - GAP_S / 2, total],
                         pauses)
    shots = assign_shots(bounds, sets, footage, short.variant)
    credit_lines = [(a, b, credit) for (a, b), (_, credit)
                    in zip(zip(bounds, bounds[1:]), shots, strict=True)]
    look = short.look
    ass = build_ass(parts, short.hook, item.headline["en"], credit_lines, tmp / "short.ass",
                    look)
    seed = zlib.crc32(short.id.encode())
    audio = finish_audio(tmp / "voice.m4a", look, seed, sfx_times(parts, bounds),
                         tmp / "audio.m4a", tmp)
    fonts = render._flat_fonts(tmp / "fonts")
    video = out / f"omnifacts_{short.id}_main.mp4"
    render_video([s for s, _ in shots], audio, ass, fonts, video, tmp / "shots")
    (out / upload.CAPTIONS_FILE).write_text(srt_text(parts), encoding="utf-8")
    used_pics = [p for p in sets if any(s.path == p.path for s, _ in shots)]
    credits = credits_section(used_pics, "en") if used_pics else ""  # full-frame film: none
    used_clips = [c for c in footage if any(s.path == c.path for s, _ in shots)]
    if used_clips:
        credits += ("\n\n" if credits else "") + "Video credits:\n"
        credits += "\n".join(dict.fromkeys(
            f"• {c.author} ({c.license}): {c.source_url}" for c in used_clips))
    (out / CREDITS_FILE).write_text(credits, encoding="utf-8")
    stats = probe(video)
    problems, warnings = check_render(stats)
    info = {"id": short.id, "status": "failed" if problems else "ok", "stats": stats,
            "version": RENDER_VERSION, "problems": problems, "warnings": warnings + notes,
            "images": len(used_pics), "clips": len(used_clips), "shots": len(shots),
            "look": asdict(look), "spec": dict(spec),
            "rendered_at": schedule._iso(datetime.now(UTC))}
    (out / INFO_FILE).write_text(json.dumps(info, indent=2), encoding="utf-8")
    return info



def modal_build(channel: str, jobs: Sequence[tuple[Short, str]]) -> list[dict[str, Any]]:
    """Render ``(short, parent episode.json text)`` on Modal: hook/CTA lines missing from
    the cache on one GPU container, then the Shorts in parallel on CPU."""
    import modal

    from omnifacts import modal_app

    by_parent: dict[str, list[str]] = {}  # each parent keeps its own narrator preset
    for s, _ in jobs:
        by_parent.setdefault(s.parent, []).extend((s.hook, s.cta))
    results: list[dict[str, Any]] = []
    with modal.enable_output(), modal_app.app.run():
        missing = {p: m for p, texts in by_parent.items()
                   if (m := modal_app.short_lines_missing.remote(channel, texts, None, p))}
        if missing:
            print(f"GPU: {sum(map(len, missing.values()))} yeni satır seslendiriliyor", flush=True)
            if not modal_app.prefetch_models.remote().get("reference"):
                raise ShortsError("Modal volume'da referans ses yok (cloud setup)")
            for p, m in missing.items():
                modal_app.synthesize_short_lines.remote(channel, m, None, p)
        for r in modal_app.render_short.starmap(
                [(channel, text, asdict(s)) for s, text in jobs], order_outputs=False,
                return_exceptions=True):
            results.append(r if isinstance(r, dict) else {"status": "failed", "error": str(r)})
    return results


# --- commands ---------------------------------------------------------------------------------


@dataclass
class Context:
    console: Console
    plan_path: Path = PLAN_PATH
    state_path: Path = STATE_PATH
    queue_path: Path = schedule.QUEUE_PATH
    episodes_dir: Path = schedule.EPISODES_DIR
    now: Callable[[], datetime] = lambda: datetime.now(UTC)
    # (channel, short id) -> short_info.json dict or None
    read_info: Callable[[str, str], dict[str, Any] | None] | None = None
    fetch: Callable[[str, str, Path], None] | None = None  # (channel, id, dest dir)
    build: Callable[[str, Sequence[tuple[Short, str]]], list[dict[str, Any]]] = modal_build
    connect: schedule.Connect = schedule.default_connect
    sleep: Callable[[float], None] = __import__("time").sleep
    media_factory: upload.MediaFactory = upload.default_media


def _volume_dir(channel: str, short_id: str) -> str:
    return f"{VOLUME_SHORTS}/{channel}/{short_id}"


def _modal_info(channel: str, short_id: str) -> dict[str, Any] | None:
    from omnifacts import cloud

    raw = cloud.ModalBackend().read_bytes(f"{_volume_dir(channel, short_id)}/{INFO_FILE}")
    return json.loads(raw) if raw else None


def _modal_fetch(channel: str, short_id: str, dest: Path) -> None:
    from omnifacts import cloud

    backend = cloud.ModalBackend()
    entries = [e for e in backend.list_dir(_volume_dir(channel, short_id)) if not e.is_dir]
    if not entries:
        raise ShortsError(f"{short_id}: Modal'da render yok")
    for e in entries:
        backend.download(e.path if e.path.startswith("/") else f"/{e.path}",
                         dest / Path(e.path).name)


def _episode_text(ctx: Context, ep: str) -> str:
    return (ctx.episodes_dir / ep / "episode.json").read_text(encoding="utf-8")


def _fresh(info: Mapping[str, Any] | None, short: Short) -> bool:
    """Rendered, passed the checks, and from the same hook/title/item/clips/look as now
    (the spec comes back from JSON: tuples are lists there)."""
    return bool(info) and info.get("status") == "ok" \
        and json.loads(json.dumps(info.get("spec"))) == json.loads(json.dumps(asdict(short))) \
        and info.get("version") == RENDER_VERSION  # type: ignore[union-attr]


def with_look(short: Short, slot: datetime | None, fallback: int = 0) -> Short:
    """The Short with the look of its publish day (consecutive days never share one)."""
    from dataclasses import replace

    v = slot.date().toordinal() if slot is not None else fallback
    return replace(short, variant=v % len(LOOKS))


def ensure_rendered(ctx: Context, short: Short, batch: Sequence[Short]) -> dict[str, Any]:
    """The Short's render info; renders it (and the not yet rendered rest of ``batch``,
    sharing one GPU start) on Modal when it is missing or stale."""
    read = ctx.read_info or _modal_info
    info = read(CHANNEL, short.id)
    if info is not None and _fresh(info, short):
        return info
    todo = [short] + [s for s in dict.fromkeys(batch)
                      if s != short and not _fresh(read(CHANNEL, s.id), s)]
    ctx.console.info(f"Modal render: {', '.join(s.id for s in todo)}")
    for r in ctx.build(CHANNEL, [(s, _episode_text(ctx, s.parent)) for s in todo]):
        line = f"  {r.get('id', '?')}: {r.get('status')} {r.get('stats', '')} " \
               f"{'; '.join(r.get('problems', []) + r.get('warnings', []))} {r.get('error', '')}"
        ctx.console.info(line.rstrip())
    info = read(CHANNEL, short.id)
    if info is None or info.get("status") != "ok":
        raise ShortsError(f"{short.id}: render başarısız: "
                          f"{(info or {}).get('problems') or (info or {}).get('error') or '-'}")
    return info


def cmd_check(ctx: Context) -> int:
    plan = load_plan(ctx.plan_path)
    problems = validate_plan(plan, ctx.episodes_dir)
    for p in problems:
        ctx.console.error(p)
    ctx.console.info(f"{len(plan)} Short planda; {len(problems)} sorun.")
    return 1 if problems else 0


def cmd_next(ctx: Context, days: int, markdown: bool = False) -> int:
    plan = load_plan(ctx.plan_path)
    state, longq = load_queue(ctx.state_path), load_queue(ctx.queue_path)
    now = ctx.now()
    b = "- " if markdown else "• "
    lines = [("## " if markdown else "") + "Shorts — sıradakiler (17:00 UTC, TR 20:00)", ""]
    for it in state.items:
        when = it.when()
        if it.status == "scheduled" and when and when >= now:
            lines.append(f"{b}{when.date()} {it.episode} — {it.title} — zamanlandı "
                         f"({it.studio_url})")
    for s, slot in upcoming(plan, state, longq, now, days):
        lines.append(f"{b}{slot.date()} {s.id} — {s.title} — planlandı (tahmini)")
    if len(lines) == 2:
        lines.append("Sırada Short yok (uzun videosu yayında olan bölüm kalmadı ya da plan bitti).")
    ctx.console.info("\n".join(lines))
    return 0


def cmd_run(ctx: Context, *, dry_run: bool, only: str | None, out: Path | None) -> int:
    from omnifacts.episode import load_episode

    c = ctx.console
    plan = load_plan(ctx.plan_path)
    problems = validate_plan(plan, ctx.episodes_dir)
    if problems:
        raise ShortsError("plan hatalı: " + "; ".join(problems[:5]))
    state, longq = load_queue(ctx.state_path), load_queue(ctx.queue_path)
    now = ctx.now()
    nxt = [(with_look(s, slot), slot) for s, slot in upcoming(plan, state, longq, now, BATCH)]
    if only is not None:
        idx = next((i for i, s in enumerate(plan) if s.id == only), None)
        if idx is None:
            raise ShortsError(f"{only} planda yok")
        got = next((g for g in nxt if g[0].id == only), None)
        short, slot = got if got else (with_look(plan[idx], None, idx), None)
        batch: list[Short] = []
    else:
        if not nxt:
            c.info("Sırada Short yok (plan bitti ya da uzun videolar henüz yayında değil).")
            return 0
        short, slot = nxt[0]
        batch = [s for s, _ in nxt]
        if (slot.date() - now.date()).days > MAX_LEAD_DAYS and not dry_run:
            c.info(f"Sıradaki Short {short.id} {slot.date()} için; en fazla {MAX_LEAD_DAYS} gün "
                   "önce yüklenir, bugün yükleme yok.")
            return 0
    c.info(f"{short.id}: {short.title}" + (f" → {schedule._iso(slot)}" if slot else ""))
    info = ensure_rendered(ctx, short, batch if not dry_run else [])
    for w in info.get("warnings", []):
        c.warn(f"{short.id}: {w}")
    parent = _parents(longq).get(short.parent)
    if parent is None:
        raise ShortsError(f"{short.parent} henüz zamanlanmadı/yayınlanmadı; Short bekler")
    episode = load_episode(ctx.episodes_dir / short.parent)
    with tempfile.TemporaryDirectory(prefix=f"omnifacts-{short.id}-") as tmpd:
        work = out or Path(tmpd)
        work.mkdir(parents=True, exist_ok=True)
        (ctx.fetch or _modal_fetch)(CHANNEL, short.id, work)
        credits = (work / CREDITS_FILE).read_text(encoding="utf-8") \
            if (work / CREDITS_FILE).is_file() else ""
        write_metadata(short, episode, parent, credits, work)
        plan_up = upload.build_plan(work, publish_at=slot, now=now)
        plan_up.thumbnail = None  # Shorts: YouTube picks the frame
        for p in plan_up.problems:
            c.error(p)
        if dry_run:
            video = upload.find_video(work)
            stats = probe(video)
            bad, warn = check_render(stats)
            sheet = contact_sheet(video, work / "contact_sheet.png")
            c.info(f"DENEME: {video.name} {stats} ; sorun: {bad or '-'} ; uyarı: {warn or '-'}")
            c.info(f"Kontak sayfası: {sheet}")
            c.info((work / upload.METADATA_FILE).read_text(encoding="utf-8"))
            return 1 if (bad or plan_up.problems) else 0
        if slot is None:
            raise ShortsError(f"{short.id}: zaman yok (--id yalnızca --dry-run ile)")
        plan_up.raise_problems()
        youtube = ctx.connect(CHANNEL, c)
        item = Item(CHANNEL, short.id, "queued", added_at=schedule._iso(now), title=short.title)
        state.items.append(item)
        try:
            result = upload.run_upload(plan_up, youtube, c,
                                       expect_channel=upload.get_profile(CHANNEL).expect_channel,
                                       force=False, media_factory=ctx.media_factory,
                                       sleep=ctx.sleep)
        except QuotaError as exc:
            c.warn(f"{short.id}: {exc}; yarın tekrar.")
            return 0
        except Exception:
            partial = work / upload.RESULT_FILE
            if partial.is_file():  # the video exists: never upload it twice
                item.video_id = str(json.loads(partial.read_text(encoding="utf-8"))["video_id"])
                item.status = "held"
                item.uploaded_at = schedule._iso(now)
                item.note("yükleme yarıda kaldı; Studio'dan kontrol et", now)
                save_queue(ctx.state_path, state)
            raise
    item.status = "scheduled"
    item.video_id = str(result["video_id"])
    item.publish_at = schedule._iso(slot)
    item.uploaded_at = schedule._iso(now)
    item.note(f"Short, ana video {parent.video_id}", now)
    schedule.add_to_playlist(ctx, youtube, state, item)
    save_queue(ctx.state_path, state)
    c.info(f"{short.id} yüklendi → {item.studio_url} ; yayın {schedule._iso(slot)}")
    return 0


def main(argv: Sequence[str] | None = None, *, context: Context | None = None) -> int:
    p = argparse.ArgumentParser(prog="omnifacts shorts",
                                description="uzun bölümlerden dikey Shorts (docs/PUBLISH.md)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help=f"{PLAN_PATH} kontrolü (ücretsiz)")
    n = sub.add_parser("next", help="sıradaki Shorts (Türkçe)")
    n.add_argument("--days", type=int, default=7)
    n.add_argument("--markdown", action="store_true")
    r = sub.add_parser("run", help="gerekirse Modal'da render, sıradakini zamanlı yükle")
    r.add_argument("--dry-run", action="store_true",
                   help="render + kontrol + kontak sayfası; yükleme ve kayıt yok")
    r.add_argument("--id", default=None, help="yalnızca bu Short (ör. ep006-r01; --dry-run)")
    r.add_argument("--out", type=Path, default=None, help="indirilen dosyaların klasörü")
    args = p.parse_args(list(sys.argv[1:] if argv is None else argv))
    ctx = context or Context(console=Console())
    try:
        if args.cmd == "check":
            return cmd_check(ctx)
        if args.cmd == "next":
            return cmd_next(ctx, args.days, args.markdown)
        if args.id and not args.dry_run:
            raise ShortsError("--id yalnızca --dry-run ile kullanılır")
        return cmd_run(ctx, dry_run=args.dry_run, only=args.id, out=args.out)
    except (ShortsError, UploadError, schedule.ScheduleError) as exc:
        ctx.console.error(str(exc))
        return 1
    except Exception as exc:  # noqa: BLE001 - never a traceback (could hold secrets)
        ctx.console.error(f"beklenmeyen hata: {type(exc).__name__}: {ctx.console.redact(str(exc))}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
