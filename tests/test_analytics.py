"""``omnifacts.analytics``: report rendering and the graceful skip — fake API, no network."""

from __future__ import annotations

import io
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from omnifacts import analytics, upload
from omnifacts.upload import Console


class _Exec:
    def __init__(self, value: Any) -> None:
        self.value = value

    def execute(self) -> Any:
        if isinstance(self.value, Exception):
            raise self.value
        return self.value


class FakeAnalytics:
    def __init__(self, ctr: bool = True) -> None:
        self.ctr = ctr
        self.calls: list[dict[str, Any]] = []

    def reports(self) -> FakeAnalytics:
        return self

    def query(self, **kw: Any) -> _Exec:
        self.calls.append(kw)
        dims, metrics = kw.get("dimensions"), kw["metrics"].split(",")
        if dims is None:
            return _Exec({"columnHeaders": [{"name": m} for m in metrics],
                          "rows": [[40, 90, 3, 1]]})
        if dims == "video" and metrics[0] == "videoThumbnailImpressions":
            if not self.ctr:
                return _Exec(RuntimeError("Unknown identifier"))
            return _Exec({"columnHeaders": [{"name": "video"}] + [{"name": m} for m in metrics],
                          "rows": [["vid1", 500, 0.052]]})
        if dims == "video":
            return _Exec({"columnHeaders": [{"name": "video"}] + [{"name": m} for m in metrics],
                          "rows": [["vid1", 30, 60, 95.5, 41.2, 2], ["vid2", 10, 5, 30, 20, 0]]})
        return _Exec({"columnHeaders": [{"name": "insightTrafficSourceType"},
                                        {"name": "views"}, {"name": "estimatedMinutesWatched"}],
                      "rows": [["SHORTS", 30, 10], ["YT_SEARCH", 10, 20]]})


class FakeYouTube:
    def videos(self) -> FakeYouTube:
        return self

    def list(self, **kw: Any) -> _Exec:
        return _Exec({"items": [{"id": "vid1", "snippet": {"title": "Water Bears | Space"},
                                 "statistics": {"viewCount": "1234"}}]})


def console() -> Console:
    return Console(out=io.StringIO(), err=io.StringIO())


def test_week_ending_lags_two_days() -> None:
    p = analytics.week_ending(date(2026, 12, 7))
    assert (p.start, p.end) == (date(2026, 11, 29), date(2026, 12, 5))


@pytest.mark.parametrize("ctr", [True, False])
def test_report_table(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ctr: bool) -> None:
    monkeypatch.chdir(tmp_path)  # no queue files: titles fall back to the API / id
    out = tmp_path / "r.md"
    code = analytics.cmd_report(out, console(), lambda c: (FakeAnalytics(ctr), FakeYouTube()),
                                today=date(2026, 12, 7))
    text = out.read_text(encoding="utf-8")
    assert code == 0 and analytics.SKIP_MARK not in text
    assert "Water Bears / Space" in text and "1.234" in text  # title escaped, total views
    assert "Shorts akışı" in text and "%75,0" in text  # 30 of 40 traffic views
    assert ("%5,2" in text) == ctr
    assert ("API'de bu kanal için verilmedi" in text) == (not ctr)


def test_report_skips_without_analytics_scope(tmp_path: Path) -> None:
    def connect(c: Console) -> Any:
        raise upload.MissingScopes("YT_TOKEN_JSON_OMNIFACTS: token gerekli izinleri içermiyor. x")

    out = tmp_path / "r.md"
    assert analytics.cmd_report(out, console(), connect) == 0
    assert out.read_text(encoding="utf-8").startswith(analytics.SKIP_MARK)


def test_report_never_breaks_on_api_error(tmp_path: Path) -> None:
    def connect(c: Console) -> Any:
        raise RuntimeError("boom 1//0123456789abcdefgh")  # refresh-token shape is masked

    out = tmp_path / "r.md"
    assert analytics.cmd_report(out, console(), connect) == 0
    text = out.read_text(encoding="utf-8")
    assert analytics.SKIP_MARK in text and "1//0123456789" not in text


def test_auth_scopes_keep_upload_and_add_analytics() -> None:
    assert set(upload.SCOPES) <= set(upload.AUTH_SCOPES)
    assert set(upload.ANALYTICS_SCOPES) <= set(upload.AUTH_SCOPES)


def test_authorize_sets_secret_via_stdin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    secret = tmp_path / "client_secret.json"
    secret.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(upload, "DEFAULT_CLIENT_SECRET", secret)
    monkeypatch.setattr(upload, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(upload, "PROFILES", {"omnifacts": upload.Profile("omnifacts", "@x")})

    class Creds:
        token = refresh_token = client_secret = id_token = None

        def to_json(self) -> str:
            return '{"refresh_token": "1//secretsecretsecret"}'

    monkeypatch.setattr(upload, "_run_installed_app_flow", lambda path: Creds())
    monkeypatch.setattr(analytics.shutil, "which", lambda name: "/usr/bin/gh")
    seen: dict[str, Any] = {}

    def run(argv: list[str], **kw: Any) -> Any:
        seen.update(argv=argv, input=kw.get("input"))
        return type("P", (), {"returncode": 0})()

    c = console()
    assert analytics.cmd_authorize(c, run=run) == 0
    assert seen["argv"] == ["gh", "secret", "set", "YT_TOKEN_JSON_OMNIFACTS"]
    assert "1//secretsecretsecret" in seen["input"]  # via stdin, not argv
    assert isinstance(c.out, io.StringIO) and "secretsecret" not in c.out.getvalue()
    assert (tmp_path / "token-omnifacts.json").stat().st_mode & 0o077 == 0
