"""CLI tests with fake TTS/visuals/render steps that produce real (short) media files."""

from __future__ import annotations

import dataclasses
import json
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from omnifacts import cli
from omnifacts.assets import ImageAsset
from omnifacts.cli import Steps, main
from omnifacts.episode import LANGS, Episode
from omnifacts.music import count_samples
from omnifacts.voices import VoiceConfig

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg/ffprobe not installed",
)

CLIP_SECONDS = 2
SEGMENT_SECONDS = 15.0  # what the fake TTS reports; only used for chapters


@dataclass(frozen=True)
class FakeTracks:
    durations: dict[str, float]
    audio: dict[str, Path]
    srt: dict[str, Path]
    total: float


def _run(*args: str) -> None:
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


CALLS: dict[str, Any] = {}


@pytest.fixture(autouse=True)
def _reset_calls() -> None:
    CALLS.clear()


def fake_build_tracks(
    episode: Episode, out_dir: Path, *, langs: tuple[str, ...] | Any = LANGS,
    voices: Mapping[str, VoiceConfig] | None = None,
) -> FakeTracks:
    CALLS["voices"] = voices
    CALLS["tts_langs"] = tuple(langs)
    out_dir.mkdir(parents=True, exist_ok=True)
    audio: dict[str, Path] = {}
    srt: dict[str, Path] = {}
    for i, lang in enumerate(langs):
        a = out_dir / f"audio_{lang}.m4a"
        # 48 kHz AAC, like the real tts tracks (whole AAC frames -> sample-exact mix)
        _run("-f", "lavfi", "-i",
             f"sine=frequency={300 + 100 * i}:sample_rate=48000:duration={CLIP_SECONDS}",
             "-c:a", "aac", "-b:a", "64k", str(a))
        audio[lang] = a
        s = out_dir / f"subs_{lang}.srt"
        s.write_text(f"1\n00:00:00,000 --> 00:00:01,000\n{episode.intro[lang]}\n",
                     encoding="utf-8")
        srt[lang] = s
    durations = {seg.key: SEGMENT_SECONDS for seg in episode.segments()}
    return FakeTracks(durations, audio, srt, sum(durations.values()))


def _silent_video(out_dir: Path) -> Path:
    out = out_dir / "video_silent.mp4"
    _run("-f", "lavfi", "-i", f"color=c=navy:s=320x180:r=25:d={CLIP_SECONDS}",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out))
    return out


def fake_render_video(
    episode: Episode, durations: Mapping[str, float], out_dir: Path, *,
    images: Mapping[str, ImageAsset] | None = None,
) -> Path:
    """Legacy renderer (cards): knows no ``hook`` segment."""
    assert [s.key for s in episode.segments()] == list(durations)
    assert all(s.kind != "hook" for s in episode.segments())
    CALLS["legacy_render"] = (episode, dict(durations))
    CALLS["card_images"] = images
    return _silent_video(out_dir)


def fake_render_layers(
    episode: Episode, durations: Mapping[str, float], out_dir: Path, *,
    backgrounds: Any, overlays: Any, captions: Path | None = None,
) -> Path:
    CALLS["layers"] = {"durations": dict(durations), "backgrounds": backgrounds,
                       "overlays": overlays, "captions": captions}
    return _silent_video(out_dir)


def fake_render_backgrounds(
    images: Mapping[str, list[ImageAsset]], episode: Episode, out_dir: Path, *,
    style: str = "vibrant-block",
) -> dict[str, list[Path]]:
    CALLS["bg"] = {"images": images, "style": style}
    return {seg.key: [out_dir / f"bg_{seg.key}.png"] for seg in episode.segments()}


def fake_render_overlays(
    episode: Episode, out_dir: Path, *, style: str = "vibrant-block"
) -> dict[str, Path]:
    CALLS["overlay_style"] = style
    return {seg.key: out_dir / f"ov_{seg.key}.png" for seg in episode.segments()}


def fake_build_ass(srt: Path, out: Path, *, style: str = "default") -> Path:
    CALLS["ass_src"] = srt
    out.write_text("[Script Info]\n", encoding="utf-8")
    return out


def fake_make_thumbnail(
    episode: Episode, out_dir: Path, *, lang: str = "en",
    images: Mapping[str, ImageAsset] | None = None,
) -> Path:
    CALLS["thumb_images"] = images
    p = out_dir / f"thumbnail_{lang}.png"
    p.write_bytes(b"png")
    return p


def fake_make_thumbnail_styled(
    episode: Episode, out_dir: Path, *, lang: str = "en",
    images: Mapping[str, ImageAsset] | None = None, style: str = "vibrant-block",
) -> Path:
    CALLS["thumb_style"] = style
    return fake_make_thumbnail(episode, out_dir, lang=lang, images=images)


def _asset(out_dir: Path, name: str, title: str, url: str) -> ImageAsset:
    img_dir = out_dir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    (img_dir / name).write_bytes(b"jpg")
    return ImageAsset(img_dir / name, title, "NASA", "Public Domain", url, "nasa")


def fake_fetch_images(
    episode: Episode, out_dir: Path, *, offline: bool = False
) -> dict[str, ImageAsset]:
    return {"item01": _asset(out_dir, "item01.jpg", "Pillars of Creation",
                             "https://images.nasa.gov/details/x")}


def fake_fetch_image_sets(
    episode: Episode, out_dir: Path, *, per_segment: int = 4
) -> dict[str, list[ImageAsset]]:
    CALLS["per_segment"] = per_segment
    return {
        "item01": [
            _asset(out_dir, "item01_01.jpg", "Pillars of Creation",
                   "https://images.nasa.gov/details/x"),
            _asset(out_dir, "item01_02.jpg", "Crab Nebula", "https://images.nasa.gov/details/y"),
        ],
        "item02": [],
    }


def fake_check_style(name: str) -> object:
    if name not in ("hud-scifi", "kinetic-type"):
        raise ValueError(f"unknown style {name!r}")
    return object()


NEW_STEPS = Steps(
    build_tracks=fake_build_tracks,
    render_video=fake_render_video,
    make_thumbnail=fake_make_thumbnail_styled,
    fetch_image_sets=fake_fetch_image_sets,
    render_backgrounds=fake_render_backgrounds,
    render_overlays=fake_render_overlays,
    render_layers=fake_render_layers,
    build_ass=fake_build_ass,
    style_for_topic=lambda topic: "hud-scifi",
    check_style=fake_check_style,
    thumbnail_style=True,
)
# Only the functions that existed before the layered pipeline.
FAKE_STEPS = Steps(fake_build_tracks, fake_render_video, fake_make_thumbnail)
FAKE_STEPS_IMG = Steps(fake_build_tracks, fake_render_video, fake_make_thumbnail,
                       fake_fetch_images)


def probe_audio(path: Path) -> list[dict[str, Any]]:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
         "stream=index,codec_name:stream_tags=language:stream_disposition=default",
         "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    )
    streams: list[dict[str, Any]] = json.loads(proc.stdout)["streams"]
    return streams


def probe_video_codecs(path: Path) -> list[str]:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
         "stream=codec_name", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    )
    return proc.stdout.split()


@pytest.fixture
def ep_dir(episode_dict: dict[str, Any], write_episode: Callable[[Any], Path]) -> Path:
    """Legacy episode with narration in all four languages."""
    return write_episode(episode_dict)


def _only_en(loc: dict[str, str]) -> dict[str, str]:
    return {"en": loc["en"]}


@pytest.fixture
def en_ep_dir(episode_dict: dict[str, Any], write_episode: Callable[[Any], Path]) -> Path:
    """English-only episode with hook, teasers, midroll and a Turkish title translation."""
    d = episode_dict
    d["title"] = {"en": d["title"]["en"], "tr": d["title"]["tr"]}
    d["description"] = {"en": d["description"]["en"], "tr": d["description"]["tr"]}
    d["tags"] = {"en": d["tags"]["en"]}
    d["intro"], d["outro"] = _only_en(d["intro"]), _only_en(d["outro"])
    d["hook"] = {"en": "Cold open, and number one will surprise you."}
    d["midroll_prompt"] = {"after_rank": 5, "text": {"en": "Tell me in the comments."}}
    for raw in d["items"]:
        raw["text"], raw["headline"] = _only_en(raw["text"]), _only_en(raw["headline"])
        if raw["rank"] > 1:
            raw["teaser"] = {"en": "But the next one is worse."}
    return write_episode(d)


EN_FILES = {
    "omnifacts_test001_main.mp4", "UPLOAD.md", "thumbnail_en.png", "audio_en.m4a",
    "subs_en.srt", "metadata_en.txt", "translations_tr.txt",
    "credits_en.txt",  # full image credits for the pinned comment
}


def test_build_en_only_end_to_end(
    en_ep_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    assert main(["build", str(en_ep_dir), "--out", str(out)], steps=NEW_STEPS) == 0

    present = {p.name for p in out.iterdir() if p.is_file()}
    assert present == EN_FILES, present ^ EN_FILES
    assert (out / "build" / "video_silent.mp4").exists()
    assert not (out / "build" / "subs_en.ass").exists()  # nothing burned in by default
    assert CALLS["tts_langs"] == ("en",)

    # one audio stream, English, default; video copied
    streams = probe_audio(out / "omnifacts_test001_main.mp4")
    assert [(s["tags"]["language"], s["disposition"]["default"]) for s in streams] == [("eng", 1)]
    assert probe_video_codecs(out / "omnifacts_test001_main.mp4") == ["h264"]
    assert count_samples(out / "audio_en.m4a") == count_samples(out / "build" / "audio_en.m4a")

    # new layered pipeline, style from the topic everywhere
    layers = CALLS["layers"]
    assert "legacy_render" not in CALLS
    assert list(layers["durations"])[:2] == ["hook", "intro"]
    assert layers["captions"] is None and "ass_src" not in CALLS
    assert layers["backgrounds"]["hook"] == [out / "build" / "bg_hook.png"]
    assert CALLS["bg"]["style"] == CALLS["overlay_style"] == CALLS["thumb_style"] == "hud-scifi"
    assert [a.title for a in CALLS["bg"]["images"]["item01"]] == [
        "Pillars of Creation", "Crab Nebula"]
    assert CALLS["per_segment"] == 4
    assert CALLS["thumb_images"]["item01"].title == "Pillars of Creation"

    meta = (out / "metadata_en.txt").read_text(encoding="utf-8")
    assert "0:00 Intro\n0:30 #10 Headline 10 (en)" in meta  # hook + intro merged
    assert "Crab Nebula" in meta and "Pillars of Creation" in meta
    trans = (out / "translations_tr.txt").read_text(encoding="utf-8")
    assert "Title (tr)" in trans and "0:00 Giriş" in trans and "=== TAGS ===" not in trans
    guide = (out / "UPLOAD.md").read_text(encoding="utf-8")
    assert "Otomatik dublaj" in guide and "`translations_tr.txt`" in guide
    assert "`subs_en.srt`" in guide and "gömülü" not in guide
    assert "audio_en.m4a" not in guide.split("## Görsel")[0]
    assert "Crab Nebula" in guide

    captured = capsys.readouterr()
    for i, name in enumerate(cli.STEP_NAMES, start=1):
        assert f"[{i}/10] {name}" in captured.out
    assert "warning" not in captured.err
    assert "visuals:   layered" in captured.out


def test_captions_opt_in(en_ep_dir: Path, tmp_path: Path,
                         capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    assert main(["build", str(en_ep_dir), "--out", str(out), "--captions",
                 "--music", "none"], steps=NEW_STEPS) == 0
    assert CALLS["layers"]["captions"] == out / "build" / "subs_en.ass"
    assert CALLS["ass_src"] == out / "build" / "subs_en.srt"
    assert (out / "build" / "subs_en.ass").exists()
    assert (out / "subs_en.srt").exists()
    guide = (out / "UPLOAD.md").read_text(encoding="utf-8")
    assert "gömülü" in guide and "`--captions`" in guide
    assert "captions:  subs_en.ass" in capsys.readouterr().out


def test_default_build_burns_no_captions(en_ep_dir: Path, tmp_path: Path,
                                         capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    stale = out / "build" / "subs_en.ass"  # from an earlier --captions run
    stale.parent.mkdir(parents=True)
    stale.write_text("old", encoding="utf-8")
    assert main(["build", str(en_ep_dir), "--out", str(out), "--music", "none"],
                steps=NEW_STEPS) == 0
    assert CALLS["layers"]["captions"] is None and "ass_src" not in CALLS
    assert not stale.exists()
    assert (out / "subs_en.srt").exists()
    printed = capsys.readouterr().out
    assert "not burned in" in printed and "--captions" in printed
    assert cli.build.__kwdefaults__["captions"] is False


def test_no_captions(en_ep_dir: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert main(["build", str(en_ep_dir), "--out", str(out), "--no-captions",
                 "--music", "none"], steps=NEW_STEPS) == 0
    assert CALLS["layers"]["captions"] is None
    assert "ass_src" not in CALLS
    assert not (out / "build" / "subs_en.ass").exists()
    assert (out / "subs_en.srt").exists()  # still written for YouTube
    assert "gömülü" not in (out / "UPLOAD.md").read_text(encoding="utf-8")


def test_style_option(en_ep_dir: Path, tmp_path: Path) -> None:
    assert main(["build", str(en_ep_dir), "--out", str(tmp_path / "o"), "--music", "none",
                 "--style", "kinetic-type"], steps=NEW_STEPS) == 0
    assert CALLS["bg"]["style"] == CALLS["overlay_style"] == "kinetic-type"
    assert CALLS["thumb_style"] == "kinetic-type"


def test_unknown_style_fails_before_tts(
    en_ep_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc = main(["build", str(en_ep_dir), "--out", str(tmp_path / "o"), "--style", "nope"],
              steps=NEW_STEPS)
    assert rc == 1
    assert "step 1/10 (load episode)" in capsys.readouterr().err
    assert "tts_langs" not in CALLS


def test_fallback_to_legacy_functions(
    en_ep_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing of the layered pipeline available: old fetch_images + cards, with warnings."""
    out = tmp_path / "out"
    assert main(["build", str(en_ep_dir), "--out", str(out), "--style", "hud-scifi",
                 "--captions"], steps=FAKE_STEPS_IMG) == 0
    present = {p.name for p in out.iterdir() if p.is_file()}
    assert present == EN_FILES, present ^ EN_FILES
    assert len(probe_audio(out / "omnifacts_test001_main.mp4")) == 1

    legacy_ep, durations = CALLS["legacy_render"]
    assert legacy_ep.hook is None and "hook" not in durations
    assert durations["intro"] == 2 * SEGMENT_SECONDS  # hook time shown on the intro card
    assert sum(durations.values()) == SEGMENT_SECONDS * 13  # sync unchanged
    assert CALLS["card_images"]["item01"].title == "Pillars of Creation"
    assert "Pillars of Creation" in (out / "metadata_en.txt").read_text(encoding="utf-8")
    assert "0:00 Intro\n0:30 #10" in (out / "metadata_en.txt").read_text(encoding="utf-8")
    assert not (out / "build" / "subs_en.ass").exists()

    captured = capsys.readouterr()
    for fragment in ("fetch_image_sets not available", "falling back to legacy cards",
                     "--style hud-scifi: omnifacts.styles not available",
                     "captions need the layered renderer"):
        assert fragment in captured.err, fragment
    assert "visuals:   legacy cards" in captured.out
    guide = (out / "UPLOAD.md").read_text(encoding="utf-8")
    assert "gömülü" not in guide


def test_partial_new_pipeline_falls_back(
    en_ep_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """New images and styles, but render.render_video has no layer support yet."""
    steps = dataclasses.replace(NEW_STEPS, render_layers=None)
    assert main(["build", str(en_ep_dir), "--out", str(tmp_path / "o"), "--music", "none"],
                steps=steps) == 0
    assert "layers" not in CALLS and "bg" not in CALLS
    assert CALLS["card_images"]["item01"].title == "Pillars of Creation"  # first of the set
    assert CALLS["thumb_style"] == "hud-scifi"
    err = capsys.readouterr().err
    assert "render.render_video(backgrounds=, overlays=, captions=) not available" in err


def test_missing_captions_module_warns(en_ep_dir: Path, tmp_path: Path,
                                       capsys: pytest.CaptureFixture[str]) -> None:
    steps = dataclasses.replace(NEW_STEPS, build_ass=None)
    assert main(["build", str(en_ep_dir), "--out", str(tmp_path / "o"), "--music", "none",
                 "--captions"], steps=steps) == 0
    assert CALLS["layers"]["captions"] is None
    assert "captions.build_ass not available" in capsys.readouterr().err


def test_requested_language_without_narration(
    en_ep_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc = main(["build", str(en_ep_dir), "--out", str(tmp_path / "o"), "--langs", "en,tr"],
              steps=NEW_STEPS)
    assert rc == 1
    err = capsys.readouterr().err
    assert "step 1/10 (load episode)" in err and "no narration for tr" in err
    assert "--langs en" in err


def test_default_is_english_only_for_multilanguage_episode(ep_dir: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert main(["build", str(ep_dir), "--out", str(out), "--music", "none"],
                steps=NEW_STEPS) == 0
    assert [s["tags"]["language"] for s in probe_audio(out / "omnifacts_test001_main.mp4")] \
        == ["eng"]
    assert sorted(p.name for p in out.glob("metadata_*.txt")) == ["metadata_en.txt"]
    assert sorted(p.name for p in out.glob("translations_*.txt")) == [
        "translations_es.txt", "translations_pt.txt", "translations_tr.txt"]
    assert not list(out.glob("omnifacts_test001_??.mp4"))


def test_build_legacy_multilanguage(
    ep_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    assert main(["build", str(ep_dir), "--out", str(out), "--langs", ",".join(LANGS)],
                steps=FAKE_STEPS_IMG) == 0

    expected = {
        "omnifacts_test001_main.mp4",
        "UPLOAD.md",
        "thumbnail_en.png",
        *(f"omnifacts_test001_{lang}.mp4" for lang in LANGS),
        *(f"audio_{lang}.m4a" for lang in LANGS),
        *(f"subs_{lang}.srt" for lang in LANGS),
        *(f"metadata_{lang}.txt" for lang in LANGS),
    }
    present = {p.name for p in out.iterdir() if p.is_file()}
    assert expected <= present, expected - present

    # dry narration stays in build/, the final tracks have music and the same length
    for lang in LANGS:
        dry, final = out / "build" / f"audio_{lang}.m4a", out / f"audio_{lang}.m4a"
        assert dry.exists()
        assert count_samples(final) == count_samples(dry)
    assert list((out / "build").glob("music_neutral_*.flac"))
    assert CALLS["card_images"] and "item01" in CALLS["card_images"]
    assert CALLS["voices"] is None

    main_streams = probe_audio(out / "omnifacts_test001_main.mp4")
    assert [s["tags"]["language"] for s in main_streams] == ["eng", "spa", "por", "tur"]
    assert [s["disposition"]["default"] for s in main_streams] == [1, 0, 0, 0]

    for lang, code in zip(LANGS, ["eng", "spa", "por", "tur"], strict=True):
        streams = probe_audio(out / f"omnifacts_test001_{lang}.mp4")
        assert len(streams) == 1
        assert streams[0]["tags"]["language"] == code

    meta = (out / "metadata_en.txt").read_text(encoding="utf-8")
    assert "0:00 Intro\n0:15 #10 Headline 10 (en)" in meta
    assert "Image credits" in meta and "https://images.nasa.gov/details/x" in meta
    guide = (out / "UPLOAD.md").read_text(encoding="utf-8")
    assert "`omnifacts_test001_main.mp4`" in guide and "`audio_tr.m4a`" in guide
    assert "Yöntem B" in guide
    assert "Pillars of Creation" in guide
    assert "kendi üretimimiz, telifsiz" in guide


def test_build_no_per_lang_and_subset(ep_dir: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    rc = main(
        ["build", str(ep_dir), "--out", str(out), "--langs", "en,tr", "--no-per-lang",
         "--music", "none", "--no-images"],
        steps=FAKE_STEPS_IMG,
    )
    assert rc == 0
    assert not list(out.glob("omnifacts_test001_??.mp4"))
    streams = probe_audio(out / "omnifacts_test001_main.mp4")
    assert [s["tags"]["language"] for s in streams] == ["eng", "tur"]
    assert sorted(p.name for p in out.glob("metadata_*.txt")) == [
        "metadata_en.txt", "metadata_tr.txt"
    ]
    guide = (out / "UPLOAD.md").read_text(encoding="utf-8")
    assert "--no-per-lang" in guide
    assert "Müzik:** yok" in guide and "fotoğraf kullanılmadı" in guide
    assert not (out / "images").exists()  # --no-images: fetch_images not called
    assert "Image credits" not in (out / "metadata_en.txt").read_text(encoding="utf-8")
    # --music none: final tracks are byte copies of the dry narration
    for lang in ("en", "tr"):
        assert (out / f"audio_{lang}.m4a").read_bytes() == \
            (out / "build" / f"audio_{lang}.m4a").read_bytes()


def test_default_out_dir(ep_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(["build", str(ep_dir), "--no-per-lang", "--music", "none"],
                steps=FAKE_STEPS) == 0
    assert (tmp_path / "out" / "test001" / "omnifacts_test001_main.mp4").exists()


def test_failing_step_is_reported(
    en_ep_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken_video(episode: Episode, durations: Mapping[str, float], out_dir: Path, *,
                     backgrounds: Any, overlays: Any, captions: Any = None) -> Path:
        raise RuntimeError("boom")

    steps = dataclasses.replace(NEW_STEPS, render_layers=broken_video)
    rc = main(["build", str(en_ep_dir), "--out", str(tmp_path / "o"), "--music", "none"],
              steps=steps)
    assert rc == 1
    err = capsys.readouterr().err
    assert "step 7/10 (render video)" in err and "boom" in err


def test_bad_episode_is_reported(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rc = main(["build", str(tmp_path / "missing")], steps=FAKE_STEPS)
    assert rc == 1
    assert "step 1/10 (load episode)" in capsys.readouterr().err


def test_mux_error_is_reported(
    ep_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def no_video(episode: Episode, durations: Mapping[str, float], out_dir: Path, *,
                 images: Any = None) -> Path:
        return out_dir / "does-not-exist.mp4"

    steps = Steps(fake_build_tracks, no_video, fake_make_thumbnail)
    rc = main(["build", str(ep_dir), "--out", str(tmp_path / "o"), "--music", "none"],
              steps=steps)
    assert rc == 1
    assert "step 9/10 (mux)" in capsys.readouterr().err


def test_missing_modules_are_reported(
    ep_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def missing() -> Steps:
        raise ImportError("No module named 'omnifacts.render'")

    monkeypatch.setattr(cli, "default_steps", missing)
    assert main(["build", str(ep_dir), "--out", str(tmp_path / "o")]) == 1
    assert "omnifacts.render" in capsys.readouterr().err


def test_default_steps_detects_available_functions() -> None:
    from omnifacts import assets, render, tts, visuals

    s = cli.default_steps()
    assert s.build_tracks is tts.build_tracks
    assert s.render_video is render.render_video
    assert s.fetch_image_sets is getattr(assets, "fetch_image_sets", None)
    assert s.render_backgrounds is getattr(visuals, "render_backgrounds", None)
    assert (s.render_layers is not None) == cli._accepts(render.render_video, "backgrounds")


def test_default_steps_without_new_modules(monkeypatch: pytest.MonkeyPatch) -> None:
    import omnifacts
    from omnifacts import assets, visuals

    for module, name in ((assets, "fetch_image_sets"), (visuals, "render_backgrounds"),
                         (visuals, "render_overlays")):
        monkeypatch.delattr(module, name, raising=False)
    for name in ("captions", "styles"):
        monkeypatch.delattr(omnifacts, name, raising=False)
        monkeypatch.setitem(sys.modules, f"omnifacts.{name}", None)  # -> ImportError
    s = cli.default_steps()
    assert s.fetch_image_sets is None and s.render_backgrounds is None
    assert s.render_overlays is None and s.build_ass is None
    assert s.style_for_topic is None and s.check_style is None
    assert s.fetch_images is assets.fetch_images


def test_legacy_render_input_without_hook(en_ep_dir: Path) -> None:
    from omnifacts.episode import load_episode

    ep = load_episode(en_ep_dir)
    no_hook = dataclasses.replace(ep, hook=None)
    durations = {seg.key: 1.0 for seg in no_hook.segments()}
    assert cli.legacy_render_input(no_hook, durations) == (no_hook, durations)


@pytest.mark.parametrize("langs", ["es,tr", "en,xx"])
def test_bad_langs_rejected(ep_dir: Path, langs: str) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["build", str(ep_dir), "--langs", langs], steps=FAKE_STEPS)
    assert exc.value.code == 2


def test_python_dash_m_help() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "omnifacts", "build", "--help"],
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0
    for flag in ("--no-per-lang", "--music", "--voice", "--no-images", "--captions",
                 "--no-captions",
                 "--style", "--langs"):
        assert flag in proc.stdout
    assert "default: en" in proc.stdout


# --- new options ----------------------------------------------------------------


def test_parse_voice() -> None:
    lang, cfg = cli.parse_voice("en=kokoro:am_michael")
    assert (lang, cfg) == ("en", VoiceConfig("kokoro", "am_michael"))
    lang, cfg = cli.parse_voice("tr=edge:tr-TR-EmelNeural@1.05")
    assert (lang, cfg.engine, cfg.voice, cfg.speed) == ("tr", "edge", "tr-TR-EmelNeural", 1.05)


def test_parse_voice_chatterbox(tmp_path: Path) -> None:
    ref = tmp_path / "narrator.wav"
    ref.write_bytes(b"RIFF")
    lang, cfg = cli.parse_voice(f"es=chatterbox:{ref}@0.95")
    assert (lang, cfg.engine, cfg.voice, cfg.reference_wav, cfg.speed) == \
        ("es", "chatterbox", "narrator", ref, 0.95)


@pytest.mark.parametrize("value", [
    "kokoro:am_michael",          # no language
    "xx=kokoro:am_michael",       # unknown language
    "en=kokoro",                  # no voice
    "en=espeak:foo",              # unknown engine
    "en=kokoro:am_michael@fast",  # bad speed
    "en=kokoro:am_michael@3",     # speed out of range
    "en=chatterbox:/no/such.wav", # missing reference
])
def test_parse_voice_rejects(value: str) -> None:
    import argparse

    with pytest.raises(argparse.ArgumentTypeError):
        cli.parse_voice(value)


def test_voice_option_reaches_build_tracks(ep_dir: Path, tmp_path: Path) -> None:
    rc = main(["build", str(ep_dir), "--out", str(tmp_path / "o"), "--no-per-lang",
               "--music", "none", "--voice", "en=edge:en-US-AndrewNeural",
               "--voice", "en=kokoro:am_adam@1.1", "--voice", "tr=edge:tr-TR-EmelNeural"],
              steps=FAKE_STEPS)
    assert rc == 0
    assert CALLS["voices"] == {
        "en": VoiceConfig("kokoro", "am_adam", 1.1),  # last one wins
        "tr": VoiceConfig("edge", "tr-TR-EmelNeural"),
    }


def test_bad_voice_option_exits(ep_dir: Path) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["build", str(ep_dir), "--voice", "en=kokoro"], steps=FAKE_STEPS)
    assert exc.value.code == 2


def test_music_file_is_looped_and_mixed(ep_dir: Path, tmp_path: Path) -> None:
    track = tmp_path / "my_track.wav"  # shorter than the narration -> looped
    _run("-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=0.7",
         "-ac", "2", str(track))
    out = tmp_path / "o"
    rc = main(["build", str(ep_dir), "--out", str(out), "--no-per-lang",
               "--music", str(track), "--langs", "en,es"], steps=FAKE_STEPS)
    assert rc == 0
    for lang in ("en", "es"):
        assert count_samples(out / f"audio_{lang}.m4a") == \
            count_samples(out / "build" / f"audio_{lang}.m4a")
    guide = (out / "UPLOAD.md").read_text(encoding="utf-8")
    assert "`my_track.wav`" in guide and "Ses Kitaplığı" in guide


def test_missing_music_file_rejected(ep_dir: Path, tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["build", str(ep_dir), "--music", str(tmp_path / "nope.mp3")], steps=FAKE_STEPS)
    assert exc.value.code == 2


def test_failing_image_search_continues(
    en_ep_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def offline(episode: Episode, out_dir: Path, *, per_segment: int = 4) -> Any:
        raise OSError("network is unreachable")

    steps = dataclasses.replace(NEW_STEPS, fetch_image_sets=offline)
    out = tmp_path / "o"
    rc = main(["build", str(en_ep_dir), "--out", str(out), "--music", "none"], steps=steps)
    assert rc == 0
    assert "network is unreachable" in capsys.readouterr().err
    assert CALLS["bg"]["images"] == {}
    assert CALLS["thumb_images"] is None
    assert (out / "omnifacts_test001_main.mp4").exists()


def test_trends_subcommand_is_forwarded(monkeypatch: pytest.MonkeyPatch) -> None:
    from omnifacts import trends

    seen: list[list[str]] = []

    def fake_main(argv: list[str]) -> int:
        seen.append(list(argv))
        return 7

    monkeypatch.setattr(trends, "main", fake_main)
    assert main(["trends", "deep sea creatures", "--queries", "5"]) == 7
    assert seen == [["deep sea creatures", "--queries", "5"]]


def test_upload_subcommand_dry_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """``python -m omnifacts upload OUT_DIR --dry-run`` is routed to omnifacts.upload
    and touches neither OAuth nor the network."""
    out = tmp_path / "out"
    out.mkdir()
    (out / "omnifacts_t1_main.mp4").write_bytes(b"\0" * 10)
    (out / "metadata_en.txt").write_text(
        "=== TITLE ===\nA title\n\n=== DESCRIPTION ===\nText\n\n=== TAGS ===\na, b\n",
        encoding="utf-8")
    assert main(["upload", str(out), "--dry-run"]) == 0
    text = capsys.readouterr().out
    assert "DENEME MODU" in text and '"categoryId": "28"' in text
    assert "upload" in cli.make_parser().format_help()


def test_upload_resume_dry_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    out.mkdir()
    (out / "omnifacts_t1_main.mp4").write_bytes(b"\0" * 10)
    (out / "metadata_en.txt").write_text(
        "=== TITLE ===\nA title\n\n=== DESCRIPTION ===\nText\n", encoding="utf-8")
    (out / "upload_result.json").write_text(
        json.dumps({"video_id": "v1", "thumbnail": "failed: x", "caption": "ok"}))
    assert main(["upload", str(out), "--resume", "--dry-run"]) == 0
    assert "Yeniden denenecek: thumbnail" in capsys.readouterr().out


@pytest.mark.parametrize("name", ["schedule", "cloud", "check"])
def test_new_subcommands_are_forwarded(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    import types

    seen: list[list[str]] = []

    def fake_main(argv: list[str]) -> int:
        seen.append(list(argv))
        return 5

    monkeypatch.setitem(sys.modules, f"omnifacts.{name}", types.SimpleNamespace(main=fake_main))
    assert main([name, "x", "--flag"]) == 5
    assert seen == [["x", "--flag"]]
    assert name in cli.make_parser().format_help()


def test_missing_module_gives_clear_error(monkeypatch: pytest.MonkeyPatch,
                                          capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setitem(sys.modules, "omnifacts.cloud", None)  # import → ModuleNotFoundError
    assert main(["cloud", "fetch", "ep003"]) == 2
    err = capsys.readouterr().err
    assert "'cloud' komutu kullanılamıyor" in err and "Traceback" not in err
    assert "pip install -e '.[cloud]'" in err


def test_broken_dependency_gives_clear_error(monkeypatch: pytest.MonkeyPatch,
                                             capsys: pytest.CaptureFixture[str]) -> None:
    import importlib

    real = importlib.import_module

    def fake_import(name: str, package: str | None = None) -> Any:
        if name == "omnifacts.check":
            raise ModuleNotFoundError("No module named 'modal'", name="modal")
        return real(name, package)

    monkeypatch.setattr(cli.importlib, "import_module", fake_import)
    assert main(["check", "episodes/ep003"]) == 2
    err = capsys.readouterr().err
    assert "omnifacts.check yüklenemedi" in err and "modal" in err


def test_module_without_main(monkeypatch: pytest.MonkeyPatch,
                             capsys: pytest.CaptureFixture[str]) -> None:
    import types

    monkeypatch.setitem(sys.modules, "omnifacts.schedule", types.SimpleNamespace())
    assert main(["schedule", "list"]) == 2
    assert "omnifacts.schedule.main yok" in capsys.readouterr().err


def test_schedule_preview_via_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["schedule", "--queue", str(tmp_path / "q.json"), "preview"]) == 0
    assert "OmniFacts yayın takvimi" in capsys.readouterr().out
