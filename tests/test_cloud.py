"""omnifacts.cloud / omnifacts.modal_app without Modal or network (fake backend + fake modal)."""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
import tomllib
import types
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from omnifacts import cloud

REPO_ROOT = Path(__file__).resolve().parent.parent


# --- fakes ---------------------------------------------------------------------------


class FakeBackend:
    def __init__(self, files: dict[str, bytes] | None = None,
                 results: Sequence[dict[str, Any]] = ()) -> None:
        self.files = dict(files or {})  # volume path (no leading slash) -> content
        self.results = list(results)
        self.calls: list[str] = []
        self.jobs: list[cloud.Job] = []

    def upload_reference(self, local: Path) -> None:
        self.calls.append("upload")
        self.files[cloud.VOLUME_REFERENCE.lstrip("/")] = local.read_bytes()

    def run_batch(self, jobs: Sequence[cloud.Job], *, detach: bool,
                  on_result: Callable[[dict[str, Any]], None]) -> None:
        self.calls.append(f"run detach={detach}")
        self.jobs = list(jobs)
        for r in self.results:
            on_result(r)

    def list_dir(self, path: str, *, recursive: bool = False) -> list[cloud.RemoteEntry]:
        prefix = path.strip("/") + "/"
        out: dict[str, cloud.RemoteEntry] = {}
        for name, data in self.files.items():
            if not name.startswith(prefix):
                continue
            rest = name[len(prefix):].split("/")
            if recursive:
                out[name] = cloud.RemoteEntry(name, False, len(data))
            elif len(rest) > 1:
                out[prefix + rest[0]] = cloud.RemoteEntry(prefix + rest[0], True)
            else:
                out[name] = cloud.RemoteEntry(name, False, len(data))
        return list(out.values())

    def read_bytes(self, path: str) -> bytes | None:
        return self.files.get(path.lstrip("/"))

    def download(self, path: str, dest: Path) -> int:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(self.files[path])
        return len(self.files[path])


def _info(ep: str, status: str = "ok", gpu_s: float = 600.0, cpu_s: float = 900.0) -> dict[str, Any]:
    t0 = datetime(2026, 11, 18, 12, 0, tzinfo=UTC)
    return cloud.make_build_info(
        channel="omnifacts", episode=ep, status=status, style="auto", started_at=t0,
        finished_at=t0 + timedelta(seconds=gpu_s + cpu_s), gpu="NVIDIA L4",
        narration_s=480.0, gpu_seconds=gpu_s, cpu_seconds=cpu_s,
        outputs=["omnifacts_x_main.mp4"], error=None if status == "ok" else "boom",
    )


@pytest.fixture
def two_episodes(tmp_path: Path, episode_dict: dict[str, Any]) -> list[Path]:
    dirs = []
    for ep_id in ("ep101", "ep102"):
        data = copy.deepcopy(episode_dict)
        data["id"] = ep_id
        d = tmp_path / ep_id
        d.mkdir()
        (d / "episode.json").write_text(json.dumps(data), encoding="utf-8")
        dirs.append(d)
    return dirs


# --- argument parsing ----------------------------------------------------------------


def test_parse_build_defaults() -> None:
    args = cloud.make_parser().parse_args(["build", "episodes/ep001", "episodes/ep002"])
    assert args.command == "build"
    assert args.episode_dirs == [Path("episodes/ep001"), Path("episodes/ep002")]
    assert (args.style, args.channel, args.max_usd) == ("auto", "omnifacts", 5.0)
    assert args.dry_run is False and args.detach is True


def test_parse_build_options() -> None:
    args = cloud.make_parser().parse_args(
        ["build", "e1", "--style", "hud-scifi", "--channel", "other", "--max-usd", "2.5",
         "--dry-run", "--no-detach"])
    assert (args.style, args.channel, args.max_usd, args.dry_run, args.detach) == \
        ("hud-scifi", "other", 2.5, True, False)


def test_parse_other_commands() -> None:
    p = cloud.make_parser()
    assert p.parse_args(["setup"]).ref is None  # -> <project root>/assets/voice/narrator_ref.wav
    assert p.parse_args(["status"]).channel == "omnifacts"
    f = p.parse_args(["fetch", "ep002", "--out", "dl"])
    assert (f.episode, f.out, f.all) == ("ep002", Path("dl"), False)


def test_build_needs_an_episode() -> None:
    with pytest.raises(SystemExit):
        cloud.make_parser().parse_args(["build"])


def test_bad_names_rejected(two_episodes: list[Path], capsys: pytest.CaptureFixture[str]) -> None:
    backend = FakeBackend()
    assert cloud.main(["build", str(two_episodes[0]), "--channel", "../x"], backend=backend) == 2
    assert cloud.main(["build", str(two_episodes[0]), "--style", "nope"], backend=backend) == 2
    assert cloud.main(["fetch", "../../etc"], backend=backend) == 2
    assert backend.calls == []


# --- cost --------------------------------------------------------------------------


def test_resources_price() -> None:
    r = cloud.Resources(cpu=2.0, memory_mib=8192, gpu="L4")
    per_s = 0.000222 + 2 * cloud.CPU_CORE_USD_PER_S + 8 * cloud.MEMORY_GIB_USD_PER_S
    assert r.usd_per_s() == pytest.approx(per_s)
    assert r.usd(100) == pytest.approx((100 + cloud.CONTAINER_OVERHEAD_S) * per_s)
    assert cloud.Resources(cpu=4.0, memory_mib=1024).usd_per_s() == pytest.approx(
        4 * cloud.CPU_CORE_USD_PER_S + cloud.MEMORY_GIB_USD_PER_S)


def test_estimate_two_stage_cheaper_than_gpu_only() -> None:
    est = cloud.estimate(600.0)
    assert est.tts_s == pytest.approx(cloud.TTS_FIXED_S + 600 * cloud.TTS_GPU_RTF)
    assert est.render_s == pytest.approx(cloud.RENDER_FIXED_S + 600 * cloud.RENDER_RTF)
    assert est.usd == pytest.approx(sum(est.breakdown.values()), abs=1e-3)
    gpu_only = cloud.TTS_RESOURCES.usd(est.tts_s + est.render_s)
    assert est.usd < gpu_only
    assert 0.05 < est.usd < 1.0  # a 10-minute episode costs cents, not dollars


def test_narration_words(two_episodes: list[Path]) -> None:
    from omnifacts.episode import load_episode

    ep = load_episode(two_episodes[0])
    expected = sum(len(s.text["en"].split()) for s in ep.segments())
    assert cloud.narration_words(ep) == expected > 0


def test_check_budget() -> None:
    cloud.check_budget(4.99, 5.0)
    with pytest.raises(cloud.BudgetError):
        cloud.check_budget(5.01, 5.0)


def test_max_usd_stops_before_start(two_episodes: list[Path],
                                    capsys: pytest.CaptureFixture[str]) -> None:
    backend = FakeBackend()
    rc = cloud.main(["build", *map(str, two_episodes), "--max-usd", "0.01"], backend=backend)
    assert rc == 3
    assert backend.calls == []  # nothing started
    assert "--max-usd" in capsys.readouterr().err


def test_dry_run_no_backend(two_episodes: list[Path], capsys: pytest.CaptureFixture[str],
                            monkeypatch: pytest.MonkeyPatch) -> None:
    def no_modal() -> None:
        raise AssertionError("dry run must not touch Modal")

    monkeypatch.setattr(cloud, "ModalBackend", no_modal)
    assert cloud.main(["build", *map(str, two_episodes), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "ep101" in out and "ep102" in out and "total estimated: $" in out
    assert "dry run" in out


def test_dry_run_real_episode(capsys: pytest.CaptureFixture[str]) -> None:
    ep = REPO_ROOT / "episodes" / "ep002"
    if not (ep / "episode.json").is_file():
        pytest.skip("episodes/ep002 not present")
    assert cloud.main(["build", str(ep), "--dry-run"]) == 0
    assert "ep002" in capsys.readouterr().out


def test_build_runs_batch_and_prints_total(two_episodes: list[Path],
                                           capsys: pytest.CaptureFixture[str]) -> None:
    backend = FakeBackend(results=[_info("ep102"), _info("ep101")])
    rc = cloud.main(["build", *map(str, two_episodes)], backend=backend)
    assert rc == 0
    assert backend.calls == ["run detach=True"]
    assert [j.episode_id for j in backend.jobs] == ["ep101", "ep102"]
    job = backend.jobs[0]
    assert job.args()[0] == "omnifacts" and job.args()[2] == "auto" and job.args()[3] == "ep101"
    assert json.loads(job.args()[1])["id"] == "ep101"
    out = capsys.readouterr().out
    total = 2 * _info("ep101")["estimated_usd"]
    assert f"total estimated cost: ${total:.2f}" in out


def test_build_failure_exit_code(two_episodes: list[Path],
                                 capsys: pytest.CaptureFixture[str]) -> None:
    backend = FakeBackend(results=[_info("ep101"), _info("ep102", status="failed")])
    assert cloud.main(["build", *map(str, two_episodes)], backend=backend) == 1
    out = capsys.readouterr().out
    assert "failed" in out and "boom" in out


def test_duplicate_episode_rejected(two_episodes: list[Path]) -> None:
    backend = FakeBackend()
    assert cloud.main(["build", str(two_episodes[0]), str(two_episodes[0])],
                      backend=backend) == 2


# --- build_info.json -----------------------------------------------------------------


def test_build_info_format() -> None:
    info = _info("ep002")
    assert tuple(info) == cloud.BUILD_INFO_KEYS
    cloud.validate_build_info(info)
    json.loads(json.dumps(info))  # serializable
    assert info["status"] == "ok" and info["error"] is None
    assert info["duration_s"] == 1500.0
    assert info["gpu_seconds"] == 600.0 and info["cpu_seconds"] == 900.0
    assert info["started_at"] == "2026-11-18T12:00:00+00:00"
    assert info["estimated_usd"] == pytest.approx(
        sum(info["cost_breakdown"].values()), abs=1e-3)
    assert set(info["cost_breakdown"]) == {"tts_gpu", "render_cpu", "orchestrator"}


def test_build_info_failed_and_invalid() -> None:
    failed = _info("ep002", status="failed", gpu_s=0, cpu_s=0)
    cloud.validate_build_info(failed)
    assert failed["error"] == "boom"
    with pytest.raises(ValueError):
        cloud.validate_build_info({k: v for k, v in failed.items() if k != "status"})
    with pytest.raises(ValueError):
        _info("ep002", status="weird")


# --- reference voice never in the image ----------------------------------------------


def test_image_files_skip_voice(tmp_path: Path) -> None:
    for rel in ("src/omnifacts/cli.py", "src/omnifacts/__pycache__/cli.cpython-313.pyc",
                "assets/fonts/orbitron/Orbitron.ttf", "assets/voice/narrator_ref.wav",
                "assets/fonts/stray.wav", "secrets/token.json"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(b"x")
    remote = [r for _, r in cloud.image_files(tmp_path)]
    assert remote == ["/app/src/omnifacts/cli.py",
                      "/app/assets/fonts/orbitron/Orbitron.ttf"]


def test_real_image_file_list_has_no_voice() -> None:
    files = cloud.image_files()
    assert files, "project files missing"
    for local, remote in files:
        assert "voice" not in local.relative_to(REPO_ROOT).parts[:2]
        assert not remote.endswith((".wav", ".mp3")) and "/assets/voice" not in remote
        assert not local.name.startswith(("client_secret", "token"))


class _FakeImage:
    def __init__(self, ops: list[tuple[str, Any]]) -> None:
        self.ops = ops

    def _chain(self, name: str, *args: Any, **kwargs: Any) -> _FakeImage:
        return _FakeImage([*self.ops, (name, (args, kwargs))])

    def __getattr__(self, name: str) -> Callable[..., _FakeImage]:
        return lambda *a, **k: self._chain(name, *a, **k)


def _load_modal_app(monkeypatch: pytest.MonkeyPatch, *,
                    is_local: bool = True) -> tuple[types.ModuleType, list[Any]]:
    """Import omnifacts.modal_app against a fake ``modal`` (no SDK, no network)."""
    images: list[_FakeImage] = []
    functions: list[dict[str, Any]] = []
    fake = types.ModuleType("modal")

    class Image:
        @staticmethod
        def debian_slim(**kwargs: Any) -> _FakeImage:
            img = _FakeImage([("debian_slim", ((), kwargs))])
            images.append(img)
            return img

    class App:
        def __init__(self, name: str, **kwargs: Any) -> None:
            self.name = name

        def function(self, **kwargs: Any) -> Callable[[Any], Any]:
            def deco(fn: Any) -> Any:
                functions.append({"name": fn.__name__, **kwargs})
                return fn
            return deco

    class Volume:
        @staticmethod
        def from_name(name: str, **kwargs: Any) -> Any:
            return types.SimpleNamespace(name=name)

    fake.is_local = lambda: is_local  # type: ignore[attr-defined]
    fake.Image = Image  # type: ignore[attr-defined]
    fake.App = App  # type: ignore[attr-defined]
    fake.Volume = Volume  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "modal", fake)
    spec = importlib.util.spec_from_file_location(
        "_omnifacts_modal_app_test", REPO_ROOT / "src" / "omnifacts" / "modal_app.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, functions


def test_modal_app_adds_no_voice(monkeypatch: pytest.MonkeyPatch) -> None:
    mod, functions = _load_modal_app(monkeypatch)
    for image in (mod.cpu_image, mod.gpu_image):
        locals_ = [(args[0], args[1], kw.get("ignore"))
                   for name, (args, kw) in image.ops if name.startswith("add_local")]
        assert [str(Path(p).relative_to(REPO_ROOT)) for p, _, _ in locals_] == \
            ["src/omnifacts", "assets/fonts"]
        for local, _, ignore in locals_:
            assert ignore is cloud.image_ignore
        assert not any(name == "add_local_file" for name, _ in image.ops)
    assert cloud.image_ignore(Path("voice/narrator_ref.wav"))
    assert cloud.image_ignore(Path("narrator_ref.wav"))
    by_name = {f["name"]: f for f in functions}
    assert set(by_name) == {"prefetch_models", "synthesize_narration", "render_episode",
                            "build_episode"}
    assert by_name["synthesize_narration"]["gpu"] in cloud.GPU_USD_PER_S
    assert by_name["synthesize_narration"]["timeout"] >= 2 * 3600
    assert "gpu" not in by_name["render_episode"]  # the render runs on CPU only
    assert by_name["build_episode"]["timeout"] >= 4 * 3600
    assert mod.ENV["OMNIFACTS_NARRATOR_REF"] == "/data/voice/narrator_ref.wav"


def test_modal_app_deps_match_pyproject(monkeypatch: pytest.MonkeyPatch) -> None:
    mod, _ = _load_modal_app(monkeypatch)
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    def names(reqs: Any) -> set[str]:
        return {r.split(";")[0].split("[")[0].split("=")[0].split(">")[0].split("<")[0]
                .strip().lower() for r in reqs}

    assert names(mod.BASE_DEPS) == names(project["project"]["dependencies"])
    assert names(mod.CLONE_DEPS) == names(project["project"]["optional-dependencies"]["clone"])
    assert names(project["project"]["optional-dependencies"]["cloud"]) == {"modal"}


def test_image_python_installs_every_pyproject_dependency(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """pyproject skips kokoro on Python >= 3.13 (CI); the 3.12 image must still get it."""
    from packaging.requirements import Requirement

    mod, _ = _load_modal_app(monkeypatch)
    image_env = {"python_version": mod.PYTHON_VERSION, "python_full_version":
                 f"{mod.PYTHON_VERSION}.0", "sys_platform": "linux",
                 "platform_system": "Linux", "implementation_name": "cpython"}
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    wanted = {Requirement(r).name.lower() for r in project["project"]["dependencies"]
              if Requirement(r).marker is None
              or Requirement(r).marker.evaluate(image_env)}  # type: ignore[union-attr]
    assert "kokoro" in wanted
    assert wanted == {Requirement(r).name.lower() for r in mod.BASE_DEPS}
    assert all(Requirement(r).marker is None for r in (*mod.BASE_DEPS, *mod.CLONE_DEPS))


def test_keep_on_volume(monkeypatch: pytest.MonkeyPatch) -> None:
    mod, _ = _load_modal_app(monkeypatch)
    assert mod._keep_on_volume(Path("omnifacts_ep002_main.mp4"))
    assert mod._keep_on_volume(Path("build/tts/sentences/abc-24000.f32"))
    assert not mod._keep_on_volume(Path("build/video_silent.mp4"))


# --- setup / status / fetch ----------------------------------------------------------


def test_setup_uploads_without_printing(tmp_path: Path,
                                        capsys: pytest.CaptureFixture[str]) -> None:
    ref = tmp_path / "ref.wav"
    ref.write_bytes(b"RIFF-secret-voice")
    backend = FakeBackend()
    assert cloud.main(["setup", "--ref", str(ref)], backend=backend) == 0
    assert backend.files["voice/narrator_ref.wav"] == b"RIFF-secret-voice"
    out = capsys.readouterr().out
    assert "secret" not in out and "17 bytes" in out
    assert cloud.main(["setup", "--ref", str(tmp_path / "missing.wav")], backend=backend) == 2


def test_status_lists_builds(capsys: pytest.CaptureFixture[str]) -> None:
    files = {
        "builds/omnifacts/ep001/build_info.json": json.dumps(_info("ep001")).encode(),
        "builds/omnifacts/ep002/build_failed.json":
            json.dumps(_info("ep002", status="failed")).encode(),
        "builds/omnifacts/ep003/build/x.f32": b"1234",
    }
    assert cloud.main(["status"], backend=FakeBackend(files)) == 0
    out = capsys.readouterr().out
    lines = {ln.split()[0]: ln for ln in out.splitlines()[1:]}
    assert " ok " in lines["ep001"] and "failed" in lines["ep002"]
    assert "running/incomplete" in lines["ep003"]


def test_fetch_skips_work_dir(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    files = {
        "builds/omnifacts/ep002/omnifacts_ep002_main.mp4": b"video",
        "builds/omnifacts/ep002/images/credits.json": b"{}",
        "builds/omnifacts/ep002/build/x.f32": b"1234",
        "builds/omnifacts/ep0021/other.mp4": b"no",
    }
    backend = FakeBackend(files)
    assert cloud.main(["fetch", "ep002", "--out", str(tmp_path)], backend=backend) == 0
    got = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file())
    assert got == ["ep002/images/credits.json", "ep002/omnifacts_ep002_main.mp4"]
    assert cloud.main(["fetch", "ep002", "--out", str(tmp_path), "--all"], backend=backend) == 0
    assert (tmp_path / "ep002" / "build" / "x.f32").read_bytes() == b"1234"
    assert cloud.main(["fetch", "ep404", "--out", str(tmp_path)], backend=backend) == 1


def test_module_entry_point() -> None:
    import subprocess

    proc = subprocess.run([sys.executable, "-m", "omnifacts.cloud", "--help"],
                          capture_output=True, text=True, check=False)
    assert proc.returncode == 0 and "setup" in proc.stdout and "fetch" in proc.stdout


# --- missing paths on the real volume (modal raises NotFoundError) -------------------


class _MissingVolume:
    """Fake modal.Volume where nothing exists yet (fresh volume: no /builds)."""

    def listdir(self, path: str, *, recursive: bool = False) -> list[Any]:
        from modal.exception import NotFoundError

        raise NotFoundError("No such file or directory")

    def read_file(self, path: str) -> Any:
        from modal.exception import NotFoundError

        raise NotFoundError("No such file or directory")


@pytest.fixture
def missing_backend() -> cloud.ModalBackend:
    pytest.importorskip("modal")
    return cloud.ModalBackend(volume=_MissingVolume())


def test_modal_backend_missing_paths(missing_backend: cloud.ModalBackend) -> None:
    assert missing_backend.list_dir("/builds/omnifacts") == []
    assert missing_backend.read_bytes("/builds/omnifacts/ep002/build_info.json") is None


def test_status_without_builds(missing_backend: cloud.ModalBackend,
                               capsys: pytest.CaptureFixture[str]) -> None:
    assert cloud.main(["status"], backend=missing_backend) == 0
    out = capsys.readouterr()
    assert "Henüz build yok." in out.out and "Traceback" not in out.err


def test_fetch_without_builds(missing_backend: cloud.ModalBackend, tmp_path: Path,
                              capsys: pytest.CaptureFixture[str]) -> None:
    assert cloud.main(["fetch", "ep002", "--out", str(tmp_path)], backend=missing_backend) == 1
    err = capsys.readouterr().err
    assert "build bulunamadı" in err and "ep002" in err
    assert not any(tmp_path.iterdir())


def test_status_empty_volume_fake(capsys: pytest.CaptureFixture[str]) -> None:
    assert cloud.main(["status"], backend=FakeBackend()) == 0
    assert "Henüz build yok." in capsys.readouterr().out


# --- project root discovery (non-editable installs: CI) ------------------------------


def _make_checkout(path: Path, *, voice: bool = True) -> Path:
    for rel in ("src/omnifacts/cli.py", "assets/fonts/orbitron/Orbitron.ttf"):
        (path / rel).parent.mkdir(parents=True, exist_ok=True)
        (path / rel).write_bytes(b"x")
    (path / "pyproject.toml").write_text("[project]\nname = 'omnifacts'\n", encoding="utf-8")
    if voice:
        (path / "assets/voice").mkdir(parents=True, exist_ok=True)
        (path / "assets/voice/narrator_ref.wav").write_bytes(b"RIFF")
    return path


def _site_packages_file(tmp_path: Path) -> Path:
    """Where cloud.py lives after ``pip install .``: no assets/ next to it."""
    f = tmp_path / "venv/lib/python3.13/site-packages/omnifacts/cloud.py"
    f.parent.mkdir(parents=True)
    f.write_text("", encoding="utf-8")
    return f


def test_root_from_env(tmp_path: Path) -> None:
    repo = _make_checkout(tmp_path / "repo")
    root = cloud.find_project_root(env={cloud.ROOT_ENV: str(repo)}, cwd=tmp_path,
                                   here=_site_packages_file(tmp_path))
    assert root == repo.resolve()


def test_root_env_must_be_a_checkout(tmp_path: Path) -> None:
    _make_checkout(tmp_path / "repo")
    with pytest.raises(cloud.ProjectRootError, match=cloud.ROOT_ENV):
        cloud.find_project_root(env={cloud.ROOT_ENV: str(tmp_path)},
                                cwd=tmp_path / "repo")


def test_root_from_cwd_and_parents(tmp_path: Path) -> None:
    repo = _make_checkout(tmp_path / "repo")
    here = _site_packages_file(tmp_path)
    assert cloud.find_project_root(env={}, cwd=repo, here=here) == repo.resolve()
    sub = repo / "episodes" / "ep003"
    sub.mkdir(parents=True)
    assert cloud.find_project_root(env={}, cwd=sub, here=here) == repo.resolve()


def test_root_falls_back_to_source_tree(tmp_path: Path) -> None:
    repo = _make_checkout(tmp_path / "repo")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    here = repo / "src" / "omnifacts" / "cloud.py"
    assert cloud.find_project_root(env={}, cwd=elsewhere, here=here) == repo.resolve()


def test_root_not_found_is_clear(tmp_path: Path) -> None:
    with pytest.raises(cloud.ProjectRootError, match="repository root"):
        cloud.find_project_root(env={}, cwd=tmp_path, here=_site_packages_file(tmp_path))


def test_image_dirs_from_cwd_root_skip_voice(tmp_path: Path,
                                             monkeypatch: pytest.MonkeyPatch) -> None:
    repo = _make_checkout(tmp_path / "repo")
    monkeypatch.delenv(cloud.ROOT_ENV, raising=False)
    monkeypatch.chdir(repo)
    dirs = cloud.image_dirs()
    assert [d.relative_to(repo.resolve()).as_posix() for d, _ in dirs] == \
        ["src/omnifacts", "assets/fonts"]
    remote = [r for _, r in cloud.image_files()]
    assert remote == ["/app/src/omnifacts/cli.py", "/app/assets/fonts/orbitron/Orbitron.ttf"]
    assert all("voice" not in r for r in remote)


def test_image_dirs_missing_fonts(tmp_path: Path) -> None:
    repo = _make_checkout(tmp_path / "repo")
    (repo / "assets/fonts/orbitron/Orbitron.ttf").unlink()
    (repo / "assets/fonts/orbitron").rmdir()
    (repo / "assets/fonts").rmdir()
    with pytest.raises(cloud.ProjectRootError, match="fonts"):
        cloud.image_dirs(repo)


def test_modal_app_uses_cwd_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = _make_checkout(tmp_path / "repo")
    monkeypatch.delenv(cloud.ROOT_ENV, raising=False)
    monkeypatch.chdir(repo)
    mod, _ = _load_modal_app(monkeypatch)
    added = [Path(args[0]) for name, (args, _) in mod.cpu_image.ops if name == "add_local_dir"]
    assert added == [repo.resolve() / "src/omnifacts", repo.resolve() / "assets/fonts"]


def test_modal_app_in_container_adds_nothing(monkeypatch: pytest.MonkeyPatch,
                                             tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)  # no checkout here, like /root in a container

    def boom(**_: Any) -> Path:
        raise AssertionError("a container must not look for the project root")

    monkeypatch.setattr(cloud, "find_project_root", boom)
    mod, _ = _load_modal_app(monkeypatch, is_local=False)
    for image in (mod.cpu_image, mod.gpu_image):
        assert not [n for n, _ in image.ops if n.startswith("add_local")]


def test_setup_default_reference_from_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                           capsys: pytest.CaptureFixture[str]) -> None:
    repo = _make_checkout(tmp_path / "repo")
    monkeypatch.setenv(cloud.ROOT_ENV, str(repo))
    backend = FakeBackend()
    assert cloud.main(["setup"], backend=backend) == 0
    assert backend.files["voice/narrator_ref.wav"] == b"RIFF"


def test_cli_reports_missing_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                  capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv(cloud.ROOT_ENV, str(tmp_path))
    assert cloud.main(["setup"], backend=FakeBackend()) == 2
    assert cloud.ROOT_ENV in capsys.readouterr().err
