"""``omnifacts.shorts``: plan, picking, description, audio cut, vertical render — no network,
no Modal, no OAuth (fake build / fetch / YouTube)."""

from __future__ import annotations

import io
import json
import shutil
import subprocess
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from omnifacts import shorts
from omnifacts.schedule import Item, Queue, load_queue, save_queue
from omnifacts.shorts import Short
from omnifacts.upload import Console

from test_upload import FakeYouTube, fake_media

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 5, 15, 0, tzinfo=UTC)


def console() -> Console:
    return Console(out=io.StringIO(), err=io.StringIO())


def out_text(c: Console) -> str:
    assert isinstance(c.out, io.StringIO) and isinstance(c.err, io.StringIO)
    return c.out.getvalue() + c.err.getvalue()


def long_queue(*eps: str, at: str = "2026-11-25T20:00:00Z") -> Queue:
    return Queue([Item("omnifacts", ep, "published", at, f"vid{ep}", title=f"Long {ep}")
                  for ep in eps])


def s(parent: str, rank: int) -> Short:
    return Short(f"{parent}-r{rank:02d}", parent, rank, "Why?", f"Title {parent} {rank} #Shorts")


def test_repo_plan_is_valid() -> None:
    plan = shorts.load_plan(ROOT / "shorts" / "plan.json")
    assert len(plan) >= 10
    assert shorts.validate_plan(plan, ROOT / "episodes") == []


def test_validate_catches_template_titles_and_bad_hooks() -> None:
    plan = [Short("ep006-r01", "ep006", 1, "No question", "10 Facts That Sound Fake #Shorts"),
            Short("ep006-r02", "ep006", 2, "Ok?", "10 Facts That Sound Real #Shorts"),
            Short("ep006-r03", "ep006", 4, "Ok?", "Long " + "x" * 100 + " #Shorts")]
    problems = " ".join(shorts.validate_plan(plan, ROOT / "episodes"))
    assert "hook soru olmalı" in problems
    assert "aynı başlıyor" in problems
    assert "id '<parent>-rNN'" in problems and "≤ 100" in problems


def test_pick_waits_for_start_day_and_parent() -> None:
    plan = [s("ep004", 9), s("ep006", 1)]
    got = shorts.pick(plan, Queue(), long_queue("ep006"), datetime(2026, 11, 30, tzinfo=UTC))
    assert got is not None and got[0].id == "ep006-r01"
    assert shorts.schedule._iso(got[1]) == "2026-12-07T17:00:00Z"
    # parent not live by the slot: nothing
    late = long_queue("ep006", at="2026-12-20T20:00:00Z")
    assert shorts.pick(plan, Queue(), late, datetime(2026, 11, 30, tzinfo=UTC)) is None


def test_pick_avoids_same_episode_on_consecutive_days() -> None:
    plan = [s("ep006", 1), s("ep006", 2), s("ep004", 9)]
    picks = shorts.upcoming(plan, Queue(), long_queue("ep006", "ep004"), NOW, 3)
    assert [p.id for p, _ in picks] == ["ep006-r01", "ep004-r09", "ep006-r02"]
    assert [p[1].date().isoformat() for p in picks] == ["2026-12-07", "2026-12-08", "2026-12-09"]


def test_item_cut_drops_teaser() -> None:
    text = "One fact here. Second sentence, longer."
    cues = [(0.1, 1.0, "One fact here."), (1.3, 3.0, "Second sentence, longer."),
            (3.4, 5.0, "Next, something else.")]
    end, kept = shorts.item_cut(cues, text)
    assert end == 3.0 and len(kept) == 2
    with pytest.raises(shorts.ShortsError):
        shorts.item_cut(cues[:1], text)


def test_metadata_links_parent_and_keeps_credits(tmp_path: Path) -> None:
    from omnifacts.episode import load_episode

    ep = load_episode(ROOT / "episodes" / "ep006")
    short = shorts.load_plan(ROOT / "shorts" / "plan.json")[0]
    parent = long_queue("ep006").items[0]
    path = shorts.write_metadata(short, ep, parent, "Image credits:\n• NASA (PD): https://x",
                                 tmp_path)
    from omnifacts import upload

    sec = upload.read_sections(path)
    assert sec["TITLE"] == short.title and sec["TITLE"].endswith(" #Shorts")
    assert "https://youtu.be/videp006" in sec["DESCRIPTION"]
    assert "Image credits:" in sec["DESCRIPTION"] and "Source: https://" in sec["DESCRIPTION"]
    assert upload.check_text("en", sec["TITLE"], sec["DESCRIPTION"])[0] == []
    assert upload.check_tags(upload.split_tags(sec["TAGS"]))[0] == []


needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg missing")


def _tone(path: Path, sec: float) -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"sine=frequency=440:duration={sec}", "-ac", "2", "-ar", "48000", str(path)],
                   check=True)
    return path


@needs_ffmpeg
def test_vertical_render_smoke(tmp_path: Path) -> None:
    clips = [("hook", _tone(tmp_path / "h.mp3", 1.0), 0.9, [(0.0, 0.9, "Why?")]),
             ("item", _tone(tmp_path / "i.mp3", 3.0), 2.8, [(0.0, 1.2, "Water bears."),
                                                            (1.6, 2.8, "They are tiny.")]),
             ("cta", _tone(tmp_path / "c.mp3", 1.0), 0.9, [(0.0, 0.9, shorts.CTAS[0])])]
    parts = shorts.assemble_audio(clips, tmp_path / "v.m4a", tmp_path, lead=shorts.LEAD_S)
    assert [p.kind for p in parts] == ["hook", "item", "cta"]
    assert parts[0].start == pytest.approx(shorts.LEAD_S, abs=0.01)
    assert parts[1].start == pytest.approx(shorts.LEAD_S + 0.9 + shorts.GAP_S, abs=0.01)
    total = parts[-1].end + 0.6
    bounds = shorts.shot_bounds([0.0, parts[1].start - 0.1, parts[2].start - 0.1, total], [])
    img = tmp_path / "p.jpg"
    Image.new("RGB", (640, 400), (20, 80, 160)).save(img)
    clip = tmp_path / "clip.webm"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x180:d=6:r=30",
                    "-c:v", "libvpx-vp9", "-b:v", "200k", str(clip)], check=True)
    footage = [shorts.Clip(clip, "File:X.webm", "A. Author", "CC BY 4.0", "https://x", 6.0)]
    pic = type("Pic", (), {"path": img, "credit_line": "Image: NASA"})()
    shots = shorts.assign_shots(bounds, [pic], footage, variant=1)
    assert shots[0][0].clip and shots[0][1] == "Video: A. Author / CC BY 4.0"
    for look in shorts.LOOKS:
        ass = shorts.build_ass(parts, "Can it survive space?", "Water Bears",
                               [(0, 9, "Image: NASA")], tmp_path / f"{look.hook}.ass", look)
        body = ass.read_text(encoding="utf-8")
        assert "PlayResX: 1080" in body and "PlayResY: 1920" in body and "\\\\N" not in body
        assert "\\t(" in body  # kinetic hook
    events = shorts.sfx_times(parts, bounds)
    assert 2 <= len(events) <= 4
    audio = shorts.finish_audio(tmp_path / "v.m4a", shorts.LOOKS[2], 7, events,
                                tmp_path / "a.m4a", tmp_path)
    video = tmp_path / "v.mp4"
    shorts.render_video([sh for sh, _ in shots], audio, ass, None, video, tmp_path / "w")
    stats = shorts.probe(video)
    assert (stats["width"], stats["height"]) == (1080, 1920)
    assert stats["lufs"] == pytest.approx(shorts.LOUDNESS, abs=1.5)
    assert stats["true_peak"] <= -1.0
    assert any("süre" in p for p in shorts.check_render(stats)[0])  # far below 15 s
    assert shorts.contact_sheet(video, tmp_path / "sheet.png").is_file()


def test_shot_bounds_cut_every_few_seconds_on_pauses() -> None:
    b = shorts.shot_bounds([0.0, 2.8, 33.0, 38.5], [6.3, 9.6, 16.5, 26.8, 30.2])
    assert b[0] == 0.0 and b[-1] == 38.5 and {2.8, 33.0} <= set(b)
    gaps = [y - x for x, y in zip(b, b[1:])]
    assert all(shorts.SHOT_MIN - 1e-9 <= g <= shorts.SHOT_MAX + 1e-9 for g in gaps[1:-1])
    assert {6.3, 9.6, 26.8, 30.2} & set(b)  # snapped to sentence pauses


def test_sfx_only_in_pauses() -> None:
    P = shorts.Part
    parts = [P("hook", 0.3, 2.8, ((0.3, 2.8, "Why?"),)),
             P("item", 3.15, 30.0, ((3.15, 10.0, "a"), (10.5, 20.0, "b"), (20.5, 30.0, "c"))),
             P("cta", 30.35, 35.0, ((30.35, 35.0, "cta"),))]
    ev = shorts.sfx_times(parts, [0.0, 2.97, 6.5, 10.25, 14.0, 20.25, 26.0, 30.17, 35.6])
    assert [k for _, k in ev] == ["pop", "whoosh", "whoosh", "pop"]
    for t, _ in ev:  # never while someone speaks
        assert not any(a < t < b for p in parts for a, b, _ in p.cues)


def test_looks_differ_on_consecutive_days() -> None:
    sh = s("ep006", 1)
    days = [datetime(2026, 12, d, 17, tzinfo=UTC) for d in range(7, 14)]
    looks = [shorts.with_look(sh, d).look for d in days]
    for a, b in zip(looks, looks[1:]):
        assert a.hook != b.hook and a.accent != b.accent and a.mood != b.mood


def test_plan_clips_are_validated_and_fresh_survives_json() -> None:
    bad = Short("ep006-r01", "ep006", 1, "Can it?", "A Title Here #Shorts",
                ("https://example.com/x.mp4",))
    assert any("clips" in p for p in shorts.validate_plan([bad], ROOT / "episodes"))
    ok = Short("ep006-r01", "ep006", 1, "Can it?", "A Title Here #Shorts", ("File:A b.webm",), 2)
    info = {"status": "ok", "version": shorts.RENDER_VERSION,
            "spec": json.loads(json.dumps(asdict(ok)))}
    assert shorts._fresh(info, ok)
    assert not shorts._fresh(info, shorts.with_look(ok, None, 0))


def test_failed_clip_is_skipped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from omnifacts import assets

    def boom(url: str) -> Any:
        raise assets.NetworkError("HTTP 429")

    monkeypatch.setattr(assets, "_get_json", boom)
    notes: list[str] = []
    assert shorts.fetch_clips(["File:A.webm"], tmp_path, notes.append) == []
    assert notes and "atlandı" in notes[0]


def test_check_render_limits() -> None:
    ok = {"width": 1080, "height": 1920, "duration": 38.0, "lufs": -14.1, "true_peak": -1.8}
    assert shorts.check_render(ok) == ([], [])
    assert shorts.check_render({**ok, "duration": 52.0})[1]  # warning only
    assert shorts.check_render({**ok, "lufs": -24.0})[0]
    assert shorts.check_render({**ok, "true_peak": -0.7})[1]
    assert shorts.check_render({**ok, "true_peak": 0.0})[0]


def test_stale_render_is_made_again(tmp_path: Path) -> None:
    w = World(tmp_path)
    sid = "ep006-r01"
    short = next(p for p in shorts.load_plan(w.plan) if p.id == sid)
    w.infos[sid] = {"id": sid, "status": "ok", "spec": asdict(short), "version": 1}
    shorts.ensure_rendered(w.ctx, short, [])
    assert w.built == [[sid]]


class World:
    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.c = console()
        self.yt = FakeYouTube(video_id="short000001")
        self.infos: dict[str, dict[str, Any]] = {}
        self.built: list[list[str]] = []
        plan = shorts.load_plan(ROOT / "shorts" / "plan.json")[:3]
        self.plan = tmp / "plan.json"
        self.plan.write_text(json.dumps({"shorts": [asdict(p) for p in plan]}), encoding="utf-8")
        self.queue = tmp / "queue.json"
        save_queue(self.queue, long_queue(*{p.parent for p in plan}))
        self.state = tmp / "shorts.json"
        self.clock = NOW
        self.ctx = shorts.Context(
            console=self.c, plan_path=self.plan, state_path=self.state, queue_path=self.queue,
            episodes_dir=ROOT / "episodes", now=lambda: self.clock, read_info=self.read_info,
            fetch=self.fetch, build=self.build, connect=lambda ch, c: self.yt,
            sleep=lambda x: None, media_factory=fake_media)

    def read_info(self, channel: str, sid: str) -> dict[str, Any] | None:
        return self.infos.get(sid)

    def build(self, channel: str, jobs: Any) -> list[dict[str, Any]]:
        self.built.append([sh.id for sh, _ in jobs])
        for sh, text in jobs:
            assert json.loads(text)["id"] == sh.parent
            self.infos[sh.id] = {"id": sh.id, "status": "ok", "spec": asdict(sh),
                                 "version": shorts.RENDER_VERSION}
        return list(self.infos.values())

    def fetch(self, channel: str, sid: str, dest: Path) -> None:
        (dest / f"omnifacts_{sid}_main.mp4").write_bytes(b"\0" * 2048)
        (dest / "subs_en.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nHi\n",
                                          encoding="utf-8")
        (dest / shorts.CREDITS_FILE).write_text("Image credits:\n• NASA (Public Domain): "
                                                "https://images.nasa.gov/x", encoding="utf-8")

    def run(self, *argv: str) -> int:
        return shorts.main(list(argv), context=self.ctx)


def test_run_renders_batch_once_and_schedules_first(tmp_path: Path) -> None:
    w = World(tmp_path)
    assert w.run("run") == 0, out_text(w.c)
    assert len(w.built) == 1 and len(w.built[0]) == 3  # one Modal run for the batch
    item = load_queue(w.state).items[0]
    assert (item.episode, item.status, item.video_id) == ("ep006-r01", "scheduled", "short000001")
    assert item.publish_at == "2026-12-07T17:00:00Z"
    body = w.yt.kwargs("videos.insert")["body"]
    assert body["status"]["publishAt"] == "2026-12-07T17:00:00Z"
    assert "thumbnails.set" not in w.yt.names()
    # next day: the next Short is already rendered, no new Modal run
    w.clock = datetime(2026, 12, 6, 15, 0, tzinfo=UTC)
    assert w.run("run") == 0
    assert len(w.built) == 1 and len(load_queue(w.state).items) == 2


def test_run_waits_until_two_days_ahead(tmp_path: Path) -> None:
    w = World(tmp_path)
    w.clock = datetime(2026, 11, 30, 15, 0, tzinfo=UTC)
    assert w.run("run") == 0
    assert w.built == [] and not w.state.exists()
    assert "bugün yükleme yok" in out_text(w.c)


def test_dry_run_one_id_uploads_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    w = World(tmp_path)
    monkeypatch.setattr(shorts, "probe", lambda v: {"width": 1080, "height": 1920,
                                                    "duration": 38.0, "lufs": -14.0,
                                                    "true_peak": -1.5})
    monkeypatch.setattr(shorts, "contact_sheet", lambda v, o: o)
    assert w.run("run", "--dry-run", "--id", "ep006-r01") == 0, out_text(w.c)
    assert w.built == [["ep006-r01"]] and w.yt.calls == [] and not w.state.exists()
    assert "#Shorts" in out_text(w.c)


def test_local_clip_is_validated_and_credited(tmp_path: Path) -> None:
    """Three.js trial: "local:<name>" clips come from assets/clips with a credit sidecar."""
    shutil.copytree(ROOT / "episodes" / "ep006", tmp_path / "episodes" / "ep006")
    root = tmp_path / "assets" / "clips"
    root.mkdir(parents=True)
    (root / "spin.mp4").write_bytes(b"x")
    (root / "spin.json").write_text(json.dumps(
        {"author": "OmniFacts 3D", "license": "Public Domain",
         "source_url": "https://science.nasa.gov/3d-resources/venus/", "duration": 11}))
    clip = shorts.local_clip("spin", root)
    assert clip.duration == 11 and "Public Domain" in clip.credit_line
    (root / "bad.mp4").write_bytes(b"x")
    (root / "bad.json").write_text(json.dumps({"author": "x"}))
    with pytest.raises(shorts.ShortsError):
        shorts.local_clip("bad", root)
    for name, ok in (("local:spin", True), ("local:missing", False), ("local:Bad_Name", False)):
        s = Short("ep006-r01", "ep006", 1, "Can it?", "A Title Here #Shorts", (name,))
        problems = [p for p in shorts.validate_plan([s], tmp_path / "episodes")
                    if "okunamadı" not in p]
        assert (not problems) == ok, (name, problems)


def test_full_frame_local_clip_on_every_shot_in_step(tmp_path: Path) -> None:
    """Lemo-style 9:16 films (tools/lemo, json "frame": "full"): every shot is the clip,
    at the Short's own time (looped past its end), rendered full frame 1080x1920."""
    clip = tmp_path / "lemo.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=360x640:d=5:r=30",
                    "-pix_fmt", "yuv420p", str(clip)], check=True)
    (tmp_path / "lemo.json").write_text(json.dumps(
        {"author": "OmniFacts", "license": "Own work", "source_url": "https://x",
         "frame": "full"}))
    c = shorts.local_clip("lemo", tmp_path)
    assert c.full and c.duration == pytest.approx(5, abs=0.1)
    pic = type("Pic", (), {"path": tmp_path / "p.jpg", "credit_line": "Image: NASA"})()
    shots = shorts.assign_shots([0.0, 2.5, 4.0, 7.5], [pic], [c], variant=2)
    assert all(sh.clip and sh.full for sh, _ in shots)
    assert [sh.offset for sh, _ in shots] == pytest.approx([0.0, 2.5, 4.0])
    shots2 = shorts.assign_shots([0.0, 6.0, 7.0], [pic], [c])
    assert shots2[1][0].offset == pytest.approx(1.0, abs=0.1)  # 6.0 s looped on a 5 s clip
    args = shorts.shot_args(shots[0][0], 30, tmp_path / "s.mp4")
    subprocess.run(args, check=True)
    assert (shorts.probe(tmp_path / "s.mp4")["width"], shorts.probe(tmp_path / "s.mp4")["height"]) \
        == (1080, 1920)


def test_real_local_clips_exist() -> None:
    for s in shorts.load_plan(ROOT / "shorts" / "plan.json"):
        for c in s.clips:
            if c.startswith("local:"):
                assert shorts.local_clip(c.split(":", 1)[1], ROOT / "assets" / "clips").duration > 4


def test_skip_images_loaded_and_validated(tmp_path: Path) -> None:
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"shorts": [{"id": "ep006-r01", "parent": "ep006", "rank": 1,
                                            "hook": "Can it?", "title": "A Title Here #Shorts",
                                            "skip_images": ["Earth Day"]}]}))
    (s,) = shorts.load_plan(plan)
    assert s.skip_images == ("Earth Day",)
    bad = Short("ep006-r01", "ep006", 1, "Can it?", "A Title Here #Shorts", skip_images=("x",))
    assert any("skip_images" in p for p in shorts.validate_plan([bad], ROOT / "episodes"))
