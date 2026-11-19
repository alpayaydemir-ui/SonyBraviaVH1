"""``omnifacts.upload`` with a fake YouTube client: no network, no OAuth."""

from __future__ import annotations

import argparse
import io
import json
import stat
from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from PIL import Image

from omnifacts import upload
from omnifacts.upload import (
    AlreadyUploaded,
    ChannelMismatch,
    Console,
    MissingClientSecret,
    Redactor,
    build_plan,
    get_credentials,
    main,
    run_upload,
)

DESCRIPTION = "Ten facts about space.\n\n#SpaceFacts #OmniFacts"
TAGS = "space facts, NASA, black holes, OmniFacts"

# Fake secrets: none of these may ever show up in stdout / stderr.
FAKE_CLIENT_SECRET = "fake-client-secret-Zq81xLw"
FAKE_ACCESS_TOKEN = "fake-access-token-9QpL2mV7"
FAKE_REFRESH_TOKEN = "fake-refresh-token-Tt55Hh0k"
SECRETS = (FAKE_CLIENT_SECRET, FAKE_ACCESS_TOKEN, FAKE_REFRESH_TOKEN)


# --- fixtures ----------------------------------------------------------------------------


def _write_sections(path: Path, **sections: str) -> None:
    path.write_text("".join(f"=== {k} ===\n{v}\n\n" for k, v in sections.items()),
                    encoding="utf-8")


def make_out_dir(root: Path, *, title: str = "10 Space Facts You Never Knew",
                 description: str = DESCRIPTION, tags: str = TAGS) -> Path:
    out = root / "out" / "ep999"
    out.mkdir(parents=True)
    (out / "omnifacts_ep999_main.mp4").write_bytes(b"\0" * 4096)
    _write_sections(out / "metadata_en.txt", TITLE=title, DESCRIPTION=description, TAGS=tags)
    for lang, word in (("es", "Datos"), ("pt", "Fatos"), ("tr", "Gerçekler")):
        _write_sections(out / f"translations_{lang}.txt", TITLE=f"10 {word} ({lang})",
                        DESCRIPTION=f"{word} description ({lang})")
    Image.new("RGB", (64, 36), (10, 20, 30)).save(out / "thumbnail_en.png")
    (out / "subs_en.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nHi\n", encoding="utf-8")
    return out


@pytest.fixture
def out_dir(tmp_path: Path) -> Path:
    return make_out_dir(tmp_path)


class FakeHttpError(Exception):
    """Shaped like ``googleapiclient.errors.HttpError`` (``resp.status``, ``content``)."""

    def __init__(self, status: int, reason: str, message: str = "") -> None:
        super().__init__(f"<HttpError {status} {reason} {message}>")
        self.resp = SimpleNamespace(status=status)
        self.content = json.dumps(
            {"error": {"errors": [{"reason": reason, "message": message}]}}).encode()
        self.reason = message or reason


class FakeRequest:
    def __init__(self, result: Any, errors: list[BaseException]) -> None:
        self.result = result
        self.errors = errors

    def execute(self) -> Any:
        if self.errors:
            raise self.errors.pop(0)
        return self.result


class FakeInsert:
    def __init__(self, video_id: str, progress: list[float], errors: list[BaseException]) -> None:
        self.video_id = video_id
        self.progress = list(progress)
        self.errors = errors

    def next_chunk(self) -> tuple[Any, Any]:
        if self.errors:
            raise self.errors.pop(0)
        if self.progress:
            value = self.progress.pop(0)
            return SimpleNamespace(progress=lambda: value), None
        return None, {"id": self.video_id}


class _Resource:
    def __init__(self, yt: FakeYouTube, name: str) -> None:
        self.yt = yt
        self.name = name

    def __getattr__(self, method: str) -> Callable[..., Any]:
        def call(**kwargs: Any) -> Any:
            return self.yt.request(self.name, method, kwargs)
        return call


class FakeYouTube:
    def __init__(self, *, handle: str = "@omnifacts_1907", title: str = "OmniFacts",
                 video_id: str = "vid12345678",
                 errors: dict[str, list[BaseException]] | None = None) -> None:
        self.handle = handle
        self.title = title
        self.video_id = video_id
        self.errors = errors or {}
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.video_status: dict[str, Any] = {  # videos.list(part=status) answer
            "privacyStatus": "private", "publishAt": "2026-11-19T20:00:00Z",
            "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True,
            "license": "youtube", "embeddable": True, "uploadStatus": "uploaded"}

    def request(self, name: str, method: str, kwargs: dict[str, Any]) -> Any:
        key = f"{name}.{method}"
        self.calls.append((key, kwargs))
        errors = self.errors.setdefault(key, [])
        if key == "channels.list":
            return FakeRequest({"items": [{"id": "UCfake", "snippet": {
                "title": self.title, "customUrl": self.handle}}]}, errors)
        if key == "videos.insert":
            return FakeInsert(self.video_id, [0.25, 0.5, 0.75], errors)
        if key == "thumbnails.set":
            return FakeRequest({"items": []}, errors)
        if key == "captions.insert":
            return FakeRequest({"id": "cap1"}, errors)
        if key == "videos.list":
            return FakeRequest({"items": [{"id": kwargs.get("id"),
                                           "status": dict(self.video_status)}]}, errors)
        if key == "videos.update":
            return FakeRequest(kwargs.get("body"), errors)
        raise AssertionError(f"unexpected call {key}")

    def __getattr__(self, name: str) -> Callable[[], _Resource]:
        if name in ("channels", "videos", "thumbnails", "captions"):
            return lambda: _Resource(self, name)
        raise AttributeError(name)

    def names(self) -> list[str]:
        return [name for name, _ in self.calls]

    def kwargs(self, name: str) -> dict[str, Any]:
        return next(kw for n, kw in self.calls if n == name)


def fake_media(path: Path, mimetype: str, resumable: bool) -> dict[str, Any]:
    return {"path": path, "mimetype": mimetype, "resumable": resumable}


def quiet() -> Console:
    return Console(out=io.StringIO(), err=io.StringIO())


def output(console: Console) -> str:
    assert isinstance(console.out, io.StringIO) and isinstance(console.err, io.StringIO)
    return console.out.getvalue() + console.err.getvalue()


def no_connect(client_secret: Path, token: Path, console: Console) -> Any:
    raise AssertionError("OAuth / network must not be touched")


def run_main(argv: list[str], yt: FakeYouTube | None = None, *,
             console: Console | None = None,
             sleeps: list[float] | None = None) -> tuple[int, Console]:
    console = console or quiet()

    def connect(client_secret: Path, token: Path, c: Console) -> Any:
        assert yt is not None, "OAuth / network must not be touched"
        return yt

    sleep_log = sleeps if sleeps is not None else []
    code = main(argv, connect_fn=connect, media_factory=fake_media,
                sleep=sleep_log.append, console=console)
    return code, console


# --- insert body ------------------------------------------------------------------------------


def test_insert_body(out_dir: Path) -> None:
    plan = build_plan(out_dir)
    assert plan.problems == []
    snippet, status = plan.body["snippet"], plan.body["status"]
    assert snippet["title"] == "10 Space Facts You Never Knew"
    assert snippet["description"] == DESCRIPTION
    assert snippet["tags"] == ["space facts", "NASA", "black holes", "OmniFacts"]
    assert snippet["categoryId"] == "28"
    assert snippet["defaultLanguage"] == "en"
    assert snippet["defaultAudioLanguage"] == "en"
    assert status == {"privacyStatus": "private", "selfDeclaredMadeForKids": False,
                      "containsSyntheticMedia": True}
    assert set(plan.body["localizations"]) == {"es", "pt"}  # never tr
    assert plan.body["localizations"]["es"] == {"title": "10 Datos (es)",
                                                "description": "Datos description (es)"}
    assert any("translations_tr.txt" in note for note in plan.notes)


def test_insert_call_sends_body(out_dir: Path) -> None:
    yt = FakeYouTube()
    code, console = run_main([str(out_dir), "--privacy", "unlisted"], yt)
    assert code == 0, output(console)
    kw = yt.kwargs("videos.insert")
    assert kw["part"] == "snippet,status,localizations"
    assert kw["body"]["status"]["privacyStatus"] == "unlisted"
    assert set(kw["body"]["localizations"]) == {"es", "pt"}
    assert kw["media_body"] == {"path": out_dir / "omnifacts_ep999_main.mp4",
                                "mimetype": "video/mp4", "resumable": True}
    text = output(console)
    assert "%25" in text and "%100" in text  # progress
    assert "Bağlı kanal: OmniFacts (@omnifacts_1907" in text


def test_no_localizations_without_translation_files(tmp_path: Path) -> None:
    out = make_out_dir(tmp_path)
    for lang in ("es", "pt", "tr"):
        (out / f"translations_{lang}.txt").unlink()
    plan = build_plan(out)
    assert "localizations" not in plan.body
    assert upload.insert_parts(plan.body) == "snippet,status"


# --- publishAt -------------------------------------------------------------------------------------


def test_publish_at_forces_private(out_dir: Path) -> None:
    now = datetime(2026, 11, 18, 12, 0, tzinfo=UTC)
    when = upload.parse_publish_at("2026-11-20T18:00:00+03:00")
    plan = build_plan(out_dir, privacy="public", publish_at=when, now=now)
    assert plan.problems == []
    assert plan.body["status"]["privacyStatus"] == "private"
    assert plan.body["status"]["publishAt"] == "2026-11-20T15:00:00Z"
    assert any("--privacy public yok sayıldı" in note for note in plan.notes)


def test_publish_at_in_the_past_is_rejected(out_dir: Path) -> None:
    past = datetime.now(UTC) - timedelta(hours=1)
    plan = build_plan(out_dir, publish_at=past)
    assert any("geçmişte" in p for p in plan.problems)


def test_publish_at_needs_timezone() -> None:
    with pytest.raises(argparse.ArgumentTypeError, match="saat dilimi"):
        upload.parse_publish_at("2026-11-20T18:00:00")
    with pytest.raises(argparse.ArgumentTypeError, match="ISO 8601"):
        upload.parse_publish_at("tomorrow")
    zulu = upload.parse_publish_at("2026-11-20T18:00:00Z")
    assert zulu.utcoffset() == timedelta(0)
    assert upload.format_publish_at(
        datetime(2026, 1, 1, 3, 0, tzinfo=timezone(timedelta(hours=3)))) == "2026-01-01T00:00:00Z"


def test_publish_at_cli(out_dir: Path) -> None:
    yt = FakeYouTube()
    when = (datetime.now(UTC) + timedelta(days=2)).replace(microsecond=0)
    code, console = run_main([str(out_dir), "--publish-at", when.isoformat()], yt)
    assert code == 0, output(console)
    status = yt.kwargs("videos.insert")["body"]["status"]
    assert status["privacyStatus"] == "private"
    assert status["publishAt"] == upload.format_publish_at(when)
    result = json.loads((out_dir / "upload_result.json").read_text())
    assert result["publish_at"] == status["publishAt"]


# --- limits ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(("kwargs", "fragment"), [
    ({"title": "x" * 101}, "başlık çok uzun: 101 > 100"),
    ({"title": "a <b> title"}, "'<' ve '>'"),
    ({"description": "d" * 5001}, "açıklama çok uzun: 5001 karakter"),
    ({"description": "ğ" * 2600}, "2600 karakter / 5200 bayt"),  # bytes count too
    ({"tags": ", ".join(f"tag{i:03d}" for i in range(80))}, "etiketler çok uzun"),
])
def test_limits(tmp_path: Path, kwargs: dict[str, str], fragment: str) -> None:
    out = make_out_dir(tmp_path, **kwargs)
    plan = build_plan(out)
    assert any(fragment in p for p in plan.problems), plan.problems
    code, console = run_main([str(out)])  # rejected before any OAuth / network
    assert code == 1
    assert fragment in output(console)
    assert not (out / "upload_result.json").exists()


def test_limits_at_the_edge(tmp_path: Path) -> None:
    out = make_out_dir(tmp_path, title="t" * 100, description="d" * 5000)
    assert build_plan(out).problems == []


def test_tags_length_counts_quotes_and_commas() -> None:
    assert upload.tags_length(["a", "b c"]) == 1 + (3 + 2) + 1
    assert upload.tags_length([]) == 0
    assert upload.check_tags(["x" * 500])[0] == []
    assert upload.check_tags(["x" * 250, "y" * 250])[0] != []  # 501 with the comma


def test_localized_limits_checked(tmp_path: Path) -> None:
    out = make_out_dir(tmp_path)
    _write_sections(out / "translations_pt.txt", TITLE="p" * 120, DESCRIPTION="ok")
    plan = build_plan(out)
    assert any(p.startswith("pt başlık çok uzun") for p in plan.problems)


# --- thumbnail and captions ----------------------------------------------------------------------


def test_thumbnail_and_caption_calls(out_dir: Path) -> None:
    yt = FakeYouTube()
    code, console = run_main([str(out_dir)], yt)
    assert code == 0, output(console)
    assert yt.names() == ["channels.list", "videos.insert", "thumbnails.set", "captions.insert"]
    thumb = yt.kwargs("thumbnails.set")
    assert thumb["videoId"] == "vid12345678"
    assert thumb["media_body"]["path"] == out_dir / "thumbnail_en.png"
    assert thumb["media_body"]["mimetype"] == "image/png"
    cap = yt.kwargs("captions.insert")
    assert cap["part"] == "snippet"
    assert cap["body"] == {"snippet": {"videoId": "vid12345678", "language": "en",
                                       "name": "English", "isDraft": False}}
    assert cap["media_body"]["path"] == out_dir / "subs_en.srt"


def test_big_thumbnail_becomes_jpeg(tmp_path: Path) -> None:
    src = tmp_path / "big.png"
    noise = Image.effect_noise((400, 225), 80).convert("RGB")
    noise.save(src)
    limit = src.stat().st_size // 2
    work = tmp_path / "work"
    work.mkdir()
    path, mime, note = upload.prepare_thumbnail(src, work, limit=limit)
    assert mime == "image/jpeg" and path.suffix == ".jpg"
    assert path.stat().st_size <= limit
    assert "JPEG" in note
    small, mime2, _ = upload.prepare_thumbnail(src, work, limit=10 * 1024 * 1024)
    assert small == src and mime2 == "image/png"


def test_thumbnail_failure_is_recorded_not_fatal(out_dir: Path) -> None:
    yt = FakeYouTube(errors={"thumbnails.set": [FakeHttpError(403, "forbidden",
                                                              "verify your account")]})
    code, console = run_main([str(out_dir)], yt)
    assert code == 0, output(console)
    result = json.loads((out_dir / "upload_result.json").read_text())
    assert result["thumbnail"].startswith("failed: thumbnails.set")
    assert result["caption"] == "ok (cap1)"


# --- channel check -------------------------------------------------------------------------------


def test_wrong_channel_stops(out_dir: Path) -> None:
    yt = FakeYouTube(handle="@someoneelse", title="Other")
    code, console = run_main([str(out_dir)], yt)
    assert code == 1
    assert yt.names() == ["channels.list"]  # nothing uploaded
    assert "yanlış kanal: Other (@someoneelse); beklenen @OmniFacts_1907" in output(console)
    assert not (out_dir / "upload_result.json").exists()


def test_expect_channel_override(out_dir: Path) -> None:
    yt = FakeYouTube(handle="@testchannel", title="Test Channel")
    code, console = run_main([str(out_dir), "--expect-channel", "@TestChannel"], yt)
    assert code == 0, output(console)
    with pytest.raises(ChannelMismatch):
        run_upload(build_plan(out_dir), FakeYouTube(handle="@x"), quiet(),
                   expect_channel="UCother", force=True, media_factory=fake_media,
                   sleep=lambda s: None)


def test_channel_matches() -> None:
    ch = upload.Channel("UC123", "OmniFacts", "@omnifacts_1907")
    assert upload.channel_matches(ch, "@OmniFacts_1907")
    assert upload.channel_matches(ch, "OmniFacts_1907")
    assert upload.channel_matches(ch, "UC123")
    assert upload.channel_matches(ch, "omnifacts")  # title
    assert not upload.channel_matches(ch, "@OmniFacts")
    assert not upload.channel_matches(upload.Channel("UC9", "OmniFacts", "@fake"),
                                      "@OmniFacts_1907")


# --- result file and re-upload guard ---------------------------------------------------------------


def test_result_file_and_reupload_guard(out_dir: Path) -> None:
    yt = FakeYouTube()
    code, console = run_main([str(out_dir)], yt)
    assert code == 0, output(console)
    result = json.loads((out_dir / "upload_result.json").read_text())
    assert result["video_id"] == "vid12345678"
    assert result["url"] == "https://youtu.be/vid12345678"
    assert result["privacy"] == "private"
    assert result["thumbnail"] == "ok"
    assert result["caption"] == "ok (cap1)"
    assert result["localizations"] == ["es", "pt"]
    assert result["channel"]["handle"] == "@omnifacts_1907"
    datetime.fromisoformat(result["uploaded_at"])
    assert "Yayın kilidi" in output(console)  # publish-lock warning at the end

    again = FakeYouTube(video_id="vid2")
    code, console = run_main([str(out_dir)], None)  # refused before OAuth
    assert code == 1
    assert "zaten yüklendi (video vid12345678" in output(console)
    assert "--force" in output(console)

    code, console = run_main([str(out_dir), "--force"], again)
    assert code == 0, output(console)
    assert json.loads((out_dir / "upload_result.json").read_text())["video_id"] == "vid2"
    archived = list(out_dir.glob("upload_result.*.json"))
    assert len(archived) == 1
    assert json.loads(archived[0].read_text())["video_id"] == "vid12345678"


def test_guard_raises_directly(out_dir: Path) -> None:
    upload.write_result(out_dir, {"video_id": "abc", "url": "https://youtu.be/abc"})
    with pytest.raises(AlreadyUploaded):
        upload.check_not_uploaded(out_dir, force=False)
    assert upload.check_not_uploaded(out_dir, force=True) == {
        "video_id": "abc", "url": "https://youtu.be/abc"}


# --- retries and quota ----------------------------------------------------------------------------


def test_network_errors_are_retried_with_backoff(out_dir: Path) -> None:
    yt = FakeYouTube(errors={"videos.insert": [FakeHttpError(503, "backendError"),
                                               ConnectionResetError("reset"),
                                               TimeoutError("timed out")]})
    sleeps: list[float] = []
    code, console = run_main([str(out_dir)], yt, sleeps=sleeps)
    assert code == 0, output(console)
    assert len(sleeps) == 3
    assert 1 <= sleeps[0] < 2 and 2 <= sleeps[1] < 3 and 4 <= sleeps[2] < 5
    assert "yeniden denenecek (1/8)" in output(console)


def test_retries_give_up(out_dir: Path) -> None:
    errors: list[BaseException] = [FakeHttpError(500, "backendError")
                                   for _ in range(upload.MAX_RETRIES + 1)]
    yt = FakeYouTube(errors={"videos.insert": errors})
    code, console = run_main([str(out_dir)], yt)
    assert code == 1
    assert "videos.insert başarısız (8 yeniden denemeden sonra): HTTP 500" in output(console)


def test_quota_exceeded_message(out_dir: Path) -> None:
    yt = FakeYouTube(errors={"videos.insert": [FakeHttpError(403, "quotaExceeded")]})
    sleeps: list[float] = []
    code, console = run_main([str(out_dir)], yt, sleeps=sleeps)
    assert code == 1
    assert sleeps == []  # not retried
    text = output(console)
    assert "kotası doldu (quotaExceeded)" in text
    assert "10000" in text and "1600" in text


def test_quota_on_thumbnail_skips_captions(out_dir: Path) -> None:
    yt = FakeYouTube(errors={"thumbnails.set": [FakeHttpError(403, "quotaExceeded")]})
    code, console = run_main([str(out_dir)], yt)
    assert code == 0
    result = json.loads((out_dir / "upload_result.json").read_text())
    assert result["thumbnail"] == "failed: quotaExceeded"
    assert result["caption"] == "skipped: kota doldu"
    assert "captions.insert" not in yt.names()


# --- OAuth: client secret, token file -----------------------------------------------------------


def write_client_secret(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"installed": {
        "client_id": "1234-fake.apps.googleusercontent.com",
        "client_secret": FAKE_CLIENT_SECRET,
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
        "redirect_uris": ["http://localhost"],
    }}))
    path.chmod(0o600)
    return path


class FakeCreds:
    def __init__(self, *, valid: bool = True, expired: bool = False) -> None:
        self.token = FAKE_ACCESS_TOKEN
        self.refresh_token = FAKE_REFRESH_TOKEN
        self.client_secret = FAKE_CLIENT_SECRET
        self.valid = valid
        self.expired = expired

    def has_scopes(self, scopes: list[str]) -> bool:
        return True

    def to_json(self) -> str:
        return json.dumps({"token": self.token, "refresh_token": self.refresh_token,
                           "client_secret": self.client_secret,
                           "scopes": list(upload.SCOPES)})


def test_missing_client_secret_message(tmp_path: Path) -> None:
    missing = tmp_path / "nope" / "client_secret.json"
    with pytest.raises(MissingClientSecret) as info:
        get_credentials(missing, tmp_path / "token.json", quiet(),
                        run_flow=lambda p: pytest.fail("no flow without a client file"))
    text = str(info.value)
    for fragment in (str(missing), "YouTube Data API v3", "Desktop app", "Download JSON",
                     "Test users", "chmod 600", "--client-secret"):
        assert fragment in text, fragment


def test_missing_client_secret_via_cli(tmp_path: Path, out_dir: Path) -> None:
    console = quiet()
    missing = tmp_path / "client_secret.json"
    code = main([str(out_dir), "--client-secret", str(missing)], media_factory=fake_media,
                console=console)
    assert code == 1
    assert "OAuth istemci dosyası bulunamadı" in output(console)
    assert "Yapılacaklar:" in output(console)


def test_web_client_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "client_secret.json"
    path.write_text(json.dumps({"web": {"client_secret": FAKE_CLIENT_SECRET}}))
    console = quiet()
    with pytest.raises(upload.UploadError, match="Desktop app") as info:
        get_credentials(path, tmp_path / "token.json", console, run_flow=lambda p: FakeCreds())
    assert FAKE_CLIENT_SECRET not in str(info.value)


def test_token_file_permissions(tmp_path: Path) -> None:
    secret = write_client_secret(tmp_path / "cfg" / "client_secret.json")
    token = tmp_path / "newcfg" / "token.json"
    creds = get_credentials(secret, token, quiet(), run_flow=lambda p: FakeCreds())
    assert creds.token == FAKE_ACCESS_TOKEN
    assert stat.S_IMODE(token.stat().st_mode) == 0o600
    assert stat.S_IMODE(token.parent.stat().st_mode) == 0o700
    assert json.loads(token.read_text())["refresh_token"] == FAKE_REFRESH_TOKEN


def test_token_permissions_tightened_and_reused(tmp_path: Path) -> None:
    secret = write_client_secret(tmp_path / "cfg" / "client_secret.json")
    token = tmp_path / "cfg" / "token.json"
    token.write_text(FakeCreds().to_json())
    token.chmod(0o644)
    console = quiet()
    get_credentials(secret, token, console, load_token=lambda p: FakeCreds(),
                    run_flow=lambda p: pytest.fail("cached token must be reused"))
    assert stat.S_IMODE(token.stat().st_mode) == 0o600
    assert "izinleri 600 yapıldı" in output(console)


def test_expired_token_is_refreshed(tmp_path: Path) -> None:
    secret = write_client_secret(tmp_path / "cfg" / "client_secret.json")
    token = tmp_path / "cfg" / "token.json"
    token.write_text(FakeCreds().to_json())
    token.chmod(0o600)
    refreshed: list[Any] = []

    def refresh(creds: Any) -> None:
        refreshed.append(creds)
        creds.valid, creds.expired = True, False

    console = quiet()
    get_credentials(secret, token, console, load_token=lambda p: FakeCreds(valid=False,
                                                                           expired=True),
                    refresh=refresh, run_flow=lambda p: pytest.fail("refresh, not a new flow"))
    assert len(refreshed) == 1
    assert "Token yenilendi" in output(console)
    assert stat.S_IMODE(token.stat().st_mode) == 0o600


def test_failed_refresh_falls_back_to_browser(tmp_path: Path) -> None:
    secret = write_client_secret(tmp_path / "cfg" / "client_secret.json")
    token = tmp_path / "cfg" / "token.json"
    token.write_text(FakeCreds().to_json())
    token.chmod(0o600)
    flows: list[Path] = []

    def bad_refresh(creds: Any) -> None:
        raise RuntimeError(f"invalid_grant for {FAKE_REFRESH_TOKEN}")

    def flow(path: Path) -> FakeCreds:
        flows.append(path)
        return FakeCreds()

    console = quiet()
    get_credentials(secret, token, console,
                    load_token=lambda p: FakeCreds(valid=False, expired=True),
                    refresh=bad_refresh, run_flow=flow)
    assert flows == [secret]
    assert "token yenilenemedi (RuntimeError)" in output(console)
    assert FAKE_REFRESH_TOKEN not in output(console)


# --- no secrets in output -----------------------------------------------------------------------


def test_no_secrets_in_output(tmp_path: Path, out_dir: Path,
                              capsys: pytest.CaptureFixture[str]) -> None:
    secret = write_client_secret(tmp_path / "cfg" / "client_secret.json")
    token = tmp_path / "cfg" / "token.json"
    # error messages that quote the secrets, as a buggy library might
    yt = FakeYouTube(errors={
        "thumbnails.set": [FakeHttpError(400, "invalid", f"bad token {FAKE_ACCESS_TOKEN}")],
        "captions.insert": [RuntimeError(f"refresh={FAKE_REFRESH_TOKEN} "
                                         f"secret={FAKE_CLIENT_SECRET} ya29.realLooking-Token "
                                         "1//0gRealLookingRefreshTok GOCSPX-RealLooking")],
    })

    def connect(client_secret: Path, token_path: Path, console: Console) -> Any:
        get_credentials(client_secret, token_path, console, run_flow=lambda p: FakeCreds())
        return yt

    code = main([str(out_dir), "--client-secret", str(secret), "--token", str(token)],
                connect_fn=connect, media_factory=fake_media, sleep=lambda s: None)
    assert code == 0
    captured = capsys.readouterr()
    text = captured.out + captured.err
    assert "***" in text  # the errors were reported, redacted
    for value in (*SECRETS, "ya29.realLooking", "1//0gRealLooking", "GOCSPX-RealLooking"):
        assert value not in text, value
    stored = (out_dir / "upload_result.json").read_text()
    for value in SECRETS:
        assert value not in stored
    assert FAKE_REFRESH_TOKEN in token.read_text()  # but the token file has it (600)


def test_unexpected_error_is_redacted(out_dir: Path, tmp_path: Path) -> None:
    console = quiet()
    console.redact.add(FAKE_ACCESS_TOKEN)

    def connect(client_secret: Path, token: Path, c: Console) -> Any:
        raise ValueError(f"boom {FAKE_ACCESS_TOKEN}")

    code = main([str(out_dir)], connect_fn=connect, media_factory=fake_media, console=console)
    assert code == 1
    assert "beklenmeyen hata: ValueError: boom ***" in output(console)


def test_redactor() -> None:
    r = Redactor()
    r.add("abc", "supersecretvalue", None)
    r.add_mapping({"installed": {"client_secret": "nested-secret-1", "client_id": "id-123456"}})
    text = r("x supersecretvalue abc nested-secret-1 id-123456 ya29.A0b-c_d 1//abcdefghijkl")
    assert text == "x *** abc *** id-123456 *** ***"


# --- dry run ------------------------------------------------------------------------------------


def test_dry_run_touches_nothing(out_dir: Path) -> None:
    console = quiet()
    code = main([str(out_dir), "--dry-run", "--client-secret", "/nonexistent/cs.json"],
                connect_fn=no_connect, media_factory=fake_media, console=console)
    assert code == 0
    text = output(console)
    assert "DENEME MODU" in text
    assert "omnifacts_ep999_main.mp4" in text and "thumbnail_en.png" in text
    assert '"categoryId": "28"' in text and '"containsSyntheticMedia": true' in text
    assert '"es"' in text and '"pt"' in text and '"tr"' not in text
    assert "Tahmini kota: 2051 birim" in text
    assert "YOK" in text  # client file missing is reported, not an error in dry run
    assert "Sonuç: hazır" in text
    assert not (out_dir / "upload_result.json").exists()


def test_dry_run_reports_problems(tmp_path: Path) -> None:
    out = make_out_dir(tmp_path, title="x" * 120)
    upload.write_result(out, {"video_id": "old1"})
    console = quiet()
    code = main([str(out), "--dry-run"], connect_fn=no_connect, console=console)
    assert code == 1
    text = output(console)
    assert "✗ en başlık çok uzun" in text
    assert "zaten yüklendi (video old1" in text
    assert "2 sorun var" in text


# --- --resume and the thumbnail verification hint ------------------------------------------


THUMB_403 = ("The authenticated user doesn't have permissions to upload and set custom "
             "video thumbnails.")


def test_thumbnail_403_prints_verify_hint(out_dir: Path) -> None:
    yt = FakeYouTube(errors={"thumbnails.set": [FakeHttpError(403, "forbidden", THUMB_403)]})
    code, console = run_main([str(out_dir)], yt)
    assert code == 0
    assert ("Kanal doğrulanmamış: https://www.youtube.com/verify adresinden telefonla "
            "doğrula, sonra `--resume` çalıştır.") in output(console)


def test_resume_retries_only_failed_steps(out_dir: Path) -> None:
    first = FakeYouTube(errors={"thumbnails.set": [FakeHttpError(403, "forbidden", THUMB_403)]})
    assert run_main([str(out_dir)], first)[0] == 0
    before = json.loads((out_dir / "upload_result.json").read_text())
    assert before["thumbnail"].startswith("failed") and before["caption"] == "ok (cap1)"

    yt = FakeYouTube(video_id="must-not-be-used")
    code, console = run_main([str(out_dir), "--resume"], yt)
    assert code == 0, output(console)
    assert yt.names() == ["channels.list", "thumbnails.set"]  # no video, no caption
    assert yt.kwargs("thumbnails.set")["videoId"] == "vid12345678"
    after = json.loads((out_dir / "upload_result.json").read_text())
    assert after["video_id"] == "vid12345678"
    assert after["thumbnail"] == "ok" and after["caption"] == "ok (cap1)"
    assert after["uploaded_at"] == before["uploaded_at"]
    datetime.fromisoformat(after["resumed_at"])
    assert not list(out_dir.glob("upload_result.*.json"))  # nothing archived

    code, console = run_main([str(out_dir), "--resume"], None)  # nothing left: no OAuth
    assert code == 0
    assert "Eksik adım yok" in output(console)


def test_resume_retries_missing_and_pending_steps(out_dir: Path) -> None:
    upload.write_result(out_dir, {"video_id": "old1", "thumbnail": "pending",
                                  "channel": {"id": "UCfake"}})
    yt = FakeYouTube()
    code, console = run_main([str(out_dir), "--resume"], yt)
    assert code == 0, output(console)
    assert yt.names() == ["channels.list", "thumbnails.set", "captions.insert"]
    assert yt.kwargs("captions.insert")["body"]["snippet"]["videoId"] == "old1"


def test_resume_failure_is_recorded_again(out_dir: Path) -> None:
    upload.write_result(out_dir, {"video_id": "old1", "thumbnail": "failed: x",
                                  "caption": "ok (c)"})
    yt = FakeYouTube(errors={"thumbnails.set": [FakeHttpError(403, "forbidden", THUMB_403)]})
    code, console = run_main([str(out_dir), "--resume"], yt)
    assert code == 0
    result = json.loads((out_dir / "upload_result.json").read_text())
    assert result["thumbnail"].startswith("failed: thumbnails.set başarısız: HTTP 403")
    assert "youtube.com/verify" in output(console)


def test_resume_without_result_file(out_dir: Path) -> None:
    code, console = run_main([str(out_dir), "--resume"], None)
    assert code == 1
    assert "henüz yüklenmemiş" in output(console)


def test_resume_wrong_channel(out_dir: Path) -> None:
    upload.write_result(out_dir, {"video_id": "old1", "thumbnail": "failed: x",
                                  "channel": {"id": "UCoriginal"}})
    yt = FakeYouTube()  # same handle, but channel id UCfake differs from the record
    code, console = run_main([str(out_dir), "--resume"], yt)
    assert code == 1
    assert yt.names() == ["channels.list"]
    assert "yanlış kanal" in output(console)


def test_resume_dry_run_is_offline(out_dir: Path) -> None:
    upload.write_result(out_dir, {"video_id": "old1", "thumbnail": "failed: x",
                                  "caption": "ok (c)"})
    code, console = run_main([str(out_dir), "--resume", "--dry-run"], None)
    assert code == 0
    assert "Yeniden denenecek: thumbnail (tahmini kota 51 birim)" in output(console)


def test_resume_and_force_are_exclusive(out_dir: Path) -> None:
    with pytest.raises(SystemExit):
        main([str(out_dir), "--resume", "--force"], connect_fn=no_connect, console=quiet())


# --- profiles and CI credentials (environment) ---------------------------------------------------


@pytest.fixture
def config_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """``~/.config/omnifacts`` → a temporary folder; no CI / token variables."""
    cfg = tmp_path / "cfg"
    monkeypatch.setattr(upload, "CONFIG_DIR", cfg)
    monkeypatch.setattr(upload, "DEFAULT_TOKEN", cfg / "token.json")
    monkeypatch.setattr(upload, "DEFAULT_CLIENT_SECRET", cfg / "client_secret.json")
    for name in ("CI", "YT_TOKEN_JSON_OMNIFACTS", "YT_CLIENT_SECRET_JSON"):
        monkeypatch.delenv(name, raising=False)
    return cfg


def env_token_json() -> str:
    return json.dumps({"token": FAKE_ACCESS_TOKEN, "refresh_token": FAKE_REFRESH_TOKEN,
                       "client_id": "1234-fake.apps.googleusercontent.com",
                       "client_secret": FAKE_CLIENT_SECRET,
                       "scopes": list(upload.SCOPES)})


def test_default_profile_and_token_path(config_dir: Path) -> None:
    profile = upload.get_profile("omnifacts")
    assert profile.expect_channel == "@OmniFacts_1907"
    assert profile.token_env == "YT_TOKEN_JSON_OMNIFACTS"
    auth = upload.resolve_auth(profile, env={})
    assert auth.token == config_dir / "token-omnifacts.json"
    assert auth.client_secret == config_dir / "client_secret.json"
    assert auth.interactive and auth.token_json is None


def test_legacy_token_json_counts_as_omnifacts(config_dir: Path) -> None:
    config_dir.mkdir()
    (config_dir / "token.json").write_text("{}")
    profile = upload.get_profile("omnifacts")
    assert upload.resolve_auth(profile, env={}).token == config_dir / "token.json"
    (config_dir / "token-omnifacts.json").write_text("{}")  # the new name wins
    assert upload.resolve_auth(profile, env={}).token == config_dir / "token-omnifacts.json"


def test_other_profile_has_its_own_token_and_channel(config_dir: Path,
                                                     monkeypatch: pytest.MonkeyPatch,
                                                     out_dir: Path) -> None:
    other = upload.Profile("kids-tr", "@KidsTR")
    monkeypatch.setitem(upload.PROFILES, "kids-tr", other)
    assert other.token_env == "YT_TOKEN_JSON_KIDS_TR"
    (config_dir).mkdir()
    (config_dir / "token.json").write_text("{}")  # legacy file is omnifacts-only
    assert upload.resolve_auth(other, env={}).token == config_dir / "token-kids-tr.json"
    seen: list[Path] = []

    def connect(client_secret: Path, token: Path, c: Console) -> Any:
        seen.append(token)
        return FakeYouTube()  # @omnifacts_1907, not @KidsTR

    console = quiet()
    code = main([str(out_dir), "--profile", "kids-tr"], connect_fn=connect,
                media_factory=fake_media, sleep=lambda s: None, console=console)
    assert code == 1 and "beklenen @KidsTR" in output(console)
    assert seen == [config_dir / "token-kids-tr.json"]


def test_unknown_profile_is_rejected(out_dir: Path) -> None:
    with pytest.raises(SystemExit):
        main([str(out_dir), "--profile", "nope", "--dry-run"], connect_fn=no_connect,
             console=quiet())


def test_env_token_is_used_and_never_printed(config_dir: Path) -> None:
    auth = upload.resolve_auth(upload.get_profile("omnifacts"), env={
        "YT_TOKEN_JSON_OMNIFACTS": env_token_json(),
        "YT_CLIENT_SECRET_JSON": json.dumps({"installed": {"client_secret": FAKE_CLIENT_SECRET,
                                                           "client_id": "x"}}),
        "CI": "true"})
    assert not auth.interactive
    assert FAKE_REFRESH_TOKEN not in repr(auth) and FAKE_CLIENT_SECRET not in repr(auth)
    console = quiet()
    loaded: list[dict[str, Any]] = []

    def load_info(info: Any) -> FakeCreds:
        loaded.append(dict(info))
        return FakeCreds(valid=False, expired=True)

    refreshed: list[Any] = []
    creds = upload.get_env_credentials(auth, console, load_info=load_info,
                                       refresh=refreshed.append)
    assert refreshed == [creds]  # refreshed in memory
    assert loaded[0]["refresh_token"] == FAKE_REFRESH_TOKEN
    assert not config_dir.exists()  # nothing written to disk in CI
    console.info(f"debug {auth.token_json} {auth.client_secret_json} {auth.source}")
    console.error(f"refresh failed: {FAKE_REFRESH_TOKEN} {FAKE_ACCESS_TOKEN}")
    text = output(console)
    for secret in SECRETS:
        assert secret not in text
    assert "ortam değişkeni YT_TOKEN_JSON_OMNIFACTS" in text


def test_env_token_refresh_failure_is_clear_and_redacted(config_dir: Path) -> None:
    auth = upload.resolve_auth(upload.get_profile("omnifacts"),
                               env={"YT_TOKEN_JSON_OMNIFACTS": env_token_json()})

    def refresh(creds: Any) -> None:
        raise RuntimeError(f"invalid_grant for {FAKE_REFRESH_TOKEN}")

    with pytest.raises(upload.UploadError) as info:
        upload.get_env_credentials(auth, quiet(),
                                   load_info=lambda i: FakeCreds(valid=False, expired=True),
                                   refresh=refresh)
    message = str(info.value)
    assert "In production" in message and "gh secret set YT_TOKEN_JSON_OMNIFACTS" in message
    assert FAKE_REFRESH_TOKEN not in message


def test_env_token_bad_json(config_dir: Path) -> None:
    auth = upload.resolve_auth(upload.get_profile("omnifacts"),
                               env={"YT_TOKEN_JSON_OMNIFACTS": f"not json {FAKE_REFRESH_TOKEN}"})
    with pytest.raises(upload.UploadError) as info:
        upload.get_env_credentials(auth, quiet(), load_info=lambda i: FakeCreds())
    assert FAKE_REFRESH_TOKEN not in str(info.value)


def test_ci_without_token_does_not_open_browser(config_dir: Path) -> None:
    secret = write_client_secret(config_dir / "client_secret.json")
    auth = upload.resolve_auth(upload.get_profile("omnifacts"), env={"CI": "true"})
    assert not auth.interactive and auth.client_secret == secret
    with pytest.raises(upload.UploadError, match="tarayıcı açılamaz"):
        get_credentials(secret, auth.token, quiet(), interactive=False,
                        no_browser_hint=upload.no_browser_message(auth),
                        run_flow=lambda p: pytest.fail("no browser in CI"))


def test_main_with_env_token_never_prints_it(config_dir: Path, out_dir: Path,
                                             monkeypatch: pytest.MonkeyPatch) -> None:
    """The real connector path (``connect_auth``) with the token from the environment;
    the Google libraries are replaced, an API error quotes the token."""
    monkeypatch.setenv("YT_TOKEN_JSON_OMNIFACTS", env_token_json())
    monkeypatch.setenv("CI", "true")
    monkeypatch.setattr(upload, "_require_google", lambda: None)
    monkeypatch.setattr(upload, "_load_token_info", lambda info: FakeCreds())
    yt = FakeYouTube(errors={"videos.insert": [
        FakeHttpError(400, "invalid", f"bad {FAKE_REFRESH_TOKEN} {FAKE_ACCESS_TOKEN}")]})
    monkeypatch.setattr(upload, "build_youtube", lambda creds: yt)
    console = quiet()
    code = main([str(out_dir), "--dry-run"], media_factory=fake_media, console=console)
    assert code == 0 and "ortam değişkeni YT_TOKEN_JSON_OMNIFACTS" in output(console)
    code = main([str(out_dir)], media_factory=fake_media, sleep=lambda s: None,
                console=console)
    assert code == 1
    text = output(console)
    for secret in SECRETS:
        assert secret not in text
    assert not config_dir.exists()


def test_set_publish_at_keeps_status_fields() -> None:
    yt = FakeYouTube()
    when = datetime(2026, 11, 25, 15, 0, tzinfo=timezone(timedelta(hours=-5)))
    body = upload.set_publish_at(yt, "vid1", when, quiet(), sleep=lambda s: None)
    assert body == {"privacyStatus": "private", "embeddable": True, "license": "youtube",
                    "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True,
                    "publishAt": "2026-11-25T20:00:00Z"}
    assert yt.kwargs("videos.update")["part"] == "status"
    assert yt.kwargs("videos.list") == {"part": "status", "id": "vid1"}
