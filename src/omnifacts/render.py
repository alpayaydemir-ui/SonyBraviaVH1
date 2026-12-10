"""Silent video render: several moving backgrounds per segment, animated
overlays, a progress bar and (optionally) burned-in captions.

Timing contract: segment ``i`` starts at frame ``round(start_i * FPS)`` where
``start_i`` is the sum of the preceding durations, and the video has
``round(sum(durations) * FPS)`` frames. The audio track is aligned to these
starts, so transitions never shift them: an outgoing shot keeps moving for a
few frames past its own end, under the next shot, which transitions in
starting exactly at its own start.

Layers, bottom to top:

1. Backgrounds. A segment's images are spread evenly over its duration as
   *shots* of at most ``SHOT_MAX`` seconds (images repeat when there are too
   few). Every shot has its own motion (zoom in, zoom out, pan left/right/up/
   down by ``MOTION`` of the frame), sub-pixel smooth via ``perspective``.
   Shots inside a segment cross-fade; a new segment whips in (``smoothleft``).
2. The segment's overlay (transparent PNG): the badge pops and the title
   slides in during the first ``OVERLAY_IN`` s (pre-rendered frames, see
   :func:`overlay_animation`). On items the badge + headline lower third
   stays ``TITLE_HOLD`` s (the intro card ``INTRO_HOLD`` s), then cross-fades
   (``TITLE_FADE`` s) to the small ``#N`` corner tag, so the photo carries the
   rest of the segment. The remaining layer fades out over the last
   ``OVERLAY_OUT`` s.
3. Progress bar (``drawbox``) along the bottom edge with a tick per segment.
4. Captions (ASS, ``subtitles`` filter) - only when asked for (``build
   --captions``); always the top layer. By default nothing is burned in: the
   English SRT is uploaded to YouTube, so viewers can switch it off and dubbed
   languages are not covered by English text.

Speed: each segment is encoded by its own ffmpeg process (several in
parallel). Every chunk starts with an IDR frame and uses identical encoder
settings, so the chunks are joined losslessly (stream copy) at the end.
"""

from __future__ import annotations

import math
import os
import shutil
import subprocess
import tempfile
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from omnifacts.assets import ImageAsset
from omnifacts.episode import Episode

WIDTH, HEIGHT = 1920, 1080
FPS = 30
XFADE = 0.4  # seconds of transition at each shot start
TRANSITION = XFADE  # old name
SHOT_MAX = 10.0  # an image stays on screen at most this long
SHOT_MIN = 3.0  # extra images are only used while shots stay at least this long
MOTION = 0.14  # zoom / pan amount (share of the frame)
LEGACY_MOTION = 0.05  # gentle zoom for text cards (old signature without backgrounds)
MOTIONS: tuple[str, ...] = ("zoom_in", "pan_right", "zoom_out", "pan_up", "pan_left", "pan_down")
LEGACY_MOTIONS: tuple[str, ...] = ("zoom_in", "zoom_out")
SHOT_TRANSITION = "fade"  # between shots of one segment
SEGMENT_TRANSITION = "smoothleft"  # whip into a new segment
FADE_IN = 0.3  # fade from black at the very start
OVERLAY_IN = 0.4  # badge pop (0.6 -> 1.05 -> 1)
TITLE_IN = 0.3  # title slide from the left
OVERLAY_OUT = 0.3  # overlay fade-out at the segment end
TITLE_HOLD = 3.5  # s an item's badge + headline stay before the #N corner tag replaces them
INTRO_HOLD = 4.0  # s the intro (hook) title card stays
TITLE_FADE = 0.4  # cross-fade headline -> corner tag
PROGRESS_HEIGHT = 8  # px, along the bottom edge
PROGRESS_TRACK = "white@0.22"
PROGRESS_FILL = "0xFF8C1A"
PROGRESS_TICK = "0x090D2E@0.85"
CRF = 20
VIDEO_SUFFIXES = (".mp4", ".webm", ".mov")
VIDEO_FILENAME = "video_silent.mp4"
FONTS_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"
_STDERR_TAIL = 25  # lines of ffmpeg stderr kept in error messages

_ENCODE_ARGS: tuple[str, ...] = (
    "-c:v", "libx264", "-preset", "veryfast", "-crf", str(CRF),
    "-pix_fmt", "yuv420p", "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS),
    "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
    "-color_range", "tv",
)


class RenderError(RuntimeError):
    """ffmpeg is missing or failed; the message holds the end of its stderr."""


# --- frame and shot planning (pure) -------------------------------------------------------


@dataclass(frozen=True)
class SegmentFrames:
    key: str
    start: int  # first frame of the segment
    frames: int  # frames until the next segment starts
    fade_out: int  # frames the segment's last shot stays visible under the next segment

    @property
    def lifetime(self) -> int:
        return self.frames + self.fade_out


def plan_frames(keys: Sequence[str], durations: Mapping[str, float]) -> list[SegmentFrames]:
    """Map segment durations (seconds) onto the frame grid."""
    if not keys:
        raise ValueError("no segments to render")
    missing = [k for k in keys if k not in durations]
    extra = sorted(set(durations) - set(keys))
    if missing or extra:
        raise ValueError(f"durations do not match the segments: missing {missing}, extra {extra}")
    for key in keys:
        value = durations[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not math.isfinite(value) or value <= 0:
            raise ValueError(f"durations[{key!r}] must be a positive number, got {value!r}")

    bounds = [0]
    elapsed = 0.0
    for key in keys:
        elapsed += float(durations[key])
        bounds.append(round(elapsed * FPS))
    counts = [b - a for a, b in zip(bounds, bounds[1:])]
    for key, n in zip(keys, counts):
        if n < 1:
            raise ValueError(f"durations[{key!r}] is shorter than one frame at {FPS} fps")

    trans = round(XFADE * FPS)
    plan: list[SegmentFrames] = []
    for i, key in enumerate(keys):
        fade_out = min(trans, counts[i + 1]) if i + 1 < len(keys) else 0
        plan.append(SegmentFrames(key, bounds[i], counts[i], fade_out))
    return plan


@dataclass(frozen=True)
class Shot:
    key: str  # segment
    index: int  # shot number inside the segment
    image: Path
    start: int  # absolute first frame
    frames: int  # frames until the next shot starts
    tail: int  # extra frames under the next shot's transition
    motion: str
    transition: str  # how this shot enters ("" for the very first shot)

    @property
    def lifetime(self) -> int:
        return self.frames + self.tail


def shot_count(frames: int, images: int) -> int:
    """Shots in a segment of ``frames``: one per image while shots last at least
    ``SHOT_MIN`` s, and enough that none lasts longer than ``SHOT_MAX`` s."""
    seconds = frames / FPS
    n = max(1, min(images, int(seconds // SHOT_MIN)))
    return max(n, math.ceil(seconds / SHOT_MAX - 1e-9))


def plan_shots(plan: Sequence[SegmentFrames], backgrounds: Mapping[str, Sequence[Path]],
               *, motions: Sequence[str] = MOTIONS) -> list[list[Shot]]:
    """Shots per segment (same order as ``plan``). Images cycle in their given
    order; motions cycle over the whole video, so neighbours always differ."""
    trans = round(XFADE * FPS)
    raw: list[list[tuple[str, int, Path, int, int, str, str]]] = []
    m = 0
    for seg_i, seg in enumerate(plan):
        images = list(backgrounds.get(seg.key, ()))
        if not images:
            raise ValueError(f"no background for segment {seg.key!r}")
        n = shot_count(seg.frames, len(images))
        bounds = [seg.start + round(i * seg.frames / n) for i in range(n + 1)]
        shots = []
        for i in range(n):
            if seg_i == 0 and i == 0:
                transition = ""
            else:
                transition = SEGMENT_TRANSITION if i == 0 else SHOT_TRANSITION
            shots.append((seg.key, i, images[i % len(images)], bounds[i],
                          bounds[i + 1] - bounds[i], motions[m % len(motions)], transition))
            m += 1
        raw.append(shots)
    flat = [s for seg in raw for s in seg]
    out: list[list[Shot]] = []
    k = 0
    for seg_shots in raw:
        row = []
        for key, idx, img, start, frames, motion, transition in seg_shots:
            tail = min(trans, flat[k + 1][4]) if k + 1 < len(flat) else 0
            row.append(Shot(key, idx, img, start, frames, tail, motion, transition))
            k += 1
        out.append(row)
    return out


# --- filter graph ---------------------------------------------------------------------------


def _window(motion: str, p: str, amount: float) -> tuple[str, str, str]:
    """(left, top, zoom) expressions of the visible window at progress ``p``."""
    a = amount
    if motion == "zoom_in":
        z = f"(1+{a}*{p})"
        return f"(W/2-W/2/{z})", f"(H/2-H/2/{z})", z
    if motion == "zoom_out":
        z = f"(1+{a}*(1-{p}))"
        return f"(W/2-W/2/{z})", f"(H/2-H/2/{z})", z
    z = f"{1 + a}"
    free_x, free_y = f"(W-W/{z})", f"(H-H/{z})"
    if motion == "pan_right":
        return f"({free_x}*{p})", f"({free_y}/2)", z
    if motion == "pan_left":
        return f"({free_x}*(1-{p}))", f"({free_y}/2)", z
    if motion == "pan_down":
        return f"({free_x}/2)", f"({free_y}*{p})", z
    if motion == "pan_up":
        return f"({free_x}/2)", f"({free_y}*(1-{p}))", z
    raise ValueError(f"unknown motion {motion!r}")


def is_clip(path: Path) -> bool:
    """A video shot (an item's own ``local:`` clip, see ``visuals.item_clip``)."""
    return Path(path).suffix.lower() in VIDEO_SUFFIXES


def _shot_input(path: Path, first: int) -> tuple[str, ...]:
    """ffmpeg input args of a shot: a still loops, a clip starts ``first`` frames in and
    repeats if it is shorter than the shot."""
    if is_clip(path):
        return ("-ss", f"{first / FPS:.6f}", "-stream_loop", "-1", "-i", str(path))
    return ("-framerate", str(FPS), "-i", str(path))


def _shot_stream(src: str, out: str, *, frames: int, first: int, lifetime: int,
                 motion: str, amount: float, clip: bool = False) -> str:
    """Still image -> ``frames`` frames of its motion, starting at frame ``first``
    of the shot's ``lifetime``. ``perspective`` maps the visible window's corners
    to the output corners: sub-pixel smooth, no jitter. A ``clip`` (already seeked to
    ``first``) plays as it is: its own camera moves, no extra motion. It ends with ``fps``:
    newer ffmpeg leaves setpts/trim output without a frame rate, which xfade rejects."""
    if clip:
        return (
            f"[{src}]scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase"
            f":out_color_matrix=bt709:out_range=tv,crop={WIDTH}:{HEIGHT},format=yuv420p,"
            f"setsar=1,fps={FPS},settb=1/{FPS},setpts=N,trim=end_frame={frames},fps={FPS}[{out}]"
        )
    p = f"((in+{first})/{max(lifetime - 1, 1)})"
    left, top, z = _window(motion, p, amount)
    right, bottom = f"({left}+W/{z})", f"({top}+H/{z})"
    corners = {"x0": left, "y0": top, "x1": right, "y1": top,
               "x2": left, "y2": bottom, "x3": right, "y3": bottom}
    persp = ":".join(f"{k}='{v}'" for k, v in corners.items())
    return (
        f"[{src}]scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase"
        f":out_color_matrix=bt709:out_range=tv,crop={WIDTH}:{HEIGHT},format=yuv420p,setsar=1,"
        f"loop=loop={frames - 1}:size=1:start=0,settb=1/{FPS},setpts=N,fps={FPS},"
        f"perspective={persp}:interpolation=linear:eval=frame[{out}]"
    )


@dataclass
class ChunkJob:
    """ffmpeg inputs and filter graph for one segment (exactly ``frames`` frames)."""

    inputs: list[str] = field(default_factory=list)
    graph: str = ""
    frames: int = 0

    def add_input(self, *args: str) -> int:
        self.inputs.extend(args)
        return sum(1 for a in self.inputs if a == "-i") - 1


def progress_graph(src: str, out: str, *, start: int, total: int, ticks: Sequence[int]) -> str:
    """Progress bar along the bottom edge: a dim track, a fill that grows with the
    global frame number (``overlay`` evaluated per frame; ``drawbox`` sizes are
    fixed in ffmpeg 7) and a tick at every segment start."""
    y = HEIGHT - PROGRESS_HEIGHT
    ticks_ = "".join(
        f",drawbox=x={round(WIDTH * t / total) - 2}:y={y}:w=4:h={PROGRESS_HEIGHT}"
        f":color={PROGRESS_TICK}:t=fill" for t in ticks)
    return (
        f"color=c={PROGRESS_FILL}:s={WIDTH}x{PROGRESS_HEIGHT}:r={FPS},format=yuva420p,"
        f"settb=1/{FPS},setpts=N[{out}_fill];"
        f"[{src}]drawbox=x=0:y={y}:w=iw:h={PROGRESS_HEIGHT}:color={PROGRESS_TRACK}:t=fill"
        f"[{out}_track];"
        f"[{out}_track][{out}_fill]overlay=x='-overlay_w+main_w*(n+1+{start})/{total}'"
        f":y={y}:eval=frame:shortest=1:format=yuv420,format=yuv420p{ticks_}[{out}]"
    )


def chunk_job(plan: Sequence[SegmentFrames], shots: Sequence[Sequence[Shot]], index: int, *,
              amount: float = MOTION, overlay_frames: OverlayFrames | None = None,
              captions: str | None = None, fonts_dir: str | None = None) -> ChunkJob:
    """Inputs and filter graph for segment ``index``.

    ``overlay_frames``: the pre-rendered overlay animation (see
    :func:`overlay_animation`); ``captions``: ASS file
    name (relative to the ffmpeg working directory).
    """
    seg = plan[index]
    total = plan[-1].start + plan[-1].frames
    job = ChunkJob(frames=seg.frames)
    parts: list[str] = []
    # (label, start relative to the chunk, length, transition into it, overlap with previous)
    elements: list[tuple[str, int, str, int]] = []
    if index > 0 and shots[index - 1][-1].tail > 0:
        prev = shots[index - 1][-1]
        i = job.add_input(*_shot_input(prev.image, prev.frames))
        parts.append(_shot_stream(f"{i}:v", "e0", frames=prev.tail, first=prev.frames,
                                  lifetime=prev.lifetime, motion=prev.motion, amount=amount,
                                  clip=is_clip(prev.image)))
        elements.append(("e0", 0, "", 0))
    own = shots[index]
    for j, shot in enumerate(own):
        label = f"e{len(elements)}"
        length = shot.frames + (shot.tail if j < len(own) - 1 else 0)
        i = job.add_input(*_shot_input(shot.image, 0))
        parts.append(_shot_stream(f"{i}:v", label, frames=length, first=0,
                                  lifetime=shot.lifetime, motion=shot.motion, amount=amount,
                                  clip=is_clip(shot.image)))
        overlap = 0
        if elements:
            overlap = shots[index - 1][-1].tail if j == 0 else own[j - 1].tail
        elements.append((label, shot.start - seg.start, shot.transition, overlap))

    acc = elements[0][0]
    for n, (label, rel, transition, overlap) in enumerate(elements[1:], start=1):
        out = f"x{n}"
        if overlap > 0:
            parts.append(f"[{acc}][{label}]xfade=transition={transition or 'fade'}"
                         f":duration={overlap / FPS:.6f}:offset={rel / FPS:.6f}[{out}]")
        else:
            parts.append(f"[{acc}][{label}]concat=n=2:v=1:a=0[{out}]")
        acc = out
    chain = [f"trim=end_frame={seg.frames}", f"settb=1/{FPS}", "setpts=N"]
    if index == 0:
        chain.append(f"fade=t=in:st=0:d={FADE_IN}")
    parts.append(f"[{acc}]{','.join(chain)}[bg]")
    label = "bg"

    if overlay_frames is not None:
        ov = overlay_frames
        i = job.add_input("-framerate", str(FPS), "-start_number", "0", "-i", ov.pattern)
        # No in-place filters (fade, drawbox ...) after loop: its copies share one buffer.
        parts.append(
            f"[{i}:v]format=rgba,settb=1/{FPS},setpts=N,{ov.loop_filters()}"
            f"trim=end_frame={seg.frames},"
            f"scale=out_color_matrix=bt709:out_range=tv,format=yuva420p[ov]"
        )
        parts.append(f"[{label}][ov]overlay=0:0:format=yuv420:eof_action=pass,"
                     f"format=yuv420p[ovl]")
        label = "ovl"

    parts.append(progress_graph(label, "prog", start=seg.start, total=total,
                                ticks=[s.start for s in plan[1:]]))
    label = "prog"
    final = [f"setpts=N+{seg.start}"]
    if captions is not None:
        sub = f"subtitles=filename={captions}"
        if fonts_dir:
            sub += f":fontsdir={fonts_dir}"
        final.append(sub)
    final += ["setpts=PTS-STARTPTS", "setsar=1"]
    parts.append(f"[{label}]{','.join(final)}[vout]")
    job.graph = ";".join(parts)
    return job


def chunk_filtergraph(plan: Sequence[SegmentFrames], index: int) -> str:
    """Graph for segment ``index`` with one still per segment (old API, used in tests)."""
    shots = plan_shots(plan, {s.key: [Path(f"{s.key}.png")] for s in plan},
                       motions=LEGACY_MOTIONS)
    return chunk_job(plan, shots, index, amount=LEGACY_MOTION).graph


# --- overlay animation (pre-rendered with PIL) ------------------------------------------------


def _ease_out(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return 1.0 - (1.0 - x) ** 3


def pop_scale(t: float) -> float:
    """Badge scale at ``t`` seconds: 0.6 -> 1.05 (at 70 %) -> 1.0 at ``OVERLAY_IN``."""
    peak = 0.7 * OVERLAY_IN
    if t <= 0:
        return 0.6
    if t < peak:
        return 0.6 + 0.45 * _ease_out(t / peak)
    if t < OVERLAY_IN:
        return 1.05 - 0.05 * (t - peak) / (OVERLAY_IN - peak)
    return 1.0


def _with_alpha(img: Image.Image, factor: float) -> Image.Image:
    if factor >= 1.0:
        return img
    out = img.copy()
    out.putalpha(img.getchannel("A").point(lambda v: round(v * max(factor, 0.0))))
    return out


def _paste_offset(canvas: Image.Image, layer: Image.Image, x: int, y: int) -> None:
    """Alpha-composite ``layer`` at ``(x, y)`` (may be partly outside the canvas)."""
    left, top = max(x, 0), max(y, 0)
    right = min(x + layer.width, canvas.width)
    bottom = min(y + layer.height, canvas.height)
    if right <= left or bottom <= top:
        return
    crop = layer.crop((left - x, top - y, right - x, bottom - y))
    canvas.alpha_composite(crop, (left, top))


def _part_paths(overlay: Path) -> tuple[Path, Path] | None:
    badge = overlay.with_name(f"{overlay.stem}.badge.png")
    title = overlay.with_name(f"{overlay.stem}.title.png")
    return (badge, title) if badge.is_file() and title.is_file() else None


def _corner_path(overlay: Path) -> Path | None:
    corner = overlay.with_name(f"{overlay.stem}.corner.png")
    return corner if corner.is_file() else None


def _load_rgba(path: Path) -> Image.Image:
    with Image.open(path) as im:
        img = im.convert("RGBA")
    if img.size != (WIDTH, HEIGHT):
        img = img.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    return img


@dataclass(frozen=True)
class OverlayFrames:
    """Overlay animation files ``pattern`` (``count`` of them); file ``hold`` (the
    full layer) is shown ``repeats`` extra times and, when the title leaves
    early, file ``hold2`` (the layer after it, with the corner tag) ``repeats2``
    extra times."""

    pattern: str
    count: int
    hold: int
    repeats: int
    hold2: int = -1
    repeats2: int = 0

    @property
    def frames(self) -> int:
        return self.count + self.repeats + self.repeats2

    def sequence(self) -> list[int]:
        """File index shown at each output frame (what the ``loop`` filters produce)."""
        seq: list[int] = []
        for n in range(self.count):
            seq.append(n)
            if n == self.hold:
                seq += [n] * self.repeats
            if n == self.hold2:
                seq += [n] * self.repeats2
        return seq

    def loop_filters(self) -> str:
        """``loop`` filters (each followed by ``setpts=N,``) that expand the files."""
        out = ""
        if self.repeats > 0:
            out += f"loop=loop={self.repeats}:size=1:start={_loop_start(self.hold)},setpts=N,"
        if self.hold2 >= 0 and self.repeats2 > 0:
            # frame numbers after the first loop are shifted by its repeats
            index = self.hold2 + (self.repeats if self.hold2 > self.hold else 0)
            out += f"loop=loop={self.repeats2}:size=1:start={_loop_start(index)},setpts=N,"
        return out


def _loop_start(index: int) -> int:
    """``loop`` ``start`` value that repeats stream frame ``index``: ffmpeg (7.1)
    checks its frame counter after counting the frame, so ``start=s`` repeats
    frame ``s - 1`` (and ``start=0`` frame 0)."""
    return index + 1 if index > 0 else 0


def overlay_animation(overlay: Path, out_dir: Path, frames: int, *,
                      title_hold: float | None = None) -> OverlayFrames:
    """Write the overlay's animation for a segment of ``frames`` frames as
    ``out_dir/ov_000.png`` ...: entrance, the full layer (held, see
    :class:`OverlayFrames`) and a ``OVERLAY_OUT`` s fade-out.

    ``title_hold`` (seconds from the segment start, needs the badge/title
    layers): badge and title leave after it - a ``TITLE_FADE`` s cross-fade
    to ``<stem>.corner.png`` (the small ``#N`` tag) when that file exists -
    and the rest of the layer stays. Ignored when the segment is too short.

    With ``<stem>.badge.png`` and ``<stem>.title.png`` next to ``overlay``
    (full-frame layers holding only the badge / only the title) the badge pops
    (0.6 -> 1.05 -> 1, ``OVERLAY_IN`` s) and the title slides in from the left
    (``TITLE_IN`` s) while the rest fades in. Without them the whole layer
    slides in from the left and fades in.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    full = _load_rgba(overlay)
    parts = _part_paths(overlay)
    n_out = min(round(OVERLAY_OUT * FPS), frames // 3)
    n_frames = min(round((OVERLAY_IN if parts else TITLE_IN) * FPS), max(0, frames - n_out - 1))
    images: list[Image.Image] = []
    if parts is None:
        bbox = full.getchannel("A").getbbox()
        shift = (bbox[2] if bbox else WIDTH // 3) * 0.35 + 60
        for n in range(n_frames):
            t = n / FPS
            e = _ease_out(t / TITLE_IN)
            canvas = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
            _paste_offset(canvas, _with_alpha(full, min(1.0, t / (TITLE_IN * 0.6))),
                          round(-shift * (1 - e)), 0)
            images.append(canvas)
    else:
        badge, title = (_load_rgba(p) for p in parts)
        part_alpha = Image.new("L", (WIDTH, HEIGHT), 0)
        for layer in (badge, title):
            part_alpha.paste(255, (0, 0), layer.getchannel("A").point(lambda v: 255 if v else 0))
        rest = full.copy()
        rest_alpha = Image.composite(Image.new("L", full.size, 0), full.getchannel("A"),
                                     part_alpha)
        rest.putalpha(rest_alpha)
        bb = badge.getchannel("A").getbbox()
        badge_crop = badge.crop(bb) if bb else None
        tb = title.getchannel("A").getbbox()
        shift = (tb[2] if tb else WIDTH // 2) + 40
        for n in range(n_frames):
            t = n / FPS
            canvas = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
            _paste_offset(canvas, _with_alpha(rest, t / OVERLAY_IN), 0, 0)
            e = _ease_out(t / TITLE_IN)
            _paste_offset(canvas, _with_alpha(title, min(1.0, t / (TITLE_IN * 0.5))),
                          round(-shift * (1 - e)), 0)
            if badge_crop is not None and bb is not None:
                s = pop_scale(t)
                w = max(1, round(badge_crop.width * s))
                h = max(1, round(badge_crop.height * s))
                scaled = badge_crop.resize((w, h), Image.Resampling.BICUBIC)
                cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
                _paste_offset(canvas, _with_alpha(scaled, min(1.0, t / 0.1)),
                              round(cx - w / 2), round(cy - h / 2))
            images.append(canvas)
    hold = len(images)
    images.append(full)
    last = full
    repeats, hold2, repeats2 = -1, -1, 0
    n_fade = round(TITLE_FADE * FPS)
    hold_end = round(title_hold * FPS) if title_hold is not None else 0
    if parts is not None and title_hold is not None and hold < hold_end \
            and hold_end + n_fade + 1 + n_out <= frames:
        corner_path = _corner_path(overlay)
        corner = _load_rgba(corner_path) if corner_path is not None else None
        transient = badge.copy()
        transient.alpha_composite(title)
        repeats = hold_end - hold - 1
        for k in range(n_fade):
            f = (k + 1) / (n_fade + 1)
            canvas = rest.copy()
            canvas.alpha_composite(_with_alpha(transient, 1.0 - f))
            if corner is not None:
                canvas.alpha_composite(_with_alpha(corner, f))
            images.append(canvas)
        last = rest.copy()
        if corner is not None:
            last.alpha_composite(corner)
        hold2 = len(images)
        images.append(last)
    images += [_with_alpha(last, (n_out - 1 - k) / n_out) for k in range(n_out)]
    images = images[:frames]
    for old in out_dir.glob("ov_*.png"):
        old.unlink()
    for n, frame in enumerate(images):
        frame.save(out_dir / f"ov_{n:03d}.png", compress_level=1)
    if hold2 < 0:
        return OverlayFrames(str(out_dir / "ov_%03d.png"), len(images), hold,
                             max(0, frames - len(images)))
    return OverlayFrames(str(out_dir / "ov_%03d.png"), len(images), hold, repeats, hold2,
                         frames - len(images) - repeats)


def title_hold_for(kind: str) -> float | None:
    """How long badge + title stay on a segment of ``kind`` (None: whole segment)."""
    return {"item": TITLE_HOLD, "intro": INTRO_HOLD}.get(kind)


# --- ffmpeg ------------------------------------------------------------------------------------


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if exe is None:
        raise RenderError("ffmpeg not found on PATH (Debian/Ubuntu: apt install ffmpeg)")
    return exe


def run_ffmpeg(args: Sequence[str], *, what: str = "ffmpeg", cwd: Path | None = None) -> None:
    """Run ffmpeg; on failure raise :class:`RenderError` with its stderr tail."""
    cmd = [_ffmpeg(), "-hide_banner", "-nostdin", "-loglevel", "error", *args]
    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=False,
                          cwd=cwd)
    if proc.returncode != 0:
        lines = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        tail = "\n".join(lines[-_STDERR_TAIL:]) or "(no output)"
        raise RenderError(f"{what} failed (ffmpeg exit code {proc.returncode}):\n{tail}")


def _workers(jobs: int) -> int:
    # perspective uses ~1.5 cores and x264 the rest; 2 processes per 4 cores
    # keeps the machine busy without oversubscribing it.
    return max(1, min(jobs, (os.cpu_count() or 2) // 2))


def _plain_background(path: Path) -> Path:
    """Dark gradient for a segment without any background image."""
    if not path.exists():
        top, bottom = (9, 13, 46), (30, 22, 88)
        grad = Image.new("RGB", (1, HEIGHT))
        for y in range(HEIGHT):
            t = y / (HEIGHT - 1)
            grad.putpixel((0, y), tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)))
        grad.resize((WIDTH, HEIGHT)).save(path)
    return path


def _flat_fonts(dest: Path) -> Path | None:
    """libass reads ``fontsdir`` non-recursively: link every font into one folder."""
    fonts = sorted(p for p in FONTS_DIR.rglob("*") if p.suffix.lower() in (".ttf", ".otf"))
    if not fonts:
        return None
    dest.mkdir(parents=True, exist_ok=True)
    for i, font in enumerate(fonts):
        link = dest / f"{i:02d}_{font.name.replace('[', '_').replace(']', '_')}"
        try:
            link.symlink_to(font)
        except OSError:
            shutil.copyfile(font, link)
    return dest


def render_video(
    episode: Episode,
    durations: Mapping[str, float],
    out_dir: Path,
    *,
    backgrounds: Mapping[str, Sequence[Path]] | None = None,
    overlays: Mapping[str, Path] | None = None,
    captions: Path | None = None,
    images: Mapping[str, ImageAsset] | None = None,
) -> Path:
    """Render the silent video ``out_dir/video_silent.mp4``.

    H.264, yuv420p, 1920x1080, 30 fps; total length ``sum(durations)`` and
    segment starts on the frame grid (+-0.5 frame), so audio stays in sync.

    ``backgrounds``: segment key -> background images (1920x1080, credits
    already in them), shown as moving shots; a segment without any gets a
    plain gradient. ``overlays``: segment key -> transparent PNG layer
    (animated in and out; item and intro titles leave early, see
    :func:`title_hold_for`). ``captions``: optional ASS file burned in as the
    top layer (``None``, the pipeline default: no burned-in text).

    Old call (no ``backgrounds``): the text cards of
    ``visuals.render_cards(episode, out_dir, images=images)`` are the
    backgrounds (gentle zoom, so their text stays in frame).
    """
    out_dir = Path(out_dir)
    keys = [seg.key for seg in episode.segments()]
    plan = plan_frames(keys, durations)
    amount, motions = MOTION, MOTIONS
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / VIDEO_FILENAME

    with tempfile.TemporaryDirectory(prefix=".render-", dir=out_dir) as tmp_name:
        tmp = Path(tmp_name)
        if backgrounds is None:
            from omnifacts.visuals import render_cards  # P9 rewrites visuals: import lazily

            cards = render_cards(episode, out_dir, images=images)
            bgs: dict[str, list[Path]] = {k: [Path(cards[k])] for k in keys}
            amount, motions = LEGACY_MOTION, LEGACY_MOTIONS
        else:
            bgs = {}
            for key in keys:
                paths = [Path(p).resolve() for p in backgrounds.get(key, ())]
                bgs[key] = paths or [_plain_background(tmp / "plain.png")]
        shots = plan_shots(plan, bgs, motions=motions)

        kinds = {seg.key: seg.kind for seg in episode.segments()}
        ov_patterns: dict[str, OverlayFrames] = {}
        for seg in plan:
            ov = (overlays or {}).get(seg.key)
            if ov is not None:
                ov_patterns[seg.key] = overlay_animation(
                    Path(ov), tmp / "ov" / seg.key, seg.frames,
                    title_hold=title_hold_for(kinds[seg.key]))

        cap_name: str | None = None
        fonts: str | None = None
        if captions is not None:
            shutil.copyfile(captions, tmp / "captions.ass")
            cap_name = "captions.ass"
            fonts_dir = _flat_fonts(tmp / "fonts")
            fonts = "fonts" if fonts_dir else None

        chunks = [tmp / f"{i:02d}_{seg.key}.mp4" for i, seg in enumerate(plan)]

        def render_chunk(i: int) -> None:
            seg = plan[i]
            job = chunk_job(plan, shots, i, amount=amount,
                            overlay_frames=ov_patterns.get(seg.key),
                            captions=cap_name, fonts_dir=fonts)
            run_ffmpeg(
                ["-y", *job.inputs, "-filter_complex", job.graph, "-map", "[vout]",
                 "-frames:v", str(seg.frames), *_ENCODE_ARGS, "-an", "-f", "mp4",
                 str(chunks[i])],
                what=f"rendering segment {seg.key!r}", cwd=tmp,
            )

        pool = ThreadPoolExecutor(_workers(len(plan)))
        try:
            # Longest segments first: better packing on the worker pool.
            order = sorted(range(len(plan)), key=lambda i: -plan[i].frames)
            futures = [pool.submit(render_chunk, i) for i in order]
            for future in futures:
                future.result()  # re-raises the first RenderError
        finally:
            pool.shutdown(wait=True, cancel_futures=True)

        # The concat demuxer shifts each chunk by the previous chunks' length,
        # so frame timestamps stay exact; stream copy = no re-encode.
        listing = tmp / "chunks.txt"
        listing.write_text("".join(f"file '{c.name}'\n" for c in chunks), encoding="utf-8")
        part = tmp / "video.mp4"
        run_ffmpeg(
            ["-y", "-f", "concat", "-safe", "0", "-i", str(listing),
             "-map", "0:v", "-c", "copy", "-an", "-movflags", "+faststart", str(part)],
            what="joining the segment chunks",
        )
        part.replace(out)
    return out
