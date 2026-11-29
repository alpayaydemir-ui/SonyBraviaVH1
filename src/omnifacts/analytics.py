"""Weekly YouTube Analytics report (docs/PUBLISH.md "Haftalık analiz raporu").

``python -m omnifacts.analytics report --out report.md`` pulls, for the last 7 days
with data (YouTube Analytics lags ~2 days): per-video views, average view duration and
percentage, subscribers gained, thumbnail impressions and CTR when the API offers them,
and the traffic sources (Shorts feed / browse / search ...). Turkish Markdown, for the
weekly GitHub issue. Free: YouTube Analytics API + ``videos.list`` (1 quota unit).

Needs a token with :data:`upload.ANALYTICS_SCOPES`. Without one (the upload-only token
of before 2026-12) the report is a short note and the exit code is 0: CI never breaks.

``python -m omnifacts.analytics authorize`` (on the owner's computer, once): opens the
Google consent page for upload + analytics, saves the token (mode 600) and stores it in
the GitHub secret ``YT_TOKEN_JSON_<PROFILE>`` with ``gh secret set`` (read from stdin:
the token is never printed or put on a command line).
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from omnifacts import upload
from omnifacts.upload import Console, UploadError

QUEUE_FILES = (Path("publish/queue.json"), Path("publish/shorts.json"))
DATA_LAG_DAYS = 2
SKIP_MARK = "<!-- analytics: skipped -->"
VIDEO_METRICS = "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage," \
    "subscribersGained"
CTR_METRICS = "videoThumbnailImpressions,videoThumbnailImpressionsClickRate"
CHANNEL_METRICS = "views,estimatedMinutesWatched,subscribersGained,subscribersLost"
TRAFFIC_TR = {
    "SHORTS": "Shorts akışı", "SUBSCRIBER": "Abone akışı / ana sayfa",
    "YT_SEARCH": "YouTube araması", "RELATED_VIDEO": "Önerilen videolar",
    "EXT_URL": "Dış bağlantı", "NO_LINK_OTHER": "Doğrudan / bilinmeyen",
    "PLAYLIST": "Oynatma listesi", "NOTIFICATION": "Bildirim",
    "YT_CHANNEL": "Kanal sayfası", "YT_OTHER_PAGE": "Diğer YouTube sayfaları",
    "END_SCREEN": "Bitiş ekranı", "ANNOTATION": "Kart / bağlantı", "HASHTAGS": "Hashtag",
    "YT_PLAYLIST_PAGE": "Oynatma listesi sayfası", "SOUND_PAGE": "Ses sayfası",
    "CAMPAIGN_CARD": "Kampanya kartı", "LIVE_REDIRECT": "Canlı yönlendirme",
    "ADVERTISING": "Reklam", "PRODUCT_PAGE": "Ürün sayfası",
    "SHORTS_CONTENT_LINKS": "Shorts içi bağlantı", "IMMERSIVE_LIVE": "Canlı",
    "VIDEO_REMIXES": "Remiks", "BROWSE": "Göz atma (ana sayfa)",
}


@dataclass
class Period:
    start: date
    end: date

    @property
    def label(self) -> str:
        return f"{self.start.isoformat()} → {self.end.isoformat()}"


def week_ending(today: date) -> Period:
    end = today - timedelta(days=DATA_LAG_DAYS)
    return Period(end - timedelta(days=6), end)


def _rows(resp: Mapping[str, Any]) -> list[dict[str, Any]]:
    names = [h["name"] for h in resp.get("columnHeaders", [])]
    return [dict(zip(names, row, strict=False)) for row in resp.get("rows", []) or []]


def _query(api: Any, period: Period, **kw: Any) -> list[dict[str, Any]]:
    resp = api.reports().query(ids="channel==MINE", startDate=period.start.isoformat(),
                               endDate=period.end.isoformat(), **kw).execute()
    return _rows(resp)


def known_titles(paths: Sequence[Path] = QUEUE_FILES) -> dict[str, str]:
    """video id -> title from the committed queues (no API call)."""
    out: dict[str, str] = {}
    for path in paths:
        try:
            items = json.loads(path.read_text(encoding="utf-8")).get("items", [])
        except (OSError, ValueError, AttributeError):
            continue
        for it in items:
            if isinstance(it, dict) and it.get("video_id") and it.get("title"):
                out[str(it["video_id"])] = str(it["title"])
    return out


@dataclass
class Report:
    period: Period
    channel: dict[str, Any]
    previous: dict[str, Any]
    videos: list[dict[str, Any]]
    ctr: dict[str, dict[str, Any]] | None  # None: not offered by the API
    traffic: list[dict[str, Any]]
    info: dict[str, dict[str, Any]] = field(default_factory=dict)  # id -> title, views total


def collect(api: Any, youtube: Any, today: date) -> Report:
    period = week_ending(today)
    prev = Period(period.start - timedelta(days=7), period.end - timedelta(days=7))
    channel = (_query(api, period, metrics=CHANNEL_METRICS) or [{}])[0]
    previous = (_query(api, prev, metrics=CHANNEL_METRICS) or [{}])[0]
    videos = _query(api, period, metrics=VIDEO_METRICS, dimensions="video",
                    sort="-views", maxResults=50)
    ctr: dict[str, dict[str, Any]] | None
    try:
        ctr = {r["video"]: r for r in _query(api, period, metrics=CTR_METRICS,
                                             dimensions="video", maxResults=50)}
    except Exception:  # noqa: BLE001 - metric not available for this channel / API version
        ctr = None
    traffic = _query(api, period, metrics="views,estimatedMinutesWatched",
                     dimensions="insightTrafficSourceType", sort="-views")
    titles = known_titles()
    info: dict[str, dict[str, Any]] = {}
    ids = [str(v["video"]) for v in videos]
    if ids and youtube is not None:
        resp = youtube.videos().list(part="snippet,statistics", id=",".join(ids[:50])).execute()
        for it in resp.get("items", []):
            info[it["id"]] = {"title": it.get("snippet", {}).get("title"),
                              "total": it.get("statistics", {}).get("viewCount")}
    for vid in ids:
        info.setdefault(vid, {})
        info[vid].setdefault("title", titles.get(vid))
        if not info[vid].get("title"):
            info[vid]["title"] = titles.get(vid, vid)
    return Report(period, channel, previous, videos, ctr, traffic, info)


def _n(value: Any) -> str:
    try:
        return f"{int(round(float(value))):,}".replace(",", ".")
    except (TypeError, ValueError):
        return "-"


def _dur(seconds: Any) -> str:
    try:
        s = int(round(float(seconds)))
    except (TypeError, ValueError):
        return "-"
    return f"{s // 60}:{s % 60:02d}"


def _pct(value: Any, scale: float = 1.0) -> str:
    try:
        return f"%{float(value) * scale:.1f}".replace(".", ",")
    except (TypeError, ValueError):
        return "-"


def _delta(now: Any, before: Any) -> str:
    try:
        a, b = float(now), float(before)
    except (TypeError, ValueError):
        return ""
    if b == 0:
        return ""
    return f" ({'+' if a >= b else ''}{(a - b) / b * 100:.0f}% önceki haftaya göre)"


def render(report: Report) -> str:
    ch, prev = report.channel, report.previous
    views = ch.get("views", 0)
    total_traffic = sum(float(t.get("views") or 0) for t in report.traffic) or 0.0
    shorts = sum(float(t.get("views") or 0) for t in report.traffic
                 if t.get("insightTrafficSourceType") == "SHORTS")
    lines = [f"## OmniFacts haftalık analiz — {report.period.label}", "",
             "**Özet**", "",
             f"- İzlenme: **{_n(views)}**{_delta(views, prev.get('views'))}",
             f"- İzlenme süresi: {_n(ch.get('estimatedMinutesWatched'))} dk",
             f"- Abone: +{_n(ch.get('subscribersGained'))} / "
             f"-{_n(ch.get('subscribersLost'))}",
             f"- Shorts akışından gelen izlenme: "
             f"{_pct(shorts / total_traffic, 100) if total_traffic else '-'}"]
    if report.videos:
        best = report.videos[0]
        lines.append(f"- En çok izlenen: {report.info.get(best['video'], {}).get('title')}"
                     f" ({_n(best.get('views'))})")
    lines += ["", "**Videolar** (bu hafta)", ""]
    ctr_cols = report.ctr is not None
    head = "| Video | İzlenme | Toplam | Ort. süre | Ort. % | Abone +"
    head += " | Gösterim | TO |" if ctr_cols else " |"
    lines += [head, "|" + "---|" * (head.count("|") - 1)]
    for v in report.videos:
        vid = str(v["video"])
        meta = report.info.get(vid, {})
        title = str(meta.get("title") or vid).replace("|", "/")[:70]
        row = (f"| [{title}](https://youtu.be/{vid}) | {_n(v.get('views'))} | "
               f"{_n(meta.get('total'))} | {_dur(v.get('averageViewDuration'))} | "
               f"{_pct(v.get('averageViewPercentage'))} | {_n(v.get('subscribersGained'))} |")
        if report.ctr is not None:
            c = report.ctr.get(vid, {})
            row += (f" {_n(c.get('videoThumbnailImpressions'))} | "
                    f"{_pct(c.get('videoThumbnailImpressionsClickRate'), 100)} |")
        lines.append(row)
    if not report.videos:
        lines.append("| (bu hafta veri yok) |" + " |" * (head.count("|") - 2))
    if report.ctr is None:
        lines += ["", "_Gösterim / tıklama oranı (TO) API'de bu kanal için verilmedi; "
                      "Studio → Analytics → Erişim sekmesinden bakılabilir._"]
    lines += ["", "**Trafik kaynakları**", "", "| Kaynak | İzlenme | Pay |", "|---|---|---|"]
    for t in report.traffic:
        key = str(t.get("insightTrafficSourceType"))
        share = _pct(float(t.get("views") or 0) / total_traffic, 100) if total_traffic else "-"
        lines.append(f"| {TRAFFIC_TR.get(key, key)} | {_n(t.get('views'))} | {share} |")
    lines += ["", f"_Veriler YouTube Analytics'ten; son {DATA_LAG_DAYS} gün henüz işlenmediği "
                  "için hafta 2 gün geriden gelir._"]
    return "\n".join(lines) + "\n"


def skipped(reason: str) -> str:
    return (f"{SKIP_MARK}\n## OmniFacts haftalık analiz — atlandı\n\n{reason}\n\n"
            "Bir kez yeniden yetkilendirme gerekiyor: docs/PUBLISH.md → "
            "\"Haftalık analiz raporu\".\n")


Connect = Callable[[Console], tuple[Any, Any]]  # -> (youtubeAnalytics v2, youtube v3)


def default_connect(console: Console) -> tuple[Any, Any]:
    auth = upload.resolve_auth(upload.get_profile(upload.DEFAULT_PROFILE))
    if auth.token_json is None:
        raise upload.MissingScopes(f"{auth.profile.token_env} yok")
    for value in (auth.token_json, auth.client_secret_json):
        if value:
            console.redact.add(value)
    try:
        from googleapiclient.discovery import build
    except ImportError:
        raise UploadError("Google kütüphaneleri kurulu değil: pip install '.[upload]'") from None
    creds = upload.get_env_credentials(auth, console, scopes=upload.ANALYTICS_SCOPES)
    return (build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False),
            build("youtube", "v3", credentials=creds, cache_discovery=False))


def cmd_report(out: Path | None, console: Console, connect: Connect = default_connect,
               today: date | None = None) -> int:
    """Always exit 0: a missing grant or an API error becomes a note in the report."""
    today = today or datetime.now(UTC).date()
    try:
        api, youtube = connect(console)
        text = render(collect(api, youtube, today))
    except upload.MissingScopes as exc:
        text = skipped(f"Token'da analiz izni yok ({console.redact(str(exc)).split('.')[0]}).")
    except Exception as exc:  # noqa: BLE001 - never break the workflow, never a traceback
        text = skipped(f"Rapor alınamadı: {type(exc).__name__}: "
                       f"{console.redact(str(exc))[:300]}")
    if out is not None:
        out.write_text(text, encoding="utf-8")
    console.info(text)
    return 0


def cmd_authorize(console: Console, *, set_secret: bool = True,
                  run: Callable[..., Any] = subprocess.run) -> int:
    """Browser consent for upload + analytics, token file, then the GitHub secret."""
    profile = upload.get_profile(upload.DEFAULT_PROFILE)
    secret = upload.DEFAULT_CLIENT_SECRET.expanduser()
    if not secret.is_file():
        console.error(upload.missing_client_secret_message(secret))
        return 1
    token_path = profile.token_path.expanduser()
    console.info("Tarayıcı açılıyor. OmniFacts kanalını (marka hesabını) seç ve tüm "
                 "izinlere 'İzin ver' de.")
    creds = upload._run_installed_app_flow(secret)
    upload._register_creds(console, creds)
    data = creds.to_json()
    upload.save_token(token_path, data)
    console.info(f"Token kaydedildi: {token_path} (izin 600)")
    if not set_secret:
        console.info(f"GitHub'a koymak için: gh secret set {profile.token_env} < {token_path}")
        return 0
    if shutil.which("gh") is None:
        console.error(f"gh bulunamadı. Elle: gh secret set {profile.token_env} < {token_path}")
        return 1
    proc = run(["gh", "secret", "set", profile.token_env], input=data, text=True,
               capture_output=True, check=False)
    if proc.returncode != 0:
        console.error(f"gh secret set başarısız ({proc.returncode}); 'gh auth status' kontrol "
                      f"et, sonra: gh secret set {profile.token_env} < {token_path}")
        return 1
    console.info(f"GitHub secret {profile.token_env} güncellendi. Yükleme ve haftalık analiz "
                 "bu token'ı kullanır.")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="omnifacts analytics",
                                description="haftalık YouTube Analytics raporu (Türkçe)")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("report", help="son 7 günün raporu (Markdown)")
    r.add_argument("--out", type=Path, default=None)
    a = sub.add_parser("authorize", help="bir kez: yükleme + analiz izni, GitHub secret'ı")
    a.add_argument("--no-secret", dest="set_secret", action="store_false",
                   help="GitHub secret'ını güncelleme, yalnızca token dosyasını yaz")
    args = p.parse_args(list(sys.argv[1:] if argv is None else argv))
    console = Console()
    if args.cmd == "report":
        return cmd_report(args.out, console)
    try:
        return cmd_authorize(console, set_secret=args.set_secret)
    except (UploadError, OSError) as exc:
        console.error(console.redact(str(exc)))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
