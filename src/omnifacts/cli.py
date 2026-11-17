"""Command line interface: ``python -m omnifacts build <episode_dir>``.

Pipeline: load episode -> TTS tracks -> cards -> silent video -> thumbnail ->
mux (ffmpeg, video stream copied) -> metadata + UPLOAD.md.

Output layout (default ``out/<episode.id>/``)::

    omnifacts_<id>_main.mp4       video + EN audio (default) + ES/PT/TR streams
    omnifacts_<id>_<lang>.mp4     single-audio fallback per language
    audio_<lang>.m4a, subs_<lang>.srt   (from omnifacts.tts)
    thumbnail_en.png              (from omnifacts.visuals)
    metadata_<lang>.txt, UPLOAD.md
    build/                        cards and video_silent.mp4 (intermediate)
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, TypeVar

from omnifacts.episode import LANGS, Episode, load_episode
from omnifacts.metadata import UploadFiles, write_metadata, write_upload_guide

ISO639_2: dict[str, str] = {"en": "eng", "es": "spa", "pt": "por", "tr": "tur"}
STREAM_TITLES: dict[str, str] = {
    "en": "English",
    "es": "Español",
    "pt": "Português",
    "tr": "Türkçe",
}
MAIN_LANG = "en"


# --- pipeline step contracts (implemented by tts / visuals / render) ----------


class TracksLike(Protocol):
    @property
    def durations(self) -> dict[str, float]: ...
    @property
    def audio(self) -> dict[str, Path]: ...
    @property
    def srt(self) -> dict[str, Path]: ...
    @property
    def total(self) -> float: ...


class BuildTracks(Protocol):
    def __call__(
        self, episode: Episode, out_dir: Path, *, langs: tuple[str, ...] = ...
    ) -> TracksLike: ...


class RenderCards(Protocol):
    def __call__(self, episode: Episode, out_dir: Path) -> dict[str, Path]: ...


class RenderVideo(Protocol):
    def __call__(
        self, episode: Episode, durations: dict[str, float], out_dir: Path
    ) -> Path: ...


class MakeThumbnail(Protocol):
    def __call__(self, episode: Episode, out_dir: Path, *, lang: str = ...) -> Path: ...


@dataclass(frozen=True)
class Steps:
    build_tracks: BuildTracks
    render_cards: RenderCards
    render_video: RenderVideo
    make_thumbnail: MakeThumbnail


def default_steps() -> Steps:
    """The real implementations; imported lazily so ``--help`` works without them."""
    from omnifacts.render import render_video
    from omnifacts.tts import build_tracks
    from omnifacts.visuals import make_thumbnail, render_cards

    return Steps(build_tracks, render_cards, render_video, make_thumbnail)


# --- errors and progress -----------------------------------------------------


class StepError(RuntimeError):
    """A pipeline step failed; ``step`` names it for the user."""

    def __init__(self, step: str, cause: BaseException) -> None:
        super().__init__(f"{step}: {cause}")
        self.step = step
        self.cause = cause


T = TypeVar("T")

STEP_NAMES = (
    "load episode",
    "TTS tracks",
    "render cards",
    "render video",
    "thumbnail",
    "mux",
    "metadata",
)


def _run_step(index: int, name: str, func: Callable[[], T]) -> T:
    print(f"[{index}/{len(STEP_NAMES)}] {name} ...", flush=True)
    try:
        return func()
    except StepError:
        raise
    except Exception as exc:  # noqa: BLE001 - reported with the step name
        raise StepError(f"step {index}/{len(STEP_NAMES)} ({name})", exc) from exc


# --- mux -----------------------------------------------------------------------


class FfmpegError(RuntimeError):
    pass


def _ffmpeg(args: Sequence[str]) -> None:
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    except FileNotFoundError as exc:
        raise FfmpegError("ffmpeg not found in PATH") from exc
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-10:])
        raise FfmpegError(f"ffmpeg exited with {proc.returncode}: {tail}")


def mux(video: Path, audio: Sequence[tuple[str, Path]], out: Path) -> Path:
    """Copy ``video``'s stream and add one audio stream per ``(lang, file)``.

    The first audio stream is marked default, all are tagged with ISO 639-2
    language codes. Audio is copied if it is AAC (``.m4a``), else encoded to AAC.
    """
    if not audio:
        raise ValueError("mux needs at least one audio track")
    args: list[str] = ["-i", str(video)]
    for _, path in audio:
        args += ["-i", str(path)]
    args += ["-map", "0:v:0"]
    for i in range(len(audio)):
        args += ["-map", f"{i + 1}:a:0"]
    args += ["-c:v", "copy"]
    for i, (lang, path) in enumerate(audio):
        codec = "copy" if path.suffix.lower() in (".m4a", ".aac") else "aac"
        args += [
            f"-c:a:{i}", codec,
            f"-metadata:s:a:{i}", f"language={ISO639_2.get(lang, lang)}",
            f"-metadata:s:a:{i}", f"title={STREAM_TITLES.get(lang, lang)}",
            f"-disposition:a:{i}", "default" if i == 0 else "0",
        ]
    args += ["-movflags", "+faststart", str(out)]
    _ffmpeg(args)
    return out


# --- build ---------------------------------------------------------------------


@dataclass(frozen=True)
class BuildResult:
    out_dir: Path
    main_video: Path
    per_lang_videos: dict[str, Path]
    metadata: dict[str, Path]
    upload_guide: Path
    thumbnail: Path


def build(
    episode_dir: Path,
    *,
    out: Path | None = None,
    langs: Sequence[str] = LANGS,
    per_lang: bool = True,
    steps: Steps | None = None,
) -> BuildResult:
    """Run the whole pipeline; raises ``StepError`` naming the failed step."""
    langs = tuple(langs)
    episode = _run_step(1, STEP_NAMES[0], lambda: load_episode(episode_dir))
    out_dir = Path(out) if out is not None else Path("out") / episode.id
    work = out_dir / "build"
    work.mkdir(parents=True, exist_ok=True)
    if steps is None:
        try:
            steps = default_steps()
        except ImportError as exc:
            raise StepError("loading pipeline modules (tts/visuals/render)", exc) from exc
    s = steps

    tracks = _run_step(2, STEP_NAMES[1], lambda: s.build_tracks(episode, out_dir, langs=langs))
    _check_tracks(tracks, episode, langs)
    _run_step(3, STEP_NAMES[2], lambda: s.render_cards(episode, work))
    silent = _run_step(
        4, STEP_NAMES[3], lambda: s.render_video(episode, dict(tracks.durations), work)
    )
    thumb = _run_step(5, STEP_NAMES[4], lambda: s.make_thumbnail(episode, out_dir, lang="en"))

    def do_mux() -> tuple[Path, dict[str, Path]]:
        ordered = [MAIN_LANG, *(lang for lang in langs if lang != MAIN_LANG)]
        main = mux(
            silent,
            [(lang, tracks.audio[lang]) for lang in ordered],
            out_dir / f"omnifacts_{episode.id}_main.mp4",
        )
        singles: dict[str, Path] = {}
        if per_lang:
            for lang in langs:
                singles[lang] = mux(
                    silent,
                    [(lang, tracks.audio[lang])],
                    out_dir / f"omnifacts_{episode.id}_{lang}.mp4",
                )
        return main, singles

    main_video, singles = _run_step(6, STEP_NAMES[5], do_mux)

    def do_metadata() -> tuple[dict[str, Path], Path]:
        meta = write_metadata(episode, out_dir, durations=tracks.durations, langs=langs)
        files = UploadFiles(
            main_video=main_video.name,
            thumbnail=_rel(thumb, out_dir),
            metadata={lang: p.name for lang, p in meta.items()},
            audio={lang: _rel(tracks.audio[lang], out_dir) for lang in langs},
            srt={lang: _rel(p, out_dir) for lang, p in tracks.srt.items() if lang in langs},
            per_lang_video={lang: p.name for lang, p in singles.items()},
        )
        return meta, write_upload_guide(episode, out_dir, files)

    meta, guide = _run_step(7, STEP_NAMES[6], do_metadata)
    return BuildResult(out_dir, main_video, singles, meta, guide, thumb)


def _rel(path: Path, base: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(base.resolve()))
    except ValueError:
        return str(path)


def _check_tracks(tracks: TracksLike, episode: Episode, langs: Sequence[str]) -> None:
    problems: list[str] = []
    missing_audio = [lang for lang in langs if lang not in tracks.audio]
    if missing_audio:
        problems.append(f"no audio for {', '.join(missing_audio)}")
    missing_dur = [s.key for s in episode.segments() if s.key not in tracks.durations]
    if missing_dur:
        problems.append(f"no duration for {', '.join(missing_dur)}")
    if problems:
        raise StepError(
            f"step 2/{len(STEP_NAMES)} ({STEP_NAMES[1]})",
            ValueError("; ".join(problems)),
        )


# --- argument parsing ------------------------------------------------------------


def _parse_langs(value: str) -> tuple[str, ...]:
    langs = tuple(dict.fromkeys(v.strip() for v in value.split(",") if v.strip()))
    unknown = [lang for lang in langs if lang not in LANGS]
    if unknown:
        raise argparse.ArgumentTypeError(
            f"unknown language(s): {', '.join(unknown)} (choose from {','.join(LANGS)})"
        )
    if MAIN_LANG not in langs:
        raise argparse.ArgumentTypeError(f"'{MAIN_LANG}' is required (main audio track)")
    return langs


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="omnifacts", description="OmniFacts video pipeline")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="build videos, audio, subtitles and YouTube metadata")
    b.add_argument("episode_dir", type=Path, help="folder containing episode.json")
    b.add_argument("--out", type=Path, default=None, help="output folder (default: out/<id>/)")
    b.add_argument(
        "--langs",
        type=_parse_langs,
        default=LANGS,
        help=f"comma-separated languages (default: {','.join(LANGS)}); must include en",
    )
    b.add_argument(
        "--no-per-lang",
        dest="per_lang",
        action="store_false",
        help="skip the single-audio omnifacts_<id>_<lang>.mp4 fallback files",
    )
    return parser


def main(argv: Sequence[str] | None = None, *, steps: Steps | None = None) -> int:
    args = make_parser().parse_args(argv)
    if args.command == "build":
        try:
            result = build(
                args.episode_dir,
                out=args.out,
                langs=args.langs,
                per_lang=args.per_lang,
                steps=steps,
            )
        except StepError as exc:
            print(f"error in {exc.step}: {exc.cause}", file=sys.stderr)
            return 1
        _print_summary(result)
        return 0
    return 2  # pragma: no cover - argparse rejects unknown commands


def _print_summary(result: BuildResult) -> None:
    print(f"done -> {result.out_dir}")
    print(f"  upload:    {result.main_video.name}")
    for lang, path in result.per_lang_videos.items():
        print(f"  fallback:  {path.name} ({lang})")
    print(f"  guide:     {result.upload_guide.name}")
