"""YouTube Data API v3 upload: ``python -m omnifacts upload OUT_DIR``.

Uploads the folder written by ``omnifacts build``:

* ``omnifacts_<id>_main.mp4`` with ``videos.insert`` (resumable, progress,
  exponential back-off on network errors). Title / description / tags come from
  ``metadata_en.txt``; ``localizations`` only ``es`` and ``pt`` (from
  ``translations_<lang>.txt``; Turkish is not targeted on this channel);
  category 28 (Science & Technology), default (audio) language ``en``, not made
  for kids, ``containsSyntheticMedia`` (AI narration) declared; privacy
  ``private`` unless ``--privacy`` / ``--publish-at`` say otherwise.
* ``thumbnail_en.png`` with ``thumbnails.set`` (re-encoded to JPEG if > 2 MB).
* ``subs_en.srt`` with ``captions.insert`` (English, published, not a draft).

OAuth: ``google-auth-oauthlib`` installed-app flow (local server, opens the
browser) with the client file ``~/.config/omnifacts/client_secret.json``; the
token is cached per channel profile (``--profile``, default ``omnifacts``) in
``~/.config/omnifacts/token-<profile>.json`` (directory 700, file 600; the old
``token.json`` still counts as the ``omnifacts`` token) and refreshed when it
expires. Before uploading, the authorised channel (``channels.list(mine=True)``)
must match the profile's channel (``--expect-channel`` overrides it).

CI (GitHub Actions): the token JSON comes from ``YT_TOKEN_JSON_<PROFILE>`` and
the client file from ``YT_CLIENT_SECRET_JSON`` (JSON text, never logged, never
written to disk). Without a usable token no browser is opened there
(``CI`` set or the token came from the environment): a clear error instead.

Secrets (client secret, access / refresh tokens) are never printed: every line
this module prints goes through :class:`Redactor`.

``--dry-run`` touches neither the network nor OAuth: it prints the request
body, file sizes and validation results. The result of a real upload is
written to ``OUT_DIR/upload_result.json``; a folder that has one is not
uploaded again without ``--force``.

The Google libraries are optional (``pip install -e '.[upload]'``) and only
imported when a real upload runs.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import socket
import sys
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TextIO

SCOPES: tuple[str, ...] = (
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",  # captions + thumbnails
)
# Weekly report (omnifacts.analytics). Asked for at every new authorisation, but only
# SCOPES are required for uploads: an older upload-only token keeps working.
ANALYTICS_SCOPES: tuple[str, ...] = (
    "https://www.googleapis.com/auth/yt-analytics.readonly",
    "https://www.googleapis.com/auth/youtube.readonly",
)
AUTH_SCOPES: tuple[str, ...] = SCOPES + ANALYTICS_SCOPES
CONFIG_DIR = Path("~/.config/omnifacts")
DEFAULT_CLIENT_SECRET = CONFIG_DIR / "client_secret.json"
DEFAULT_TOKEN = CONFIG_DIR / "token.json"  # pre-profile token = profile "omnifacts"
EXPECTED_CHANNEL = "@OmniFacts_1907"
DEFAULT_PROFILE = "omnifacts"
CLIENT_SECRET_ENV = "YT_CLIENT_SECRET_JSON"
TOKEN_ENV_PREFIX = "YT_TOKEN_JSON_"


@dataclass(frozen=True)
class Profile:
    """One YouTube channel this pipeline uploads to."""

    name: str
    expect_channel: str

    @property
    def token_path(self) -> Path:
        return CONFIG_DIR / f"token-{self.name}.json"

    @property
    def token_env(self) -> str:
        return TOKEN_ENV_PREFIX + re.sub(r"[^A-Z0-9]", "_", self.name.upper())


PROFILES: dict[str, Profile] = {
    DEFAULT_PROFILE: Profile(DEFAULT_PROFILE, EXPECTED_CHANNEL),
}

CATEGORY_ID = "28"  # Science & Technology
MAIN_LANG = "en"
LOCALIZATION_LANGS: tuple[str, ...] = ("es", "pt")  # never "tr" on this channel
PRIVACY_CHOICES: tuple[str, ...] = ("private", "unlisted", "public")
DEFAULT_PRIVACY = "private"

TITLE_MAX = 100  # characters
DESCRIPTION_MAX = 5000  # characters, and the API also counts UTF-8 bytes
TAGS_MAX = 500  # characters, counted the way YouTube does (see tags_length)
THUMBNAIL_MAX_BYTES = 2 * 1024 * 1024

QUOTA_COST: dict[str, int] = {
    "channels.list": 1,
    "videos.insert": 1600,
    "thumbnails.set": 50,
    "captions.insert": 400,
}
UPDATE_COST = 1 + 50  # videos.list + videos.update (hold / release)
DAILY_QUOTA = 10_000

RESULT_FILE = "upload_result.json"
METADATA_FILE = f"metadata_{MAIN_LANG}.txt"
THUMBNAIL_FILE = f"thumbnail_{MAIN_LANG}.png"
CAPTIONS_FILE = f"subs_{MAIN_LANG}.srt"
CAPTION_NAME = "English"

CHUNK_SIZE = 8 * 1024 * 1024
MAX_RETRIES = 8
MAX_BACKOFF = 64.0
RETRIABLE_STATUS = frozenset({500, 502, 503, 504})
QUOTA_REASONS = frozenset({"quotaExceeded", "dailyLimitExceeded"})

PUBLISH_LOCK_WARNING = (
    "⚠ Yayın kilidi: Google denetiminden (YouTube API Services audit) geçmemiş bir Cloud "
    "projesiyle yüklenen videolar YouTube tarafından 'private' (gizli) olarak kilitlenir — "
    "--privacy public/unlisted ya da --publish-at istenmiş olsa bile. Studio'dan herkese "
    "açık yapmak da işe yaramayabilir. Kilidi kaldırmak için proje denetimden geçmeli: "
    "https://support.google.com/youtube/contact/yt_api_form"
)
THUMBNAIL_VERIFY_HINT = (
    "Kanal doğrulanmamış: https://www.youtube.com/verify adresinden telefonla doğrula, "
    "sonra `--resume` çalıştır."
)
EXTRA_STEPS: tuple[str, ...] = ("thumbnail", "caption")
AUTO_DUB_NOTE = (
    "Otomatik dublajı Studio'dan elle aç: Diller → Otomatik dublaj → İspanyolca ve "
    "Portekizce. Türkçe kapalı kalsın (Türkçe içerik ayrı kanalda)."
)


# --- errors ------------------------------------------------------------------------


class UploadError(RuntimeError):
    """A problem the user can act on; the message is shown as is (redacted)."""


class MissingClientSecret(UploadError):
    pass


class MissingScopes(UploadError):
    """The token lacks a required grant (re-authorise once)."""


class ValidationError(UploadError):
    def __init__(self, problems: Sequence[str]) -> None:
        super().__init__("doğrulama hataları:\n" + "\n".join(f"  - {p}" for p in problems))
        self.problems = list(problems)


class ChannelMismatch(UploadError):
    pass


class AlreadyUploaded(UploadError):
    pass


class QuotaError(UploadError):
    pass


def missing_client_secret_message(path: Path) -> str:
    return (
        f"OAuth istemci dosyası bulunamadı: {path}\n"
        "Yapılacaklar:\n"
        "  1. https://console.cloud.google.com adresinde bir proje oluştur (ya da seç).\n"
        "  2. APIs & Services → Library → \"YouTube Data API v3\" → Enable.\n"
        "  3. APIs & Services → OAuth consent screen (Google Auth Platform): User type "
        "External; Audience → Test users bölümüne OmniFacts kanalının sahibi olan Google "
        "hesabını ekle.\n"
        "  4. Credentials → Create credentials → OAuth client ID → Application type: "
        "\"Desktop app\" → Create.\n"
        "  5. Açılan pencerede \"Download JSON\" ile dosyayı indir ve şuraya kaydet:\n"
        f"       {path}\n"
        f"     ardından: chmod 600 {path}\n"
        "  6. Komutu tekrar çalıştır; tarayıcı açılınca OmniFacts kanalını seçip izin ver.\n"
        "Başka bir yerdeki dosya için: --client-secret YOL"
    )


def quota_message(what: str) -> str:
    return (
        f"{what}: YouTube API kotası doldu (quotaExceeded). Günlük kota {DAILY_QUOTA} "
        f"birim; bir video yükleme ~{QUOTA_COST['videos.insert']} birim (küçük resim ve "
        f"altyazıyla ~{sum(QUOTA_COST.values())}), yani günde en fazla ~"
        f"{DAILY_QUOTA // sum(QUOTA_COST.values())} tam yükleme. Kota Pasifik saatiyle gece "
        "yarısı sıfırlanır; sonra tekrar dene. Kullanım: Cloud Console → APIs & Services → "
        "YouTube Data API v3 → Quotas."
    )


# --- secret redaction -----------------------------------------------------------------

# Well-known Google secret shapes, scrubbed even if they were never registered.
_SECRET_PATTERNS = (
    re.compile(r"ya29\.[0-9A-Za-z_\-.]+"),  # access token
    re.compile(r"1//[0-9A-Za-z_\-]{10,}"),  # refresh token
    re.compile(r"GOCSPX-[0-9A-Za-z_\-]+"),  # client secret
)
_SECRET_KEYS = ("client_secret", "token", "access_token", "refresh_token", "id_token")


class Redactor:
    """Replaces every registered secret (and Google token shapes) with ``***``."""

    def __init__(self) -> None:
        self._secrets: set[str] = set()

    def add(self, *values: object) -> None:
        for value in values:
            if isinstance(value, str) and len(value) >= 6:
                self._secrets.add(value)

    def add_mapping(self, data: object) -> None:
        """Register the secret fields of a client-secret / token JSON object."""
        if isinstance(data, Mapping):
            for key, value in data.items():
                if key in _SECRET_KEYS:
                    self.add(value)
                elif isinstance(value, Mapping):
                    self.add_mapping(value)

    def __call__(self, text: str) -> str:
        for secret in sorted(self._secrets, key=len, reverse=True):
            text = text.replace(secret, "***")
        for pattern in _SECRET_PATTERNS:
            text = pattern.sub("***", text)
        return text


@dataclass
class Console:
    """All output of this module; every line is redacted before it is written."""

    redact: Redactor = field(default_factory=Redactor)
    out: TextIO | None = None
    err: TextIO | None = None

    def info(self, message: str = "") -> None:
        print(self.redact(message), file=self.out or sys.stdout, flush=True)

    def warn(self, message: str) -> None:
        print(self.redact(f"uyarı: {message}"), file=self.err or sys.stderr, flush=True)

    def error(self, message: str) -> None:
        print(self.redact(f"hata: {message}"), file=self.err or sys.stderr, flush=True)


# --- reading the upload folder ---------------------------------------------------------

_SECTION = re.compile(r"^=== (.+?) ===[ \t]*$", re.M)


def read_sections(path: Path) -> dict[str, str]:
    """``=== NAME ===`` blocks of ``metadata_*.txt`` / ``translations_*.txt``."""
    text = path.read_text(encoding="utf-8")
    parts = _SECTION.split(text)
    return {name.strip().upper(): body.strip() for name, body in zip(parts[1::2], parts[2::2],
                                                                      strict=True)}


def split_tags(text: str) -> list[str]:
    return [t.strip() for t in text.replace("\n", ",").split(",") if t.strip()]


def tags_length(tags: Sequence[str]) -> int:
    """Length YouTube counts against the 500-character limit: tags joined by commas,
    a tag containing a space counts with the quotes YouTube adds around it."""
    return sum(len(t) + (2 if " " in t else 0) for t in tags) + max(0, len(tags) - 1)


def check_text(label: str, title: str, description: str) -> tuple[list[str], list[str]]:
    """(problems, ok-lines) for one title + description."""
    problems: list[str] = []
    ok: list[str] = []
    if not title.strip():
        problems.append(f"{label} başlık boş")
    elif len(title) > TITLE_MAX:
        problems.append(f"{label} başlık çok uzun: {len(title)} > {TITLE_MAX} karakter")
    else:
        ok.append(f"{label} başlık {len(title)}/{TITLE_MAX} karakter")
    n_bytes = len(description.encode("utf-8"))
    if len(description) > DESCRIPTION_MAX or n_bytes > DESCRIPTION_MAX:
        problems.append(f"{label} açıklama çok uzun: {len(description)} karakter / "
                        f"{n_bytes} bayt (sınır {DESCRIPTION_MAX})")
    else:
        ok.append(f"{label} açıklama {len(description)}/{DESCRIPTION_MAX} karakter "
                  f"({n_bytes} bayt)")
    for name, text in (("başlık", title), ("açıklama", description)):
        if "<" in text or ">" in text:
            problems.append(f"{label} {name}: YouTube '<' ve '>' karakterlerine izin vermez")
    return problems, ok


def check_tags(tags: Sequence[str]) -> tuple[list[str], list[str]]:
    total = tags_length(tags)
    if total > TAGS_MAX:
        return [f"etiketler çok uzun: toplam {total} > {TAGS_MAX} karakter "
                f"({len(tags)} etiket; boşluklu etiketler tırnaklarıyla sayılır)"], []
    bad = [t for t in tags if "<" in t or ">" in t]
    if bad:
        return [f"etiketlerde '<' / '>' olamaz: {', '.join(bad)}"], []
    return [], [f"etiketler {len(tags)} adet, {total}/{TAGS_MAX} karakter"]


def parse_publish_at(value: str) -> datetime:
    """``--publish-at``: ISO 8601 with a time zone (``Z`` or ``+03:00``)."""
    try:
        when = datetime.fromisoformat(value.strip())
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"{value!r}: ISO 8601 tarih/saat bekleniyor, ör. 2026-11-20T18:00:00+03:00"
        ) from None
    if when.tzinfo is None:
        raise argparse.ArgumentTypeError(
            f"{value!r}: saat dilimi gerekli, ör. 2026-11-20T18:00:00+03:00 ya da ...Z"
        )
    return when


def format_publish_at(when: datetime) -> str:
    return when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def find_video(out_dir: Path) -> Path:
    videos = sorted(out_dir.glob("omnifacts_*_main.mp4"))
    if not videos:
        raise UploadError(f"{out_dir}: omnifacts_*_main.mp4 bulunamadı (önce omnifacts build)")
    if len(videos) > 1:
        raise UploadError(f"{out_dir}: birden fazla ana video var: "
                          f"{', '.join(v.name for v in videos)}")
    return videos[0]


@dataclass
class UploadPlan:
    out_dir: Path
    video: Path
    thumbnail: Path | None
    captions: Path | None
    body: dict[str, Any]
    problems: list[str] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)  # passed validations
    notes: list[str] = field(default_factory=list)

    @property
    def privacy(self) -> str:
        return str(self.body["status"]["privacyStatus"])

    @property
    def publish_at(self) -> str | None:
        value = self.body["status"].get("publishAt")
        return None if value is None else str(value)

    def raise_problems(self) -> None:
        if self.problems:
            raise ValidationError(self.problems)


def build_plan(
    out_dir: Path,
    *,
    privacy: str | None = None,
    publish_at: datetime | None = None,
    now: datetime | None = None,
) -> UploadPlan:
    """Read the folder and assemble the ``videos.insert`` body.

    Validation problems are collected in ``plan.problems`` (not raised), so
    ``--dry-run`` can show all of them at once.
    """
    out_dir = Path(out_dir)
    if not out_dir.is_dir():
        raise UploadError(f"klasör bulunamadı: {out_dir}")
    video = find_video(out_dir)
    problems: list[str] = []
    checks: list[str] = []
    notes: list[str] = []

    meta_path = out_dir / METADATA_FILE
    if not meta_path.is_file():
        raise UploadError(f"{meta_path} bulunamadı")
    meta = read_sections(meta_path)
    missing = [s for s in ("TITLE", "DESCRIPTION") if not meta.get(s)]
    if missing:
        problems.append(f"{METADATA_FILE}: {', '.join(missing)} bölümü yok ya da boş")
    title = meta.get("TITLE", "")
    description = meta.get("DESCRIPTION", "")
    tags = split_tags(meta.get("TAGS", ""))
    p, ok = check_text(MAIN_LANG, title, description)
    problems += p
    checks += ok
    p, ok = check_tags(tags)
    problems += p
    checks += ok

    localizations: dict[str, dict[str, str]] = {}
    for lang in LOCALIZATION_LANGS:
        path = out_dir / f"translations_{lang}.txt"
        if not path.is_file():
            notes.append(f"{path.name} yok: {lang} başlık/açıklama çevirisi gönderilmeyecek")
            continue
        sections = read_sections(path)
        loc_title, loc_desc = sections.get("TITLE", ""), sections.get("DESCRIPTION", "")
        p, ok = check_text(lang, loc_title, loc_desc)
        problems += p
        checks += ok
        localizations[lang] = {"title": loc_title, "description": loc_desc}
    if (out_dir / "translations_tr.txt").is_file():
        notes.append("translations_tr.txt gönderilmez (Türkçe bu kanalda hedeflenmiyor)")

    status: dict[str, Any] = {
        "privacyStatus": privacy or DEFAULT_PRIVACY,
        "selfDeclaredMadeForKids": False,
        "containsSyntheticMedia": True,  # AI (TTS) narration
    }
    if publish_at is not None:
        if privacy not in (None, "private"):
            notes.append(f"--publish-at: --privacy {privacy} yok sayıldı; zamanlanmış yayın "
                         "'private' ister, YouTube zamanı gelince herkese açık yapar")
        status["privacyStatus"] = "private"
        status["publishAt"] = format_publish_at(publish_at)
        current = now or datetime.now(UTC)
        if publish_at <= current:
            problems.append(f"--publish-at geçmişte: {status['publishAt']}")
        else:
            checks.append(f"publishAt {status['publishAt']} (gelecekte)")

    snippet: dict[str, Any] = {
        "title": title,
        "description": description,
        "tags": tags,
        "categoryId": CATEGORY_ID,
        "defaultLanguage": MAIN_LANG,
        "defaultAudioLanguage": MAIN_LANG,
    }
    body: dict[str, Any] = {"snippet": snippet, "status": status}
    if localizations:
        body["localizations"] = localizations

    thumb: Path | None = out_dir / THUMBNAIL_FILE
    if thumb is not None and not thumb.is_file():
        notes.append(f"{THUMBNAIL_FILE} yok: küçük resim atlanacak")
        thumb = None
    captions: Path | None = out_dir / CAPTIONS_FILE
    if captions is not None and not captions.is_file():
        notes.append(f"{CAPTIONS_FILE} yok: altyazı atlanacak")
        captions = None
    return UploadPlan(out_dir, video, thumb, captions, body, problems, checks, notes)


def insert_parts(body: Mapping[str, Any]) -> str:
    return ",".join(part for part in ("snippet", "status", "localizations") if part in body)


def estimated_quota(plan: UploadPlan) -> dict[str, int]:
    cost = {"channels.list": QUOTA_COST["channels.list"],
            "videos.insert": QUOTA_COST["videos.insert"]}
    if plan.thumbnail is not None:
        cost["thumbnails.set"] = QUOTA_COST["thumbnails.set"]
    if plan.captions is not None:
        cost["captions.insert"] = QUOTA_COST["captions.insert"]
    return cost


# --- thumbnail --------------------------------------------------------------------------


def _mime(path: Path) -> str:
    return {".png": "image/png", ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg"}.get(path.suffix.lower(), "application/octet-stream")


def prepare_thumbnail(path: Path, work_dir: Path,
                      limit: int = THUMBNAIL_MAX_BYTES) -> tuple[Path, str, str]:
    """(file, mimetype, note): ``path`` itself if it fits ``limit``, else a JPEG in
    ``work_dir`` re-encoded (quality 92 → 60) and, if still too big, scaled down."""
    size = path.stat().st_size
    if size <= limit:
        return path, _mime(path), "olduğu gibi"
    from PIL import Image

    out = work_dir / "thumbnail_upload.jpg"
    with Image.open(path) as src:
        img = src.convert("RGB")
    while True:
        for quality in (92, 85, 78, 70, 60):
            img.save(out, "JPEG", quality=quality, optimize=True, progressive=True)
            if out.stat().st_size <= limit:
                return (out, "image/jpeg",
                        f"{_size(size)} > 2 MB → JPEG q{quality} {img.width}x{img.height}, "
                        f"{_size(out.stat().st_size)}")
        if img.width <= 640:
            raise UploadError(f"{path.name}: 2 MB altına indirilemedi")
        img = img.resize((int(img.width * 0.85), int(img.height * 0.85)), Image.Resampling.LANCZOS)


# --- profiles / where the credentials come from --------------------------------------------


def get_profile(name: str) -> Profile:
    try:
        return PROFILES[name]
    except KeyError:
        raise UploadError(f"bilinmeyen profil: {name!r} (bilinenler: "
                          f"{', '.join(sorted(PROFILES))})") from None


def default_token_path(profile: Profile) -> Path:
    """``token-<profile>.json``; for ``omnifacts`` the old ``token.json`` if only it exists."""
    path = profile.token_path.expanduser()
    legacy = DEFAULT_TOKEN.expanduser()
    if profile.name == DEFAULT_PROFILE and not path.exists() and legacy.is_file():
        return legacy
    return path


def is_ci(env: Mapping[str, str]) -> bool:
    return env.get("CI", "").strip().lower() not in ("", "0", "false", "no")


@dataclass(frozen=True)
class Auth:
    """Resolved credentials source for one profile. The ``*_json`` fields hold
    secrets: never print them (``repr`` hides them)."""

    profile: Profile
    client_secret: Path
    token: Path
    client_secret_json: str | None = field(default=None, repr=False)
    token_json: str | None = field(default=None, repr=False)
    interactive: bool = True  # may a browser authorisation be started?

    @property
    def source(self) -> str:
        """Human-readable, secret-free description (for logs)."""
        tok = f"ortam değişkeni {self.profile.token_env}" if self.token_json else str(self.token)
        sec = f"ortam değişkeni {CLIENT_SECRET_ENV}" if self.client_secret_json \
            else str(self.client_secret)
        return f"profil {self.profile.name}: token {tok}, istemci {sec}"


def resolve_auth(
    profile: Profile,
    *,
    client_secret: Path | None = None,
    token: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> Auth:
    """Explicit paths win; else ``YT_TOKEN_JSON_<PROFILE>`` / ``YT_CLIENT_SECRET_JSON``;
    else the files in ``~/.config/omnifacts``."""
    env = os.environ if env is None else env
    token_json = None if token is not None else (env.get(profile.token_env) or "").strip() or None
    secret_json = None if client_secret is not None else \
        (env.get(CLIENT_SECRET_ENV) or "").strip() or None
    return Auth(
        profile=profile,
        client_secret=(client_secret or DEFAULT_CLIENT_SECRET).expanduser(),
        token=(token or default_token_path(profile)).expanduser(),
        client_secret_json=secret_json,
        token_json=token_json,
        interactive=not (is_ci(env) or token_json is not None),
    )


def no_browser_message(auth: Auth) -> str:
    return (
        f"{auth.profile.name} profili için geçerli bir YouTube token'ı yok ve burada tarayıcı "
        f"açılamaz (CI). Kendi bilgisayarında bir kez `python -m omnifacts upload ... "
        f"--profile {auth.profile.name}` ile yetkilendir, sonra token'ı GitHub Secret olarak "
        f"koy: gh secret set {auth.profile.token_env} < {auth.profile.token_path}"
    )


# --- OAuth -------------------------------------------------------------------------------


def load_client_secret_json(text: str, console: Console) -> dict[str, Any]:
    """``YT_CLIENT_SECRET_JSON``: same content as the client file; registered for
    redaction before anything else happens with it."""
    console.redact.add(text)
    try:
        data = json.loads(text)
    except ValueError:
        raise UploadError(f"{CLIENT_SECRET_ENV}: geçerli JSON değil (client_secret.json "
                          "dosyasının içeriği olmalı)") from None
    console.redact.add_mapping(data)
    if not isinstance(data, dict) or "installed" not in data:
        raise UploadError(f"{CLIENT_SECRET_ENV}: \"Desktop app\" türünde bir OAuth istemcisi "
                          "bekleniyor")
    return data


def load_client_secret(path: Path, console: Console) -> dict[str, Any]:
    """Parse the Desktop OAuth client file; registers its secret for redaction."""
    if not path.is_file():
        raise MissingClientSecret(missing_client_secret_message(path))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise UploadError(f"{path}: okunamadı ya da geçerli JSON değil; Cloud Console'dan "
                          "\"Download JSON\" ile tekrar indir") from None
    console.redact.add_mapping(data)
    if not isinstance(data, dict) or "installed" not in data:
        kind = ", ".join(data) if isinstance(data, dict) else type(data).__name__
        raise UploadError(f"{path}: \"Desktop app\" türünde bir OAuth istemcisi bekleniyor "
                          f"(dosyada: {kind}). Credentials → OAuth client ID → Desktop app")
    if path.stat().st_mode & 0o077:
        console.warn(f"{path} başkaları tarafından okunabilir; chmod 600 {path}")
    return data


def save_token(path: Path, data: str) -> None:
    """Write the token JSON atomically with mode 600 (its directory: 700)."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.parent == DEFAULT_TOKEN.expanduser().parent or path.parent.stat().st_mode & 0o077:
        os.chmod(path.parent, 0o700)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(data)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    os.chmod(path, 0o600)


def _load_token_file(path: Path) -> Any:
    from google.oauth2.credentials import Credentials

    return Credentials.from_authorized_user_file(str(path))  # type: ignore[no-untyped-call,unused-ignore]


def _load_token_info(info: Mapping[str, Any]) -> Any:
    from google.oauth2.credentials import Credentials

    return Credentials.from_authorized_user_info(dict(info))  # type: ignore[no-untyped-call,unused-ignore]


def get_env_credentials(
    auth: Auth,
    console: Console,
    *,
    load_info: Callable[[Mapping[str, Any]], Any] | None = None,
    refresh: Callable[[Any], None] | None = None,
    scopes: Sequence[str] = SCOPES,
) -> Any:
    """Credentials from ``YT_TOKEN_JSON_<PROFILE>`` (CI). Refreshed in memory only;
    never opens a browser, never writes the token anywhere. ``scopes``: required
    grants (default: upload)."""
    assert auth.token_json is not None
    console.redact.add(auth.token_json)
    client: dict[str, Any] = {}
    if auth.client_secret_json:
        client = load_client_secret_json(auth.client_secret_json, console).get("installed", {})
    try:
        info = json.loads(auth.token_json)
    except ValueError:
        raise UploadError(f"{auth.profile.token_env}: geçerli JSON değil (token-"
                          f"{auth.profile.name}.json dosyasının içeriği olmalı)") from None
    if not isinstance(info, dict):
        raise UploadError(f"{auth.profile.token_env}: JSON nesnesi bekleniyor")
    console.redact.add_mapping(info)
    for key in ("client_id", "client_secret"):  # older token files may lack them
        if not info.get(key) and client.get(key):
            info[key] = client[key]
    if not info.get("refresh_token"):
        raise UploadError(f"{auth.profile.token_env}: refresh_token yok. "
                          + no_browser_message(auth))
    try:
        creds = (load_info or _load_token_info)(info)
    except Exception as exc:  # noqa: BLE001 - message could quote the token
        raise UploadError(f"{auth.profile.token_env}: token okunamadı "
                          f"({type(exc).__name__})") from None
    _register_creds(console, creds)
    has_scopes = getattr(creds, "has_scopes", None)
    if callable(has_scopes) and not has_scopes(list(scopes)):
        raise MissingScopes(f"{auth.profile.token_env}: token gerekli YouTube izinlerini "
                            "içermiyor. " + no_browser_message(auth))
    if not creds.valid:
        try:
            (refresh or _refresh)(creds)
        except Exception as exc:  # noqa: BLE001 - RefreshError, network ...
            raise UploadError(
                f"{auth.profile.token_env}: token yenilenemedi ({type(exc).__name__}). "
                "OAuth onay ekranı 'Testing' durumundaysa refresh token 7 günde düşer; "
                "'In production' yap ve yeniden yetkilendir. " + no_browser_message(auth)
            ) from None
        _register_creds(console, creds)
    return creds


def _refresh(creds: Any) -> None:
    from google.auth.transport.requests import Request

    creds.refresh(Request())


def _run_installed_app_flow(client_secret: Path) -> Any:
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_secrets_file(str(client_secret),
                                                     scopes=list(AUTH_SCOPES))
    return flow.run_local_server(
        prompt="consent",  # always a refresh token, with every scope listed
        access_type="offline",
        host="localhost",
        port=0,
        open_browser=True,
        authorization_prompt_message=(
            "Tarayıcıda Google yetkilendirmesi açılıyor (açılmazsa bu adresi aç):\n{url}"
        ),
        success_message="OmniFacts yetkilendirmesi tamam; bu sekmeyi kapatabilirsin.",
    )


def _register_creds(console: Console, creds: Any) -> None:
    console.redact.add(*(getattr(creds, name, None)
                         for name in ("token", "refresh_token", "client_secret", "id_token")))


def get_credentials(
    client_secret: Path,
    token_path: Path,
    console: Console,
    *,
    run_flow: Callable[[Path], Any] | None = None,
    load_token: Callable[[Path], Any] | None = None,
    refresh: Callable[[Any], None] | None = None,
    interactive: bool = True,
    no_browser_hint: str = "",
) -> Any:
    """Cached token (refreshed if expired) or a new browser authorisation
    (only if ``interactive``; otherwise ``UploadError``)."""
    load_client_secret(client_secret, console)
    load_token = load_token or _load_token_file
    refresh = refresh or _refresh
    creds: Any = None
    if token_path.is_file():
        if token_path.stat().st_mode & 0o077:
            os.chmod(token_path, 0o600)
            console.warn(f"{token_path} izinleri 600 yapıldı")
        try:
            console.redact.add_mapping(json.loads(token_path.read_text(encoding="utf-8")))
            creds = load_token(token_path)
        except Exception:  # noqa: BLE001 - message could quote the file
            console.warn(f"{token_path} okunamadı; yeniden yetkilendirme gerekiyor")
            creds = None
    if creds is not None:
        _register_creds(console, creds)
        has_scopes = getattr(creds, "has_scopes", None)
        if callable(has_scopes) and not has_scopes(list(SCOPES)):
            console.info("Kayıtlı token gerekli izinleri içermiyor; yeniden yetkilendirme.")
            creds = None
    if creds is not None and not creds.valid:
        if getattr(creds, "expired", False) and getattr(creds, "refresh_token", None):
            try:
                refresh(creds)
                _register_creds(console, creds)
                save_token(token_path, creds.to_json())
                console.info("Token yenilendi.")
            except Exception as exc:  # noqa: BLE001 - RefreshError, network ...
                console.warn(f"token yenilenemedi ({type(exc).__name__}); yeniden "
                             "yetkilendirme gerekiyor")
                creds = None
        else:
            creds = None
    if creds is None and not interactive:
        raise UploadError(no_browser_hint or
                          f"{token_path}: geçerli token yok ve tarayıcı açılamıyor (CI)")
    if creds is None:
        console.info("Google yetkilendirmesi gerekiyor. Hesap seçiminde OmniFacts kanalını "
                     "(marka hesabını) seç.")
        creds = (run_flow or _run_installed_app_flow)(client_secret)
        _register_creds(console, creds)
        save_token(token_path, creds.to_json())
        console.info(f"Token kaydedildi: {token_path} (izin 600)")
    return creds


def build_youtube(creds: Any) -> Any:
    from googleapiclient.discovery import build

    return build("youtube", "v3", credentials=creds, cache_discovery=False)


# --- API calls with retry -----------------------------------------------------------------


def _status(exc: BaseException) -> int | None:
    resp = getattr(exc, "resp", None)
    value = getattr(resp, "status", None)
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _reasons(exc: BaseException) -> list[str]:
    content = getattr(exc, "content", None)
    if isinstance(content, bytes):
        content = content.decode("utf-8", "replace")
    reasons: list[str] = []
    if isinstance(content, str):
        try:
            data = json.loads(content)
        except ValueError:
            data = None
        if isinstance(data, dict) and isinstance(data.get("error"), dict):
            for item in data["error"].get("errors") or []:
                if isinstance(item, dict) and item.get("reason"):
                    reasons.append(str(item["reason"]))
    for item in getattr(exc, "error_details", None) or []:
        if isinstance(item, dict) and item.get("reason"):
            reasons.append(str(item["reason"]))
    return list(dict.fromkeys(reasons))


def describe_error(exc: BaseException) -> str:
    status = _status(exc)
    if status is None:
        return f"{type(exc).__name__}: {exc}"
    reasons = _reasons(exc)
    reason = getattr(exc, "reason", None) or ""
    return f"HTTP {status}" + (f" {'/'.join(reasons)}" if reasons else "") + \
        (f": {reason}" if reason else "")


def is_quota_error(exc: BaseException) -> bool:
    return _status(exc) == 403 and any(r in QUOTA_REASONS for r in _reasons(exc))


def is_transient(exc: BaseException) -> bool:
    status = _status(exc)
    if status is not None:
        return status in RETRIABLE_STATUS or (
            status == 403 and "rateLimitExceeded" in _reasons(exc))
    if isinstance(exc, (FileNotFoundError, PermissionError, IsADirectoryError)):
        return False
    return isinstance(exc, (OSError, socket.timeout)) or \
        type(exc).__module__.split(".")[0] in ("httplib2", "ssl", "http")


class Retry:
    """Exponential back-off: 1, 2, 4 ... ``MAX_BACKOFF`` s (+ jitter), ``MAX_RETRIES``."""

    def __init__(self, what: str, console: Console, sleep: Callable[[float], None]) -> None:
        self.what = what
        self.console = console
        self.sleep = sleep
        self.attempt = 0

    def failed(self, exc: BaseException) -> None:
        """Sleep before the next attempt, or raise a readable ``UploadError``."""
        if is_quota_error(exc):
            raise QuotaError(quota_message(self.what)) from exc
        status = _status(exc)
        if status == 401:
            raise UploadError(f"{self.what}: yetki reddedildi (HTTP 401). Token geçersiz; "
                              f"{DEFAULT_TOKEN} dosyasını silip tekrar dene") from exc
        if not is_transient(exc) or self.attempt >= MAX_RETRIES:
            extra = f" ({self.attempt} yeniden denemeden sonra)" if self.attempt else ""
            raise UploadError(f"{self.what} başarısız{extra}: {describe_error(exc)}") from exc
        self.attempt += 1
        delay = min(2.0 ** (self.attempt - 1), MAX_BACKOFF) + random.uniform(0, 1)
        self.console.warn(f"{self.what}: {describe_error(exc)}; {delay:.1f} sn sonra yeniden "
                          f"denenecek ({self.attempt}/{MAX_RETRIES})")
        self.sleep(delay)

    def reset(self) -> None:
        self.attempt = 0


def execute(request: Any, what: str, console: Console,
            sleep: Callable[[float], None]) -> Any:
    retry = Retry(what, console, sleep)
    while True:
        try:
            return request.execute()
        except Exception as exc:  # noqa: BLE001 - classified by Retry
            retry.failed(exc)


MediaFactory = Callable[[Path, str, bool], Any]


def default_media(path: Path, mimetype: str, resumable: bool) -> Any:
    from googleapiclient.http import MediaFileUpload

    return MediaFileUpload(str(path), mimetype=mimetype, resumable=resumable,
                           chunksize=CHUNK_SIZE if resumable else -1)


@dataclass(frozen=True)
class Channel:
    id: str
    title: str
    handle: str

    def label(self) -> str:
        return f"{self.title} ({self.handle or 'handle yok'}, {self.id})"


def fetch_channel(youtube: Any, console: Console,
                  sleep: Callable[[float], None] = time.sleep) -> Channel:
    resp = execute(youtube.channels().list(part="snippet", mine=True),
                   "channels.list", console, sleep)
    items = (resp or {}).get("items") or []
    if not items:
        raise ChannelMismatch("Yetkilendirilen Google hesabında YouTube kanalı yok. Hesap "
                              f"seçiminde OmniFacts kanalını seç ({DEFAULT_TOKEN} dosyasını "
                              "silip tekrar dene).")
    item = items[0]
    snippet = item.get("snippet") or {}
    handle = str(snippet.get("customUrl") or "")
    if handle and not handle.startswith("@"):
        handle = "@" + handle
    return Channel(str(item.get("id", "")), str(snippet.get("title", "")), handle)


def channel_matches(channel: Channel, expected: str) -> bool:
    """``expected``: ``@handle`` (case-insensitive), channel id or channel title."""
    want = expected.strip()
    if not want or want == channel.id:
        return True
    handle_ok = channel.handle.lower().lstrip("@") == want.lower().lstrip("@")
    if want.startswith("@"):
        return handle_ok
    return handle_ok or channel.title.casefold() == want.casefold()


def insert_video(youtube: Any, plan: UploadPlan, console: Console, *,
                 media_factory: MediaFactory, sleep: Callable[[float], None]) -> str:
    """Resumable ``videos.insert``; returns the new video id."""
    media = media_factory(plan.video, "video/mp4", True)
    request = youtube.videos().insert(part=insert_parts(plan.body), body=plan.body,
                                      media_body=media)
    retry = Retry("videos.insert", console, sleep)
    response: Any = None
    last = -1
    while response is None:
        try:
            status, response = request.next_chunk()
        except Exception as exc:  # noqa: BLE001 - classified by Retry
            retry.failed(exc)
            continue
        retry.reset()
        if status is not None:
            pct = int(status.progress() * 100)
            if pct != last:
                console.info(f"  yükleniyor: %{pct}")
                last = pct
    video_id = (response or {}).get("id")
    if not video_id:
        raise UploadError("videos.insert yanıtında video id yok")
    console.info("  yükleniyor: %100")
    return str(video_id)


def set_thumbnail(youtube: Any, video_id: str, path: Path, console: Console, *,
                  media_factory: MediaFactory, sleep: Callable[[float], None]) -> str:
    with tempfile.TemporaryDirectory(prefix="omnifacts-thumb-") as tmp:
        file, mime, note = prepare_thumbnail(path, Path(tmp))
        if file != path:
            console.info(f"  küçük resim: {note}")
        media = media_factory(file, mime, False)
        execute(youtube.thumbnails().set(videoId=video_id, media_body=media),
                "thumbnails.set", console, sleep)
    return "ok"


def insert_captions(youtube: Any, video_id: str, path: Path, console: Console, *,
                    media_factory: MediaFactory, sleep: Callable[[float], None]) -> str:
    body = {"snippet": {"videoId": video_id, "language": MAIN_LANG, "name": CAPTION_NAME,
                        "isDraft": False}}
    media = media_factory(path, "application/octet-stream", False)
    resp = execute(youtube.captions().insert(part="snippet", body=body, media_body=media),
                   "captions.insert", console, sleep)
    caption_id = (resp or {}).get("id")
    return f"ok ({caption_id})" if caption_id else "ok"


def set_publish_at(youtube: Any, video_id: str, publish_at: datetime | None, console: Console,
                   *, sleep: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """Keep the video private and set (``datetime``) or remove (``None``) its
    ``publishAt``. ``videos.update`` replaces the whole ``status`` part, so the
    current one is read first (``videos.list`` 1 unit + ``videos.update`` 50)."""
    resp = execute(youtube.videos().list(part="status", id=video_id),
                   "videos.list", console, sleep)
    items = (resp or {}).get("items") or []
    if not items:
        raise UploadError(f"video {video_id} bulunamadı (silinmiş ya da başka kanalda)")
    status = dict(items[0].get("status") or {})
    if status.get("privacyStatus") != "private" and not status.get("publishAt"):
        raise UploadError(f"video {video_id} zaten yayında ({status.get('privacyStatus')}); "
                          "zamanlaması değiştirilmedi — Studio'dan elle gizle")
    keep = ("privacyStatus", "embeddable", "license", "publicStatsViewable",
            "selfDeclaredMadeForKids", "containsSyntheticMedia")
    body_status: dict[str, Any] = {k: status[k] for k in keep if k in status}
    body_status["privacyStatus"] = "private"
    if publish_at is not None:
        body_status["publishAt"] = format_publish_at(publish_at)
    execute(youtube.videos().update(part="status", body={"id": video_id, "status": body_status}),
            "videos.update", console, sleep)
    return body_status


# --- result file -----------------------------------------------------------------------------


def video_url(video_id: str) -> str:
    return f"https://youtu.be/{video_id}"


def check_not_uploaded(out_dir: Path, force: bool) -> dict[str, Any] | None:
    """Raise ``AlreadyUploaded`` if ``upload_result.json`` exists (unless ``force``);
    returns its content (``None`` if there is none)."""
    path = out_dir / RESULT_FILE
    if not path.is_file():
        return None
    try:
        previous: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        previous = {}
    if not force:
        vid = previous.get("video_id", "?")
        raise AlreadyUploaded(
            f"{path} var: bu klasör zaten yüklendi (video {vid}, "
            f"{previous.get('url', video_url(str(vid)))}). Yine de YENİ bir video olarak "
            "yüklemek için --force kullan (eski video silinmez, ~2000 kota birimi harcar)."
        )
    return previous


def write_result(out_dir: Path, result: Mapping[str, Any]) -> Path:
    path = out_dir / RESULT_FILE
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return path


def _now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_upload(
    plan: UploadPlan,
    youtube: Any,
    console: Console,
    *,
    expect_channel: str = EXPECTED_CHANNEL,
    force: bool = False,
    media_factory: MediaFactory = default_media,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Channel check → video → thumbnail → captions; writes ``upload_result.json``."""
    plan.raise_problems()
    previous = check_not_uploaded(plan.out_dir, force)
    channel = fetch_channel(youtube, console, sleep)
    console.info(f"Bağlı kanal: {channel.label()}")
    if not channel_matches(channel, expect_channel):
        raise ChannelMismatch(
            f"yanlış kanal: {channel.title} ({channel.handle or channel.id}); beklenen "
            f"{expect_channel}. Yükleme yapılmadı. Doğru kanal için {DEFAULT_TOKEN} dosyasını "
            "silip tekrar yetkilendir (hesap seçiminde OmniFacts'i seç) ya da "
            "--expect-channel ile değiştir."
        )
    if previous is not None:
        old = plan.out_dir / RESULT_FILE
        stamp = str(previous.get("uploaded_at", "")).replace(":", "") or "prev"
        os.replace(old, old.with_name(f"upload_result.{stamp}.json"))
        console.warn(f"--force: önceki sonuç {old.with_name(f'upload_result.{stamp}.json').name} "
                     "olarak saklandı")

    console.info(f"Video yükleniyor: {plan.video.name} ({_size(plan.video.stat().st_size)}), "
                 f"gizlilik: {plan.privacy}"
                 + (f", yayın zamanı: {plan.publish_at}" if plan.publish_at else ""))
    video_id = insert_video(youtube, plan, console, media_factory=media_factory, sleep=sleep)
    result: dict[str, Any] = {
        "video_id": video_id,
        "url": video_url(video_id),
        "studio_url": f"https://studio.youtube.com/video/{video_id}/edit",
        "title": plan.body["snippet"]["title"],
        "privacy": plan.privacy,
        "publish_at": plan.publish_at,
        "localizations": sorted(plan.body.get("localizations", {})),
        "channel": {"id": channel.id, "title": channel.title, "handle": channel.handle},
        "video_file": plan.video.name,
        "thumbnail": "pending",
        "caption": "pending",
        "uploaded_at": _now_iso(),
    }
    write_result(plan.out_dir, result)  # the guard holds even if a later step fails
    console.info(f"Video yüklendi: {result['url']}")

    run_extras(plan, youtube, video_id, result, console, steps=EXTRA_STEPS,
               media_factory=media_factory, sleep=sleep)
    return result


def run_extras(
    plan: UploadPlan,
    youtube: Any,
    video_id: str,
    result: dict[str, Any],
    console: Console,
    *,
    steps: Sequence[str],
    media_factory: MediaFactory,
    sleep: Callable[[float], None],
) -> None:
    """Thumbnail / captions for an uploaded video; updates ``result`` and the file."""
    funcs: dict[str, tuple[Path | None, Callable[..., str]]] = {
        "thumbnail": (plan.thumbnail, set_thumbnail),
        "caption": (plan.captions, insert_captions),
    }
    quota_hit = False
    for key in steps:
        path, func = funcs[key]
        if path is None:
            result[key] = "skipped: dosya yok"
        elif quota_hit:
            result[key] = "skipped: kota doldu"
        else:
            try:
                result[key] = func(youtube, video_id, path, console,
                                   media_factory=media_factory, sleep=sleep)
            except QuotaError as exc:
                quota_hit = True
                result[key] = "failed: quotaExceeded"
                console.error(str(exc))
            except UploadError as exc:
                result[key] = f"failed: {console.redact(str(exc))}"
                console.error(str(exc))
                if key == "thumbnail" and exc.__cause__ is not None \
                        and _status(exc.__cause__) == 403:
                    console.info(THUMBNAIL_VERIFY_HINT)
        console.info(f"  {key}: {result[key]}")
        write_result(plan.out_dir, result)


def read_result(out_dir: Path) -> dict[str, Any]:
    """``upload_result.json`` of an earlier upload (for ``--resume``)."""
    path = out_dir / RESULT_FILE
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise UploadError(f"{path} yok: bu klasör henüz yüklenmemiş; --resume yalnızca "
                          "önceki bir yüklemenin eksik adımlarını tamamlar") from None
    except ValueError:
        raise UploadError(f"{path} geçerli JSON değil") from None
    if not isinstance(result, dict) or not result.get("video_id"):
        raise UploadError(f"{path} içinde video_id yok")
    return result


def pending_steps(result: Mapping[str, Any]) -> list[str]:
    """Extra steps that did not succeed (failed, skipped, pending or missing)."""
    return [key for key in EXTRA_STEPS if not str(result.get(key, "")).startswith("ok")]


def resume_upload(
    plan: UploadPlan,
    youtube: Any,
    console: Console,
    *,
    expect_channel: str = EXPECTED_CHANNEL,
    media_factory: MediaFactory = default_media,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Retry only the failed / missing extra steps of an earlier upload; the video
    itself is never uploaded again."""
    result = read_result(plan.out_dir)
    steps = pending_steps(result)
    video_id = str(result["video_id"])
    channel = fetch_channel(youtube, console, sleep)
    console.info(f"Bağlı kanal: {channel.label()}")
    recorded = (result.get("channel") or {}).get("id")
    if not channel_matches(channel, expect_channel) or (recorded and recorded != channel.id):
        raise ChannelMismatch(
            f"yanlış kanal: {channel.title} ({channel.handle or channel.id}); video "
            f"{video_id} {recorded or expect_channel} kanalında. Devam edilmedi.")
    console.info(f"Devam: video {video_id} ({result.get('url', video_url(video_id))}); "
                 f"yeniden denenecek: {', '.join(steps) or '-'}")
    result.setdefault("url", video_url(video_id))
    result.setdefault("studio_url", f"https://studio.youtube.com/video/{video_id}/edit")
    result["resumed_at"] = _now_iso()
    run_extras(plan, youtube, video_id, result, console, steps=steps,
               media_factory=media_factory, sleep=sleep)
    write_result(plan.out_dir, result)
    return result


# --- reports ----------------------------------------------------------------------------------


def _size(n: int) -> str:
    if n >= 1024 * 1024:
        return f"{n / (1024 * 1024):.1f} MB"
    return f"{n / 1024:.1f} KB"


def print_dry_run(plan: UploadPlan, console: Console, *, client_secret: Path,
                  expect_channel: str, force: bool, auth: Auth | None = None) -> bool:
    """Print what would be sent; returns True when a real upload could start."""
    w = console.info
    w("DENEME MODU (--dry-run): ağa ve OAuth'a dokunulmadı, hiçbir şey yüklenmedi.")
    w(f"Klasör: {plan.out_dir}")
    w("")
    w("Dosyalar:")
    w(f"  video      {plan.video.name}  {_size(plan.video.stat().st_size)}")
    if plan.thumbnail is not None:
        size = plan.thumbnail.stat().st_size
        how = ("≤ 2 MB, olduğu gibi" if size <= THUMBNAIL_MAX_BYTES
               else "> 2 MB, JPEG'e çevrilip küçültülecek")
        w(f"  thumbnail  {plan.thumbnail.name}  {_size(size)} ({how})")
    if plan.captions is not None:
        w(f"  altyazı    {plan.captions.name}  {_size(plan.captions.stat().st_size)} "
          f"(dil {MAIN_LANG}, ad \"{CAPTION_NAME}\", taslak değil)")
    w("")
    problems = list(plan.problems)
    try:
        check_not_uploaded(plan.out_dir, force)
    except AlreadyUploaded as exc:
        problems.append(str(exc))
    w("Doğrulama:")
    for line in plan.checks:
        w(f"  ✓ {line}")
    for line in problems:
        w(f"  ✗ {line}")
    for line in plan.notes:
        w(f"  • {line}")
    w("")
    w(f"videos.insert (part={insert_parts(plan.body)}) gövdesi:")
    w(json.dumps(plan.body, ensure_ascii=False, indent=2))
    w("")
    cost = estimated_quota(plan)
    w(f"Tahmini kota: {sum(cost.values())} birim ("
      + " + ".join(f"{k} {v}" for k, v in cost.items()) + f"); günlük kota {DAILY_QUOTA}.")
    w(f"Beklenen kanal: {expect_channel}")
    if auth is not None and auth.client_secret_json:
        w(f"OAuth istemcisi: ortam değişkeni {CLIENT_SECRET_ENV}")
    else:
        w(f"OAuth istemci dosyası: {client_secret} "
          f"({'var' if client_secret.is_file() else 'YOK — gerçek yüklemeden önce gerekli'})")
    if auth is not None:
        w(f"Kimlik: {auth.source}")
    w("")
    w(PUBLISH_LOCK_WARNING)
    w(AUTO_DUB_NOTE)
    w("")
    if problems:
        w(f"Sonuç: {len(problems)} sorun var; gerçek yükleme reddedilir.")
        return False
    w("Sonuç: hazır. Gerçek yükleme için --dry-run olmadan çalıştır.")
    return True


def print_summary(result: Mapping[str, Any], console: Console) -> None:
    w = console.info
    w("")
    w(f"Bitti: {result['url']}")
    w(f"  Studio:     {result['studio_url']}")
    w(f"  gizlilik:   {result.get('privacy', '?')}"
      + (f" (yayın: {result['publish_at']})" if result.get("publish_at") else ""))
    w(f"  küçük resim: {result.get('thumbnail', '-')}")
    w(f"  altyazı:    {result.get('caption', '-')}")
    w(f"  çeviriler:  {', '.join(result.get('localizations') or []) or '-'}")
    w(f"  kayıt:      {RESULT_FILE}")
    w("")
    w(PUBLISH_LOCK_WARNING)
    w(AUTO_DUB_NOTE)


# --- command line ------------------------------------------------------------------------------


def make_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="omnifacts upload",
        description="omnifacts build çıktısını YouTube Data API v3 ile yükle "
        "(video + başlık/açıklama/etiketler + es/pt çevirileri + küçük resim + altyazı).",
    )
    p.add_argument("out_dir", type=Path, metavar="OUT_DIR", help="omnifacts build çıktı klasörü")
    p.add_argument("--dry-run", action="store_true",
                   help="ağa/OAuth'a dokunmadan gövdeyi, dosya boyutlarını ve doğrulamayı yaz")
    p.add_argument("--privacy", choices=PRIVACY_CHOICES, default=None,
                   help="gizlilik (varsayılan: private)")
    p.add_argument("--publish-at", type=parse_publish_at, default=None, metavar="ISO8601",
                   help="zamanlanmış yayın, ör. 2026-11-20T18:00:00+03:00 (privacy private olur)")
    p.add_argument("--profile", choices=sorted(PROFILES), default=DEFAULT_PROFILE,
                   help=f"kanal profili: token ve beklenen kanal ondan gelir "
                   f"(varsayılan: {DEFAULT_PROFILE})")
    p.add_argument("--client-secret", type=Path, default=None, metavar="YOL",
                   help=f"Desktop OAuth istemci dosyası (varsayılan: {CLIENT_SECRET_ENV} ortam "
                   f"değişkeni ya da {DEFAULT_CLIENT_SECRET})")
    p.add_argument("--token", type=Path, default=None, metavar="YOL",
                   help=f"token önbelleği (varsayılan: {TOKEN_ENV_PREFIX}<PROFİL> ortam "
                   f"değişkeni ya da {CONFIG_DIR}/token-<profil>.json, izin 600)")
    p.add_argument("--expect-channel", default=None, metavar="KANAL",
                   help=f"beklenen kanal: @handle, kanal adı ya da kanal id "
                   f"(varsayılan: profilin kanalı, {EXPECTED_CHANNEL}); farklıysa yükleme durur")
    again = p.add_mutually_exclusive_group()
    again.add_argument("--force", action="store_true",
                       help=f"{RESULT_FILE} olsa bile yeni bir video olarak yükle")
    again.add_argument("--resume", action="store_true",
                       help=f"{RESULT_FILE} içindeki videonun yalnızca başarısız/eksik "
                       "adımlarını (küçük resim, altyazı) yeniden dene; video yeniden "
                       "yüklenmez")
    return p


Connect = Callable[[Path, Path, Console], Any]


def _require_google() -> None:
    try:
        import google_auth_oauthlib  # noqa: F401
        import googleapiclient  # noqa: F401
    except ImportError:
        raise UploadError("Google kütüphaneleri kurulu değil: "
                          ".venv/bin/pip install -e '.[upload]'") from None


def connect(client_secret: Path, token: Path, console: Console) -> Any:
    """OAuth (cached / refreshed / browser) and the ``youtube`` v3 service."""
    if not client_secret.is_file():
        raise MissingClientSecret(missing_client_secret_message(client_secret))
    _require_google()
    return build_youtube(get_credentials(client_secret, token, console))


def connect_auth(auth: Auth, console: Console) -> Any:
    """``youtube`` v3 service for a resolved :class:`Auth` (file or environment)."""
    if auth.token_json is not None:
        _require_google()
        return build_youtube(get_env_credentials(auth, console))
    if auth.client_secret_json is not None:
        # client from the environment, token from a file: the file flow needs a path
        raise UploadError(f"{auth.profile.token_env} yok: {CLIENT_SECRET_ENV} tek başına "
                          "yetmez. " + no_browser_message(auth))
    if auth.interactive:
        return connect(auth.client_secret, auth.token, console)
    if not auth.client_secret.is_file():
        raise MissingClientSecret(missing_client_secret_message(auth.client_secret))
    _require_google()
    return build_youtube(get_credentials(auth.client_secret, auth.token, console,
                                         interactive=False,
                                         no_browser_hint=no_browser_message(auth)))


def _auth_connector(auth: Auth) -> Connect:
    def connect_with(_client_secret: Path, _token: Path, console: Console) -> Any:
        return connect_auth(auth, console)
    return connect_with


def main(
    argv: Sequence[str] | None = None,
    *,
    connect_fn: Connect | None = None,
    media_factory: MediaFactory = default_media,
    sleep: Callable[[float], None] = time.sleep,
    console: Console | None = None,
) -> int:
    args = make_parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    console = console or Console()
    profile = get_profile(args.profile)
    auth = resolve_auth(profile, client_secret=args.client_secret, token=args.token)
    if auth.client_secret_json:
        console.redact.add(auth.client_secret_json)
    if auth.token_json:
        console.redact.add(auth.token_json)
    args.expect_channel = args.expect_channel or profile.expect_channel
    client_secret, token = auth.client_secret, auth.token
    if connect_fn is None:
        connect_fn = _auth_connector(auth)
    try:
        plan = build_plan(args.out_dir, privacy=args.privacy, publish_at=args.publish_at)
        if args.resume:
            return _resume(args, plan, client_secret, token, console,
                           connect_fn=connect_fn, media_factory=media_factory, sleep=sleep)
        if args.dry_run:
            ok = print_dry_run(plan, console, client_secret=client_secret,
                               expect_channel=args.expect_channel, force=args.force,
                               auth=auth)
            return 0 if ok else 1
        for note in plan.notes:
            console.info(f"• {note}")
        plan.raise_problems()
        check_not_uploaded(plan.out_dir, args.force)  # before any OAuth / network
        youtube = connect_fn(client_secret, token, console)
        result = run_upload(plan, youtube, console, expect_channel=args.expect_channel,
                            force=args.force, media_factory=media_factory, sleep=sleep)
    except UploadError as exc:
        console.error(str(exc))
        return 1
    except Exception as exc:  # noqa: BLE001 - never show a traceback (could hold secrets)
        console.error(f"beklenmeyen hata: {type(exc).__name__}: {exc}")
        return 1
    print_summary(result, console)
    return 0


def _resume(args: argparse.Namespace, plan: UploadPlan, client_secret: Path, token: Path,
            console: Console, *, connect_fn: Connect | None, media_factory: MediaFactory,
            sleep: Callable[[float], None]) -> int:
    """``--resume``: everything before OAuth runs offline (``--dry-run`` stops there)."""
    result = read_result(plan.out_dir)
    steps = pending_steps(result)
    console.info(f"Önceki yükleme: {result['video_id']} — "
                 + ", ".join(f"{k}: {result.get(k, '-')}" for k in EXTRA_STEPS))
    if not steps:
        console.info("Eksik adım yok; yapılacak bir şey yok.")
        return 0
    if args.dry_run:
        console.info("DENEME MODU (--dry-run --resume): ağa ve OAuth'a dokunulmadı. "
                     f"Yeniden denenecek: {', '.join(steps)} (tahmini kota "
                     f"{QUOTA_COST['channels.list'] + sum(QUOTA_COST[_API[k]] for k in steps)} "
                     "birim).")
        return 0
    youtube = (connect_fn or connect)(client_secret, token, console)
    result = resume_upload(plan, youtube, console, expect_channel=args.expect_channel,
                           media_factory=media_factory, sleep=sleep)
    print_summary(result, console)
    return 0


_API = {"thumbnail": "thumbnails.set", "caption": "captions.insert"}
