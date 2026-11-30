"""Vertical Shorts cut from the long countdown episodes (docs/PUBLISH.md "Uzun bölümlerden kesilen Shorts").

One Short = one countdown item of a long episode, 1080x1920, ~30-45 s:

    hook question (new line, TTS once)  →  the item's narration (reused from the long
    video's TTS cache on the Modal volume, teaser cut off)  →  CTA (3 fixed lines,
    synthesized once and cached)

Burned-in karaoke captions and texts stay out of the Shorts UI (right 12 %, bottom 18 %),
an "OmniFacts" corner mark, an end card. Pictures: the item's licence-checked images
(``/images/<channel>/<ep>/``), credited on screen and in the description.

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
RENDER_VERSION = 2  # bump when the look changes: older renders are made again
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


class ShortsError(RuntimeError):
    """A problem the user can act on; shown as is."""


@dataclass(frozen=True)
class Short:
    id: str
    parent: str
    rank: int
    hook: str
    title: str

    @property
    def segment(self) -> str:
        return f"item{self.rank:02d}"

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
            out.append(Short(str(raw["id"]), str(raw["parent"]), int(raw["rank"]),
                             str(raw["hook"]).strip(), str(raw["title"]).strip()))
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
                   work: Path) -> list[Part]:
    """(kind, clip, seconds to keep, cues) → one loudness-normalised ``out`` (.m4a);
    parts with absolute times."""
    import wave

    from omnifacts import tts

    parts: list[Part] = []
    wav = work / "short.wav"
    offset = 0
    with wave.open(str(wav), "wb") as wf:
        wf.setnchannels(tts.CHANNELS)
        wf.setsampwidth(2)
        wf.setframerate(tts.SAMPLE_RATE)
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


def srt_text(parts: Sequence[Part]) -> str:
    from omnifacts import tts

    cues: list[Cue] = []
    for p in parts:
        cues += tts.split_cues(list(p.cues))
    return tts.format_srt(cues)


_CAPTION_BOTTOM = 0.80  # baseline at 80 % of the height: the bottom 18 % stays free
_MARGIN_L, _MARGIN_R = 70, 150  # right 12 % (130 px) reserved for the Shorts buttons
_IMAGE_Y = 280  # top of the 1080x1080 picture (top band: hook / headline)


def build_ass(parts: Sequence[Part], hook: str, headline: str,
              credit_lines: Sequence[tuple[float, float, str]], out: Path) -> Path:
    """Vertical ASS: hook question (top), headline during the item, karaoke captions of
    the item narration, the corner mark, on-screen image credits and the end card."""
    from omnifacts import captions as cap

    st = cap.STYLES["default"]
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
    event(0, item.start, "Top", "{\\fad(0,150)}" + lines_of(hook, 18))
    event(item.start, item.end + GAP_S, "Top",
          "{\\1c" + accent + "}" + lines_of(headline.upper(), 20))
    for s, e, text in credit_lines:
        event(s, e, "Credit", cap._escape(text))
    for cue in item.cues:
        for screen in cap.cue_events(cap.SrtCue(cue[0], cue[1], cue[2]), max_chars=18):
            flat = [w for line in screen for w in line]
            if flat and flat[-1].end > flat[0].start:
                event(flat[0].start, flat[-1].end, "Caption",
                      cap._event_text(screen, st, flat[0].start), layer=1)
    a, b, f = END_CARD
    event(cta.start, total, "End", "{\\fad(200,0)}" + a + "\\N{\\1c" + accent + "}" + b
          + "\\N{\\fs60\\1c" + white + "}" + f, layer=2)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


# --- video ------------------------------------------------------------------------------------


SHOT_S = 5.0  # a new framing about every 5 s keeps a Short moving (also with 1 picture)


def image_times(total: float, count: int, shot_s: float = SHOT_S) -> list[float]:
    """Seconds per shot: ``total`` split into ~``shot_s`` shots (at least ``count`` while each
    stays ≥ 3 s); the pictures repeat in turn with a different camera move."""
    n = max(1, int(total // shot_s), min(count, int(total // 3.0)))
    return [total / n] * n


# zoompan moves (z, x) for shot i % 4: in, out, pan right, pan left
_MOVES = (("1.0+0.12*on/{f}", "iw/2-(iw/zoom/2)"), ("1.12-0.12*on/{f}", "iw/2-(iw/zoom/2)"),
          ("1.18", "(iw-iw/zoom)*on/{f}"), ("1.18", "(iw-iw/zoom)*(1-on/{f})"))


def ffmpeg_args(images: Sequence[Path], seconds: Sequence[float], audio: Path, ass: Path,
                fonts: Path | None, out: Path) -> list[str]:
    """Blurred full-frame copy behind a slowly zooming square of each picture (Ken Burns),
    hard cuts, then the ASS layer; H.264 + AAC."""
    args = ["ffmpeg", "-v", "error", "-y"]
    chains = []
    for i, (img, sec) in enumerate(zip(images, seconds, strict=True)):
        frames = max(1, round(sec * FPS))
        args += ["-loop", "1", "-framerate", str(FPS), "-t", f"{sec:.3f}", "-i", str(img),
                 "-i", str(img)]
        bg, fg = 2 * i, 2 * i + 1
        z, x = (m.format(f=frames) for m in _MOVES[i % len(_MOVES)])
        chains.append(
            f"[{bg}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
            f"boxblur=40:2,eq=brightness=-0.18,setsar=1[b{i}];"
            f"[{fg}:v]scale=2160:2160:force_original_aspect_ratio=increase,crop=2160:2160,"
            f"zoompan=z='{z}':d={frames}:s={W}x{W}:fps={FPS}"
            f":x='{x}':y='ih/2-(ih/zoom/2)',setsar=1[f{i}];"
            f"[b{i}][f{i}]overlay=0:{_IMAGE_Y}:shortest=1,trim=end_frame={frames},setpts=PTS-STARTPTS"
            f"[s{i}]")
    n = len(images)
    ass_opt = f"ass='{ass}'" + (f":fontsdir='{fonts}'" if fonts else "")
    graph = ";".join(chains) + ";" + "".join(f"[s{i}]" for i in range(n)) \
        + f"concat=n={n}:v=1:a=0,format=yuv420p,{ass_opt}[v]"
    args += ["-i", str(audio), "-filter_complex", graph, "-map", "[v]", "-map", f"{2 * n}:a",
             "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-r", str(FPS),
             "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)]
    return args


def probe(path: Path) -> dict[str, float]:
    """Duration, width, height and integrated loudness (LUFS) of a rendered Short."""
    meta = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                           "stream=width,height:format=duration", "-of", "json", str(path)],
                          capture_output=True, text=True, check=True)
    info = json.loads(meta.stdout)
    loud = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af",
                           "ebur128", "-f", "null", "-"], capture_output=True, text=True,
                          check=False)
    found = re.findall(r"I:\s+(-?[\d.]+) LUFS", loud.stderr)
    stream = info["streams"][0]
    return {"duration": float(info["format"]["duration"]), "width": float(stream["width"]),
            "height": float(stream["height"]), "lufs": float(found[-1]) if found else 0.0}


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
    if not -18.5 <= lufs <= -13.5:
        problems.append(f"ses yüksekliği {lufs:.1f} LUFS (-16 ± 2 bekleniyor)")
    return problems, warnings


def contact_sheet(video: Path, out: Path, every_s: float = 3.0) -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf",
                    f"fps=1/{every_s:g},scale=270:-1,tile=6x3:padding=6:color=black",
                    "-frames:v", "1", str(out)], check=True)
    return out


# --- Modal side -------------------------------------------------------------------------------


def _voice(style: str | None = None) -> Any:
    """The Shorts narrator, or with ``style`` a :data:`voices.STORY_PRESETS` story reading."""
    from omnifacts import cli, tts, voices

    cfg = (voices.story_config(style) if style
           else voices.resolve_voices(None, cli.DEFAULT_LANGS)["en"])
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


def missing_lines(texts: Sequence[str], work: Path, style: str | None = None) -> list[str]:
    voice = _voice(style)
    return [t for t in dict.fromkeys(texts) if cached_clip(work, t, voice) is None]


def synthesize_lines(texts: Sequence[str], work: Path, style: str | None = None) -> int:
    """GPU: hook / CTA lines into the shared line cache (the item narration is reused)."""
    import asyncio

    from omnifacts import tts

    work.mkdir(parents=True, exist_ok=True)
    voice = _voice(style)
    jobs = [(f"line{i}", "en", t) for i, t in enumerate(dict.fromkeys(texts))]
    asyncio.run(tts._synthesize_all(jobs, work, {"en": voice}))
    return len(jobs)


def render_short(spec: Mapping[str, Any], episode: Any, *, parent_tts: Path, lines: Path,
                 images_root: Path, out: Path, tmp: Path) -> dict[str, Any]:
    """CPU: one Short into ``out`` (mp4, subs_en.srt, credits.txt, short_info.json)."""
    from omnifacts import cli, render
    from omnifacts.assets import fetch_image_sets
    from omnifacts.metadata import credits_section

    short = Short(**spec)
    voice = _voice()
    seg = next(s for s in episode.segments() if s.key == short.segment)
    item = next(i for i in episode.items if i.rank == short.rank)
    narr = cached_clip(parent_tts, seg.text["en"], voice)
    if narr is None:
        raise ShortsError(f"{short.parent}/{short.segment}: uzun videonun ses önbelleği yok "
                          "(episode.json build'den sonra mı değişti?)")
    cut, item_cues = item_cut(narr[1], item.text["en"])
    clips = []
    for kind, text in (("hook", short.hook), ("cta", short.cta)):
        got = cached_clip(lines, text, voice)
        if got is None:
            raise ShortsError(f"{short.id}: {kind} satırı seslendirilmemiş")
        clips.append((kind, got[0], max(b for _, b, _ in got[1]) + 0.1, got[1]))
    clips.insert(1, ("item", narr[0], cut + 0.15, item_cues))
    tmp.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    audio = tmp / "audio.m4a"
    parts = assemble_audio(clips, audio, tmp)
    total = parts[-1].end + 0.6
    sets = fetch_image_sets(episode, images_root, per_segment=cli.IMAGES_PER_SEGMENT,
                            offline=True).get(short.segment, [])
    if not sets:
        raise ShortsError(f"{short.id}: görsel yok ({short.segment})")
    seconds = image_times(total, len(sets))
    pics = [sets[i % len(sets)] for i in range(len(seconds))]
    credit_lines, t = [], 0.0
    for asset, sec in zip(pics, seconds, strict=True):
        credit_lines.append((t, t + sec, asset.credit_line))
        t += sec
    ass = build_ass(parts, short.hook, item.headline["en"], credit_lines, tmp / "short.ass")
    fonts = render._flat_fonts(tmp / "fonts")
    video = out / f"omnifacts_{short.id}_main.mp4"
    subprocess.run(ffmpeg_args([a.path for a in pics], seconds, audio, ass, fonts, video),
                   check=True, capture_output=True)
    (out / upload.CAPTIONS_FILE).write_text(srt_text(parts), encoding="utf-8")
    (out / CREDITS_FILE).write_text(credits_section(sets[:len(seconds)], "en"), encoding="utf-8")
    stats = probe(video)
    problems, warnings = check_render(stats)
    info = {"id": short.id, "status": "failed" if problems else "ok", "stats": stats,
            "version": RENDER_VERSION,
            "problems": problems, "warnings": warnings, "images": min(len(sets), len(seconds)),
            "spec": dict(spec), "rendered_at": schedule._iso(datetime.now(UTC))}
    (out / INFO_FILE).write_text(json.dumps(info, indent=2), encoding="utf-8")
    return info


def modal_build(channel: str, jobs: Sequence[tuple[Short, str]]) -> list[dict[str, Any]]:
    """Render ``(short, parent episode.json text)`` on Modal: hook/CTA lines missing from
    the cache on one GPU container, then the Shorts in parallel on CPU."""
    import modal

    from omnifacts import modal_app

    texts = [t for s, _ in jobs for t in (s.hook, s.cta)]
    results: list[dict[str, Any]] = []
    with modal.enable_output(), modal_app.app.run():
        missing = modal_app.short_lines_missing.remote(channel, texts)
        if missing:
            print(f"GPU: {len(missing)} yeni satır seslendiriliyor", flush=True)
            if not modal_app.prefetch_models.remote().get("reference"):
                raise ShortsError("Modal volume'da referans ses yok (cloud setup)")
            modal_app.synthesize_short_lines.remote(channel, missing)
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
    """Rendered, passed the checks, and from the same hook/title/item as the plan now."""
    return bool(info) and info.get("status") == "ok" \
        and info.get("spec") == asdict(short) and info.get("version") == RENDER_VERSION  # type: ignore[union-attr]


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
    nxt = upcoming(plan, state, longq, now, BATCH)
    if only is not None:
        short = next((s for s in plan if s.id == only), None)
        if short is None:
            raise ShortsError(f"{only} planda yok")
        got = next((g for g in nxt if g[0].id == only), None)
        slot = got[1] if got else None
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
