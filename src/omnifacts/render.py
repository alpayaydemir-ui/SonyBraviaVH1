"""Silent video render: one Ken Burns card per segment, short cross-fades.

Timing contract: segment ``i`` starts at frame ``round(start_i * FPS)`` where
``start_i`` is the sum of the preceding durations, and the video has
``round(sum(durations) * FPS)`` frames. The audio track is aligned to these
starts, so transitions never shift them: a card keeps zooming for a few
frames past its own end, under the next card, which fades in starting exactly
at its segment start.

Speed: the sub-pixel zoom (``perspective`` filter) is CPU heavy and mostly
single threaded, so each segment is encoded by its own ffmpeg process (several
in parallel). Every chunk starts with an IDR frame and uses identical encoder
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
from dataclasses import dataclass
from pathlib import Path

from omnifacts.episode import Episode
from omnifacts.visuals import HEIGHT, WIDTH, render_cards

FPS = 30
TRANSITION = 0.3  # seconds of cross-fade at each segment start
ZOOM = 0.05  # Ken Burns: 5% zoom over a card's lifetime
FADE_IN = 0.3  # fade from black at the very start
CRF = 20
VIDEO_FILENAME = "video_silent.mp4"
_STDERR_TAIL = 25  # lines of ffmpeg stderr kept in error messages

_ENCODE_ARGS: tuple[str, ...] = (
    "-c:v", "libx264", "-preset", "veryfast", "-crf", str(CRF),
    "-pix_fmt", "yuv420p", "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS),
    "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
    "-color_range", "tv",
)


class RenderError(RuntimeError):
    """ffmpeg is missing or failed; the message holds the end of its stderr."""


@dataclass(frozen=True)
class SegmentFrames:
    key: str
    start: int  # first frame of the segment
    frames: int  # frames until the next segment starts
    fade_out: int  # extra frames this card stays visible under the next fade-in

    @property
    def lifetime(self) -> int:
        """Frames this card is on screen, including the fade under the next one."""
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

    trans = round(TRANSITION * FPS)
    plan: list[SegmentFrames] = []
    for i, key in enumerate(keys):
        fade_out = min(trans, counts[i + 1]) if i + 1 < len(keys) else 0
        plan.append(SegmentFrames(key, bounds[i], counts[i], fade_out))
    return plan


def _card_stream(src: str, out: str, *, frames: int, first: int, lifetime: int,
                 zoom_in: bool) -> str:
    """Filter chain: still card -> ``frames`` frames of its Ken Burns zoom.

    The zoom follows the card's whole ``lifetime``; this chain renders frames
    ``first .. first+frames-1`` of it. ``perspective`` maps the corners of the
    visible window to the output corners: sub-pixel smooth, no jitter.
    """
    p = f"((in+{first})/{max(lifetime - 1, 1)})"
    z = f"(1+{ZOOM}*{p})" if zoom_in else f"(1+{ZOOM}*(1-{p}))"
    left, right = f"W/2-W/2/{z}", f"W/2+W/2/{z}"
    top, bottom = f"H/2-H/2/{z}", f"H/2+H/2/{z}"
    corners = {
        "x0": left, "y0": top, "x1": right, "y1": top,
        "x2": left, "y2": bottom, "x3": right, "y3": bottom,
    }
    persp = ":".join(f"{k}='{v}'" for k, v in corners.items())
    return (
        f"[{src}]scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,"
        f"loop=loop={frames - 1}:size=1:start=0,"
        f"settb=1/{FPS},setpts=N,fps={FPS},"
        f"perspective={persp}:interpolation=linear:eval=frame[{out}]"
    )


def chunk_filtergraph(plan: Sequence[SegmentFrames], index: int) -> str:
    """Filter graph for segment ``index`` alone (exactly ``frames`` frames).

    Input 0 is this segment's card; for ``index > 0`` input 1 is the previous
    card, whose zoom tail is cross-faded into this one.
    """
    seg = plan[index]
    parts = [_card_stream("0:v", "cur", frames=seg.frames, first=0, lifetime=seg.lifetime,
                          zoom_in=index % 2 == 0)]
    label = "cur"
    if index > 0 and plan[index - 1].fade_out > 0:
        prev = plan[index - 1]
        parts.append(_card_stream("1:v", "prev", frames=prev.fade_out, first=prev.frames,
                                  lifetime=prev.lifetime, zoom_in=(index - 1) % 2 == 0))
        parts.append(f"[prev][cur]xfade=transition=fade:duration={prev.fade_out / FPS:.6f}"
                     f":offset=0[mix]")
        label = "mix"
    if index == 0:
        parts.append(f"[{label}]fade=t=in:st=0:d={FADE_IN}[faded]")
        label = "faded"
    parts.append(f"[{label}]trim=end_frame={seg.frames},setsar=1[vout]")
    return ";".join(parts)


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if exe is None:
        raise RenderError("ffmpeg not found on PATH (Debian/Ubuntu: apt install ffmpeg)")
    return exe


def run_ffmpeg(args: Sequence[str], *, what: str = "ffmpeg") -> None:
    """Run ffmpeg; on failure raise :class:`RenderError` with its stderr tail."""
    cmd = [_ffmpeg(), "-hide_banner", "-nostdin", "-loglevel", "error", *args]
    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=False)
    if proc.returncode != 0:
        lines = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        tail = "\n".join(lines[-_STDERR_TAIL:]) or "(no output)"
        raise RenderError(f"{what} failed (ffmpeg exit code {proc.returncode}):\n{tail}")


def _render_chunk(plan: Sequence[SegmentFrames], index: int, cards: Mapping[str, Path],
                  out: Path) -> None:
    seg = plan[index]
    inputs = ["-framerate", str(FPS), "-i", str(cards[seg.key])]
    if index > 0:
        inputs += ["-framerate", str(FPS), "-i", str(cards[plan[index - 1].key])]
    run_ffmpeg(
        ["-y", *inputs, "-filter_complex", chunk_filtergraph(plan, index), "-map", "[vout]",
         "-frames:v", str(seg.frames), *_ENCODE_ARGS, "-an", "-f", "mp4", str(out)],
        what=f"rendering segment {seg.key!r}",
    )


def _workers(jobs: int) -> int:
    # perspective uses ~1.5 cores and x264 the rest; 2 processes per 4 cores
    # keeps the machine busy without oversubscribing it.
    return max(1, min(jobs, (os.cpu_count() or 2) // 2))


def render_video(episode: Episode, durations: Mapping[str, float], out_dir: Path) -> Path:
    """Render the silent video ``out_dir/video_silent.mp4``.

    H.264, yuv420p, 1920x1080, 30 fps. Each segment shows its card for
    ``durations[key]`` seconds; total length is ``sum(durations)`` and segment
    starts stay on the frame grid (+-0.5 frame), so audio stays in sync.
    (Re)writes the cards to ``out_dir/cards/`` as a side effect.
    """
    out_dir = Path(out_dir)
    keys = [seg.key for seg in episode.segments()]
    plan = plan_frames(keys, durations)
    cards = render_cards(episode, out_dir)
    out = out_dir / VIDEO_FILENAME

    with tempfile.TemporaryDirectory(prefix=".render-", dir=out_dir) as tmp_name:
        tmp = Path(tmp_name)
        chunks = [tmp / f"{i:02d}_{seg.key}.mp4" for i, seg in enumerate(plan)]
        pool = ThreadPoolExecutor(_workers(len(plan)))
        try:
            futures = [pool.submit(_render_chunk, plan, i, cards, chunks[i])
                       for i in range(len(plan))]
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
