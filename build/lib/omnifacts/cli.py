"""Command line interface: ``python -m omnifacts build <episode_dir>``.

Pipeline (English only by default; es/pt come from YouTube auto-dubbing)::

    load episode -> image sets (assets.fetch_image_sets) -> TTS -> music mix
    -> visuals (visuals.render_backgrounds + render_overlays, style from
       --style or styles.style_for_topic) -> captions (captions.build_ass,
       only with --captions) -> render (render.render_video(backgrounds=, overlays=, captions=))
    -> thumbnail -> mux (ffmpeg, video stream copied) -> metadata + UPLOAD.md

Modules or functions that are not available yet fall back to the previous
implementation (one photo per segment, plain cards, no burned-in captions)
with a warning.

Output layout (default ``out/<episode.id>/``)::

    omnifacts_<id>_main.mp4       video + one audio stream per --langs (default: EN only)
    omnifacts_<id>_<lang>.mp4     single-audio fallback per language (multi-language mode)
    audio_<lang>.m4a              narration + music
    subs_<lang>.srt               (from omnifacts.tts)
    thumbnail_en.png              (from omnifacts.visuals)
    metadata_<lang>.txt           title/description/tags (default: metadata_en.txt)
    translations_<lang>.txt       translated title/description for YouTube Studio
    UPLOAD.md
    images/                       photos + credits.json (from omnifacts.assets)
    build/                        dry narration, tts cache, music bed, layers,
                                  subs_en.ass (--captions only), video_silent.mp4

``python -m omnifacts trends "<topic>"`` runs :mod:`omnifacts.trends`;
``python -m omnifacts upload OUT_DIR`` runs :mod:`omnifacts.upload`;
``schedule …`` / ``cloud …`` / ``check …`` run :mod:`omnifacts.schedule`,
:mod:`omnifacts.cloud` and :mod:`omnifacts.check` (imported lazily: a missing
module or dependency gives a short error, not a traceback).
"""

from __future__ import annotations

import argparse
import dataclasses
import importlib
import inspect
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, TypeVar

from omnifacts.episode import LANGS, Episode, load_episode
from omnifacts.metadata import (
    UploadFiles,
    write_metadata,
    write_translations,
    write_upload_guide,
)
from omnifacts.voices import ENGINES, VoiceConfig

if TYPE_CHECKING:
    from omnifacts.assets import ImageAsset

Images = Mapping[str, "ImageAsset"]
ImageSets = Mapping[str, Sequence["ImageAsset"]]

ISO639_2: dict[str, str] = {"en": "eng", "es": "spa", "pt": "por", "tr": "tur"}
STREAM_TITLES: dict[str, str] = {
    "en": "English",
    "es": "Español",
    "pt": "Português",
    "tr": "Türkçe",
}
MAIN_LANG = "en"
DEFAULT_LANGS: tuple[str, ...] = (MAIN_LANG,)
IMAGES_PER_SEGMENT = 4


# --- pipeline step contracts (implemented by tts / visuals / render ...) ------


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
        self,
        episode: Episode,
        out_dir: Path,
        *,
        langs: Sequence[str] = ...,
        voices: Mapping[str, VoiceConfig] | None = ...,
    ) -> TracksLike: ...


class RenderVideo(Protocol):
    """Legacy renderer: one card (optionally over one photo) per segment."""

    def __call__(
        self,
        episode: Episode,
        durations: Mapping[str, float],
        out_dir: Path,
        *,
        images: Images | None = ...,
    ) -> Path: ...


class RenderLayers(Protocol):
    """New renderer: ``render.render_video(backgrounds=, overlays=, captions=)``."""

    def __call__(
        self,
        episode: Episode,
        durations: Mapping[str, float],
        out_dir: Path,
        *,
        backgrounds: Any,
        overlays: Any,
        captions: Any,
    ) -> Path: ...


class MakeThumbnail(Protocol):
    def __call__(
        self, episode: Episode, out_dir: Path, *, lang: str = ..., images: Images | None = ...
    ) -> Path: ...


class FetchImages(Protocol):
    def __call__(
        self, episode: Episode, out_dir: Path, *, offline: bool = ...
    ) -> Mapping[str, ImageAsset]: ...


class FetchImageSets(Protocol):
    def __call__(
        self, episode: Episode, out_dir: Path, *, per_segment: int = ...
    ) -> ImageSets: ...


class RenderBackgrounds(Protocol):
    def __call__(self, images: Any, episode: Episode, out_dir: Path, *, style: str) -> Any: ...


class RenderOverlays(Protocol):
    def __call__(self, episode: Episode, out_dir: Path, *, style: str) -> Any: ...


class BuildAss(Protocol):
    """``captions.build_ass``; its caption style is separate from the visual style,
    so the default caption style is used."""

    def __call__(self, srt: Path, out: Path) -> Path: ...


def _no_images(episode: Episode, out_dir: Path, *, offline: bool = False) -> dict[str, ImageAsset]:
    return {}


@dataclass(frozen=True)
class Steps:
    """The pipeline functions. The optional ones are the new layered pipeline;
    when one is ``None`` the build falls back to the legacy step and warns."""

    build_tracks: BuildTracks
    render_video: RenderVideo  # legacy (cards, ``images=``)
    make_thumbnail: MakeThumbnail
    fetch_images: FetchImages = field(default=_no_images)  # legacy: one photo per segment
    fetch_image_sets: FetchImageSets | None = None
    render_backgrounds: RenderBackgrounds | None = None
    render_overlays: RenderOverlays | None = None
    render_layers: RenderLayers | None = None
    build_ass: BuildAss | None = None
    style_for_topic: Callable[[str], str] | None = None  # topic -> style name
    check_style: Callable[[str], object] | None = None  # raises ValueError for a bad name
    thumbnail_style: bool = False  # make_thumbnail accepts ``style=``


def _accepts(func: Callable[..., Any], name: str) -> bool:
    """Whether ``func`` takes a keyword argument ``name``."""
    try:
        params = inspect.signature(func).parameters
    except (TypeError, ValueError):
        return False
    return name in params or any(p.kind is p.VAR_KEYWORD for p in params.values())


def default_steps() -> Steps:
    """The real implementations, imported lazily so ``--help`` works without them.

    Functions of the new pipeline that do not exist yet are left ``None``.
    """
    from omnifacts import assets, render, tts, visuals

    try:
        from omnifacts import captions as captions_mod
    except ImportError:
        captions_mod = None  # type: ignore[assignment]
    try:
        from omnifacts import styles as styles_mod
    except ImportError:
        styles_mod = None  # type: ignore[assignment]

    render_video: Any = render.render_video
    make_thumbnail: Any = visuals.make_thumbnail
    return Steps(
        build_tracks=tts.build_tracks,
        render_video=render_video,
        make_thumbnail=make_thumbnail,
        fetch_images=getattr(assets, "fetch_images", _no_images),
        fetch_image_sets=getattr(assets, "fetch_image_sets", None),
        render_backgrounds=getattr(visuals, "render_backgrounds", None),
        render_overlays=getattr(visuals, "render_overlays", None),
        render_layers=render_video if _accepts(render_video, "backgrounds") else None,
        build_ass=getattr(captions_mod, "build_ass", None),
        style_for_topic=getattr(styles_mod, "style_for_topic", None),
        check_style=getattr(styles_mod, "get_style", None),
        thumbnail_style=_accepts(make_thumbnail, "style"),
    )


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
    "images",
    "TTS tracks",
    "music",
    "visuals",
    "captions",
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


def _warn(message: str) -> None:
    print(f"  warning: {message}", file=sys.stderr, flush=True)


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

MusicChoice = str | Path  # "auto", "none" or a royalty-free audio file


@dataclass(frozen=True)
class BuildResult:
    out_dir: Path
    main_video: Path
    per_lang_videos: dict[str, Path]
    metadata: dict[str, Path]
    upload_guide: Path
    thumbnail: Path
    audio: dict[str, Path] = field(default_factory=dict)  # final (mixed) tracks
    dry_audio: dict[str, Path] = field(default_factory=dict)  # narration only, in build/
    images: dict[str, list[ImageAsset]] = field(default_factory=dict)
    music: str = "none"  # human-readable description of the music bed
    translations: dict[str, Path] = field(default_factory=dict)
    captions: Path | None = None  # burned-in .ass subtitles (layered renderer only)
    layered: bool = False  # True: new backgrounds/overlays renderer, False: legacy cards
    warnings: list[str] = field(default_factory=list)  # fallbacks taken


def build(
    episode_dir: Path,
    *,
    out: Path | None = None,
    langs: Sequence[str] = DEFAULT_LANGS,
    per_lang: bool = True,
    steps: Steps | None = None,
    music: MusicChoice = "auto",
    voices: Mapping[str, VoiceConfig] | None = None,
    images: bool = True,
    captions: bool = False,
    style: str | None = None,
) -> BuildResult:
    """Run the whole pipeline; raises ``StepError`` naming the failed step.

    ``langs``: narration languages; default English only (one audio stream).
    More languages (legacy mode) need narration for them in the episode.
    ``music``: ``"auto"`` synthesizes a bed whose mood follows the topic,
    ``"none"`` keeps the dry narration, a path is looped under the narration.
    ``voices`` overrides narrators per language (merged over the defaults).
    ``images=False`` skips the image search; ``captions=True`` burns the English
    captions into the video (off by default: YouTube auto-dubbing, viewers turn
    the uploaded ``subs_en.srt`` on/off themselves); ``style`` names a visual style (default:
    ``styles.style_for_topic(episode.topic)``).
    """
    langs = tuple(dict.fromkeys(langs))
    warnings: list[str] = []

    def warn(message: str) -> None:
        warnings.append(message)
        _warn(message)

    if steps is None:
        try:
            steps = default_steps()
        except ImportError as exc:
            raise StepError("loading pipeline modules (tts/visuals/render)", exc) from exc
    s = steps

    def do_load() -> tuple[Episode, str | None]:
        ep = load_episode(episode_dir)
        missing = [lang for lang in langs if lang not in ep.narration_langs]
        if missing:
            raise ValueError(
                f"no narration for {', '.join(missing)} in this episode (narration: "
                f"{', '.join(ep.narration_langs)}); es/pt audio comes from YouTube "
                "auto-dubbing, build with --langs en"
            )
        return ep, _pick_style(s, ep, style, warn)

    episode, style_obj = _run_step(1, STEP_NAMES[0], do_load)
    out_dir = Path(out) if out is not None else Path("out") / episode.id
    work = out_dir / "build"
    work.mkdir(parents=True, exist_ok=True)

    def do_images() -> dict[str, list[ImageAsset]]:
        if not images:
            print("  skipped (--no-images): plain backgrounds", flush=True)
            return {}
        try:
            if s.fetch_image_sets is not None:
                found = {k: list(v) for k, v in
                         s.fetch_image_sets(episode, out_dir,
                                            per_segment=IMAGES_PER_SEGMENT).items() if v}
            else:
                warn("assets.fetch_image_sets not available; falling back to "
                     "fetch_images (one photo per segment)")
                found = {k: [v] for k, v in s.fetch_images(episode, out_dir).items()}
        except Exception as exc:  # noqa: BLE001 - images are optional
            warn(f"image search failed ({exc}); continuing without images")
            return {}
        wanted = [seg.key for seg in episode.segments() if seg.kind not in ("outro", "hook")]
        if not found:
            warn("no usable images found (offline?); continuing with plain backgrounds")
        else:
            missing = [key for key in wanted if key not in found]
            total = sum(len(v) for v in found.values())
            print(f"  {total} image(s) for {len(found)} segment(s)"
                  + (f"; none for {', '.join(missing)}" if missing else ""), flush=True)
        return found

    image_sets = _run_step(2, STEP_NAMES[1], do_images)
    first_images: dict[str, ImageAsset] = {k: v[0] for k, v in image_sets.items()}
    img_arg: Images | None = first_images or None
    tracks = _run_step(
        3, STEP_NAMES[2], lambda: s.build_tracks(episode, work, langs=langs, voices=voices)
    )
    _check_tracks(tracks, episode, langs)

    def do_music() -> tuple[dict[str, Path], str]:
        final = {lang: out_dir / f"audio_{lang}.m4a" for lang in langs}
        for lang in langs:  # subtitles next to the final audio
            src = Path(tracks.srt[lang]) if lang in tracks.srt else None
            if src is not None and src.resolve() != (out_dir / src.name).resolve():
                shutil.copyfile(src, out_dir / src.name)
        return _add_music(episode, tracks, final, work, music)

    final_audio, music_desc = _run_step(4, STEP_NAMES[3], do_music)

    def do_visuals() -> tuple[Any, Any] | None:
        missing = [name for name, fn in (
            ("visuals.render_backgrounds", s.render_backgrounds),
            ("visuals.render_overlays", s.render_overlays),
            ("render.render_video(backgrounds=, overlays=, captions=)", s.render_layers),
        ) if fn is None]
        if style_obj is None:
            missing.append("styles (style_for_topic / --style)")
        if missing or s.render_backgrounds is None or s.render_overlays is None \
                or style_obj is None:
            warn(f"{', '.join(missing)} not available; falling back to legacy cards")
            return None
        backgrounds = s.render_backgrounds(image_sets, episode, work, style=style_obj)
        overlays = s.render_overlays(episode, work, style=style_obj)
        return backgrounds, overlays

    layers = _run_step(5, STEP_NAMES[4], do_visuals)

    def do_captions() -> Path | None:
        if not captions:
            (work / f"subs_{MAIN_LANG}.ass").unlink(missing_ok=True)  # stale opt-in run
            print(f"  skipped: not burned in (subs_{MAIN_LANG}.srt is uploaded to YouTube; "
                  "--captions burns it in)", flush=True)
            return None
        if layers is None:
            warn("burned-in captions need the layered renderer; skipped "
                 "(subs_en.srt is still written for YouTube)")
            return None
        if s.build_ass is None:
            warn("omnifacts.captions.build_ass not available; no burned-in captions")
            return None
        return s.build_ass(Path(tracks.srt[MAIN_LANG]), work / f"subs_{MAIN_LANG}.ass")

    ass = _run_step(6, STEP_NAMES[5], do_captions)

    def do_render() -> Path:
        durations = dict(tracks.durations)
        if layers is not None and s.render_layers is not None:
            backgrounds, overlays = layers
            return s.render_layers(episode, durations, work, backgrounds=backgrounds,
                                   overlays=overlays, captions=ass)
        legacy_ep, legacy_dur = legacy_render_input(episode, durations)
        if _accepts(s.render_video, "images"):
            return s.render_video(legacy_ep, legacy_dur, work, images=img_arg)
        return s.render_video(legacy_ep, legacy_dur, work)

    silent = _run_step(7, STEP_NAMES[6], do_render)

    def do_thumbnail() -> Path:
        if s.thumbnail_style and style_obj is not None:
            make: Any = s.make_thumbnail
            return Path(make(episode, out_dir, lang="en", images=img_arg, style=style_obj))
        return s.make_thumbnail(episode, out_dir, lang="en", images=img_arg)

    thumb = _run_step(8, STEP_NAMES[7], do_thumbnail)

    def do_mux() -> tuple[Path, dict[str, Path]]:
        ordered = [MAIN_LANG, *(lang for lang in langs if lang != MAIN_LANG)]
        main = mux(
            silent,
            [(lang, final_audio[lang]) for lang in ordered],
            out_dir / f"omnifacts_{episode.id}_main.mp4",
        )
        singles: dict[str, Path] = {}
        if per_lang and len(langs) > 1:  # EN-only: the main video already is the single
            for lang in langs:
                singles[lang] = mux(
                    silent,
                    [(lang, final_audio[lang])],
                    out_dir / f"omnifacts_{episode.id}_{lang}.mp4",
                )
        return main, singles

    main_video, singles = _run_step(9, STEP_NAMES[8], do_mux)

    def do_metadata() -> tuple[dict[str, Path], dict[str, Path], Path]:
        credits = [a for assets in image_sets.values() for a in assets] or None
        meta = write_metadata(
            episode, out_dir, durations=tracks.durations, langs=langs, credits=credits,
        )
        trans = write_translations(
            episode, out_dir, durations=tracks.durations, credits=credits,
        )
        srt_names = {lang: Path(p).name for lang, p in tracks.srt.items() if lang in langs}
        files = UploadFiles(
            main_video=main_video.name,
            thumbnail=_rel(thumb, out_dir),
            metadata={lang: p.name for lang, p in meta.items()},
            audio={lang: _rel(final_audio[lang], out_dir) for lang in langs},
            srt={lang: name for lang, name in srt_names.items()
                 if (out_dir / name).exists()},
            per_lang_video={lang: p.name for lang, p in singles.items()},
            translations={lang: p.name for lang, p in trans.items()},
            burned_captions=ass is not None,
        )
        guide = write_upload_guide(episode, out_dir, files)
        with guide.open("a", encoding="utf-8") as fh:
            fh.write(sources_section(_flat(image_sets), music_desc, music))
        return meta, trans, guide

    meta, trans, guide = _run_step(10, STEP_NAMES[9], do_metadata)
    return BuildResult(out_dir, main_video, singles, meta, guide, thumb,
                       audio=final_audio, dry_audio=dict(tracks.audio), images=image_sets,
                       music=music_desc, translations=trans, captions=ass,
                       layered=layers is not None, warnings=warnings)


def _pick_style(s: Steps, episode: Episode, name: str | None,
                warn: Callable[[str], None]) -> str | None:
    """Style name from ``--style`` (validated) or ``styles.style_for_topic``;
    ``None`` if the styles module is not available."""
    if name is not None:
        if s.check_style is None:
            warn(f"--style {name}: omnifacts.styles not available; ignored")
            return None
        s.check_style(name)
        return name
    if s.style_for_topic is None:
        return None
    chosen = s.style_for_topic(episode.topic)
    print(f"  style: {chosen} (from the topic)", flush=True)
    return chosen


def _flat(image_sets: Mapping[str, Sequence[ImageAsset]]) -> dict[str, ImageAsset]:
    """``key`` / ``key#2`` ... -> image, for the sources list in UPLOAD.md."""
    out: dict[str, ImageAsset] = {}
    for key, assets in image_sets.items():
        for i, asset in enumerate(assets):
            out[key if i == 0 else f"{key}#{i + 1}"] = asset
    return out


def legacy_render_input(
    episode: Episode, durations: Mapping[str, float]
) -> tuple[Episode, dict[str, float]]:
    """Episode/durations for the legacy card renderer, which knows no ``hook``:
    the hook's time is added to the intro card (timing and sync unchanged)."""
    if episode.hook is None:
        return episode, dict(durations)
    merged = {k: v for k, v in durations.items() if k != "hook"}
    merged["intro"] = float(durations["intro"]) + float(durations["hook"])
    return dataclasses.replace(episode, hook=None), merged


def _add_music(
    episode: Episode, tracks: TracksLike, final: dict[str, Path], work: Path,
    music: MusicChoice,
) -> tuple[dict[str, Path], str]:
    """Write ``final[lang]`` = dry narration (+ music); returns (files, description)."""
    if music == "none":
        for lang, dst in final.items():
            shutil.copyfile(tracks.audio[lang], dst)
        print("  no music (--music none)", flush=True)
        return final, "none"

    from omnifacts.music import count_samples, make_ambient, mix_music, mood_for

    if music == "auto":
        mood = mood_for(episode)
        n = count_samples(tracks.audio[MAIN_LANG])
        bed = work / f"music_{mood}_{n}.flac"
        if not bed.exists():
            print(f"  synthesizing a {mood} ambient bed ({n / 48_000:.0f} s) ...", flush=True)
            make_ambient(n / 48_000 + 1.0, bed, mood=mood)
        desc = f"auto ({mood})"
    else:
        bed = Path(music)
        if not bed.is_file():
            raise FileNotFoundError(f"music file not found: {bed}")
        desc = bed.name

    with ThreadPoolExecutor(max_workers=min(4, len(final))) as pool:
        futures = [pool.submit(mix_music, tracks.audio[lang], bed, dst)
                   for lang, dst in final.items()]
        for future in futures:
            future.result()
    print(f"  music: {desc}; dry narration kept in {work.name}/", flush=True)
    return final, desc


def sources_section(images: Mapping[str, ImageAsset], music_desc: str,
                    music: MusicChoice) -> str:
    """Extra ``UPLOAD.md`` section: image sources and the music licence."""
    out = ["", "## Görsel kaynakları ve müzik", ""]
    seen: set[str] = set()
    rows = []
    for key, asset in images.items():
        if asset.source_url in seen:
            continue
        seen.add(asset.source_url)
        rows.append(f"- `{key}`: {asset.title} — {asset.author} — {asset.license} — "
                    f"{asset.source_url}")
    if rows:
        out.append("**Görseller** (yalnızca kamu malı / CC lisanslı; atıflar "
                   "`metadata_*.txt` içindeki *Image credits* bölümünde hazır — CC BY atıf "
                   "ister, açıklamadan silme):")
        out.append("")
        out += rows
    else:
        out.append("**Görseller:** fotoğraf kullanılmadı; kartlar tamamen kendi üretimimiz.")
    out.append("")
    if music == "none":
        out.append("**Müzik:** yok (`--music none`); yalnızca seslendirme.")
    elif music == "auto":
        out.append(f"**Müzik:** {music_desc} — OmniFacts hattında ffmpeg ile sentezlendi; "
                   "kendi üretimimiz, telifsiz (dış ses dosyası kullanılmadı). Content ID "
                   "talebi beklenmez.")
    else:
        out.append(f"**Müzik:** `{music_desc}` (kullanıcının verdiği dosya). Telifsiz "
                   "olduğundan emin ol; lisansı atıf istiyorsa (ör. YouTube Ses Kitaplığı'nda "
                   "*Attribution required*) atıf satırını açıklamaya ekle.")
    out.append("")
    out.append("Müziksiz (kuru) seslendirme: `build/audio_<dil>.m4a`.")
    out.append("")
    return "\n".join(out)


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
            f"step 3/{len(STEP_NAMES)} ({STEP_NAMES[2]})",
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


def parse_voice(value: str) -> tuple[str, VoiceConfig]:
    """``LANG=ENGINE:VOICE[@SPEED]`` -> (lang, VoiceConfig).

    For ``chatterbox`` VOICE is the reference .wav to clone.
    """
    lang, sep, spec = value.partition("=")
    lang = lang.strip()
    if not sep or not lang or not spec:
        raise argparse.ArgumentTypeError(
            f"{value!r}: expected LANG=ENGINE:VOICE[@SPEED], e.g. en=kokoro:am_michael@1.05"
        )
    if lang not in LANGS:
        raise argparse.ArgumentTypeError(
            f"{value!r}: unknown language {lang!r} (choose from {','.join(LANGS)})"
        )
    speed = 1.0
    head, at, tail = spec.rpartition("@")
    if at:
        try:
            speed = float(tail)
        except ValueError:
            raise argparse.ArgumentTypeError(
                f"{value!r}: speed after '@' must be a number, got {tail!r}"
            ) from None
        spec = head
    engine, sep, voice = spec.partition(":")
    engine, voice = engine.strip(), voice.strip()
    if not sep or not voice:
        raise argparse.ArgumentTypeError(
            f"{value!r}: expected LANG=ENGINE:VOICE (engines: {', '.join(ENGINES)})"
        )
    try:
        if engine == "chatterbox":
            ref = Path(voice)
            if not ref.is_file():
                raise ValueError(f"reference wav not found: {ref}")
            return lang, VoiceConfig(engine, ref.stem, speed, reference_wav=ref)
        return lang, VoiceConfig(engine, voice, speed)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"{value!r}: {exc}") from None


def _parse_music(value: str) -> MusicChoice:
    if value in ("auto", "none"):
        return value
    path = Path(value)
    if not path.is_file():
        raise argparse.ArgumentTypeError(f"music file not found: {value} (or use auto / none)")
    return path


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="omnifacts", description="OmniFacts video pipeline")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="build videos, audio, subtitles and YouTube metadata")
    b.add_argument("episode_dir", type=Path, help="folder containing episode.json")
    b.add_argument("--out", type=Path, default=None, help="output folder (default: out/<id>/)")
    b.add_argument(
        "--langs",
        type=_parse_langs,
        default=DEFAULT_LANGS,
        help="comma-separated narration languages (default: en = one English audio track; "
        "es/pt come from YouTube auto-dubbing). Legacy multi-language mode, e.g. "
        f"{','.join(LANGS)}, needs narration for those languages in episode.json",
    )
    b.add_argument(
        "--no-per-lang",
        dest="per_lang",
        action="store_false",
        help="skip the single-audio omnifacts_<id>_<lang>.mp4 fallback files",
    )
    b.add_argument(
        "--music",
        type=_parse_music,
        default="auto",
        metavar="auto|none|FILE",
        help="background music: auto = synthesized royalty-free bed (mood from the topic), "
        "none = narration only, FILE = your own royalty-free track, looped (default: auto)",
    )
    b.add_argument(
        "--voice",
        type=parse_voice,
        action="append",
        default=[],
        metavar="LANG=ENGINE:VOICE[@SPEED]",
        help="override one narrator, repeatable, e.g. --voice en=kokoro:am_michael@1.05 "
        "--voice tr=edge:tr-TR-EmelNeural (chatterbox: VOICE = reference .wav)",
    )
    b.add_argument(
        "--no-images",
        dest="images",
        action="store_false",
        help="skip the photo search (plain gradient backgrounds)",
    )
    b.add_argument(
        "--captions",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="burn English karaoke captions into the video (default: off; subs_en.srt is "
        "always written for YouTube; --no-captions is accepted for older scripts)",
    )
    b.add_argument(
        "--style",
        default=None,
        metavar="NAME",
        help="visual style from omnifacts.styles (default: chosen from the episode topic)",
    )
    t = sub.add_parser(
        "trends", add_help=False,
        help="YouTube research for a topic (python -m omnifacts trends --help)",
    )
    t.add_argument("args", nargs=argparse.REMAINDER)
    u = sub.add_parser(
        "upload", add_help=False,
        help="upload a build folder with the YouTube Data API "
        "(python -m omnifacts upload --help)",
    )
    u.add_argument("args", nargs=argparse.REMAINDER)
    for name, (_module, text, _hint) in SUBCOMMANDS.items():
        if name in ("trends", "upload"):
            continue
        x = sub.add_parser(name, add_help=False,
                           help=f"{text} (python -m omnifacts {name} --help)")
        x.add_argument("args", nargs=argparse.REMAINDER)
    return parser


# name -> (module, help, install hint); forwarded with the rest of argv
SUBCOMMANDS: dict[str, tuple[str, str, str]] = {
    "trends": ("omnifacts.trends", "YouTube research for a topic", ""),
    "upload": ("omnifacts.upload", "upload a build folder with the YouTube Data API",
               "pip install -e '.[upload]'"),
    "schedule": ("omnifacts.schedule", "daily scheduled-publishing queue (publish/queue.json)",
                 "pip install -e '.[upload]'"),
    "cloud": ("omnifacts.cloud", "build episodes on Modal and fetch the results",
              "pip install -e '.[cloud]'"),
    "check": ("omnifacts.check", "check episode folders before a build", ""),
}


def forward(name: str, argv: Sequence[str]) -> int:
    """Run ``omnifacts.<name>.main(argv)``, importing the module only now."""
    module_name, _text, hint = SUBCOMMANDS[name]
    try:
        module = importlib.import_module(module_name)
    except ImportError as exc:
        missing = getattr(exc, "name", None)
        what = (f"{module_name} modülü bu kurulumda yok" if missing == module_name
                else f"{module_name} yüklenemedi: {exc}")
        print(f"error: '{name}' komutu kullanılamıyor — {what}."
              + (f" Gerekirse: {hint}" if hint else ""), file=sys.stderr)
        return 2
    entry = getattr(module, "main", None)
    if not callable(entry):
        print(f"error: '{name}' komutu kullanılamıyor — {module_name}.main yok.",
              file=sys.stderr)
        return 2
    code = entry(list(argv))
    return int(code) if isinstance(code, int) else 0


def main(argv: Sequence[str] | None = None, *, steps: Steps | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in SUBCOMMANDS:
        return forward(argv[0], argv[1:])
    args = make_parser().parse_args(argv)
    if args.command == "build":
        voices = dict(args.voice) if args.voice else None
        try:
            result = build(
                args.episode_dir,
                out=args.out,
                langs=args.langs,
                per_lang=args.per_lang,
                steps=steps,
                music=args.music,
                voices=voices,
                images=args.images,
                captions=args.captions,
                style=args.style,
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
    print(f"  audio:     {', '.join(result.audio)}")
    print(f"  visuals:   {'layered (backgrounds + overlays)' if result.layered else 'legacy cards'}")
    print(f"  captions:  {result.captions.name if result.captions else 'not burned in'}")
    if result.translations:
        print(f"  translations: {', '.join(p.name for p in result.translations.values())}")
    print(f"  music:     {result.music}")
    print(f"  images:    {sum(len(v) for v in result.images.values())}")
    print(f"  guide:     {result.upload_guide.name}")
    if result.warnings:
        print(f"  warnings:  {len(result.warnings)} (fallbacks, see above)")
