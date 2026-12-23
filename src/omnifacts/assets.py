"""Copyright-safe background images for the cards.

Only free sources that need no API key are used:

* NASA Image and Video Library (images-api.nasa.gov) - public domain, but
  results that name a third-party rights holder (``©``, "courtesy of",
  a non-NASA "credit:") are rejected,
* Wikimedia Commons - only files whose ``LicenseShortName`` is public domain,
  CC0, CC BY or CC BY-SA (attribution is recorded),
* NOAA (*.noaa.gov) - public domain; only as a direct URL in ``item.image``.

``fetch_images`` picks one image per segment (every item and, if possible,
the intro), stores it under ``out_dir/images/`` and writes
``out_dir/images/credits.json`` with the chosen images and every rejected
candidate with its reason. That file doubles as the cache: a segment whose
request did not change is not fetched again.
"""

from __future__ import annotations

import dataclasses
import functools
import html
import io
import json
import logging
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageFilter, UnidentifiedImageError

from omnifacts.episode import Episode

log = logging.getLogger(__name__)

Provider = Literal["nasa", "noaa", "wikimedia"]

USER_AGENT = "OmniFacts-pipeline/0.1"
DEFAULT_CONTACT = "https://alpayaydemir-ui.github.io/"  # User-Agent contact (never an e-mail)
MIN_WIDTH = 1280  # cards are 1920 wide; below this the upscale looks soft
MIN_ASPECT = 1.2  # searched images must be landscape (they are cropped to 16:9)
MAX_STORED_WIDTH = 2560  # downscale huge originals before storing
MAX_DOWNLOAD_BYTES = 40 * 1024 * 1024
TIMEOUT = 30.0
IMAGES_DIRNAME = "images"
CREDITS_FILENAME = "credits.json"
CACHE_VERSION = 12  # 3: relevance score + people filter (older picks are re-fetched)

NASA_SEARCH = "https://images-api.nasa.gov/search"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
SEARCH_LIMIT = 20
MAX_QUERIES = 4  # query variants tried per request text
TOP_CANDIDATES = 10  # licence-checked candidates scored per provider and query
MIN_RELEVANCE = 0.5  # share of an author-given ``image`` query an image must mention
# Queries made up from the headline/narration are guesses: every keyword must be in
# the image's title or categories (a wrong image is worse than the plain card).
MIN_AUTO_RELEVANCE = 1.0
LOW_VALUE_FACTOR = 0.6  # dioramas, museum pieces, logos ...: score multiplied by this
DESCRIPTION_WEIGHT = 0.5  # a keyword only found in the (long) description counts half

# Wikimedia licences accepted, as normalised ``LicenseShortName`` values.
_PD_NAMES = frozenset({"public domain", "pd", "cc0", "cc0 1.0", "cc-zero", "cc zero"})
_CC_BY = re.compile(r"^cc by(-sa)? \d\.\d( [a-z]{2,3})?$")

# NASA: phrases that indicate a third-party rights holder.
_THIRD_PARTY = re.compile(
    r"©|\(c\)\s*\d{4}|copyright|courtesy of|all rights reserved|used with permission"
    r"|getty|reuters|associated press|\bap photo\b",
    re.IGNORECASE,
)
_CREDIT = re.compile(r"(?:image|photo|picture)?\s*credits?\s*:\s*([^\n.;]+)", re.IGNORECASE)

_OTHER_AGENCY = re.compile(r"\b(ESA|JAXA|CSA|Roscosmos|ROSCOSMOS|ISRO|CNES|DLR|STScI)\b")

# Partners whose share of joint images is CC BY 4.0 (ESA/Hubble, ESA/Webb, ESO, STScI/AURA):
# such an image is recorded as "CC BY 4.0" with the full credit, even if labelled PD.
_CC_BY_PARTNER = re.compile(
    r"\b(?:ESA|ESO|STScI|AURA)\b|(?i:\bHubble Heritage\b|\bEuropean Space Agency\b"
    r"|\bEuropean Southern Observatory\b|\bSpace Telescope Science Institute\b"
    r"|\bAssociation of Universities for Research in Astronomy\b)"
)
# Partners whose material is not freely licensed (or not knowably so): rejected.
_REJECT_PARTNER = re.compile(
    r"\b(?:JAXA|CSA|Roscosmos|ROSCOSMOS|ISRO|CNES|DLR|CNSA|KARI)\b"
    r"|(?i:\bJapan Aerospace\b|\bCanadian Space Agency\b)"
)
# Universities / institutes in a credit: licence unknown -> rejected.
_UNIVERSITY = re.compile(r"(?i)\buniversit\w*|\bcollege\b|\binstitut\w*|\bhochschule\b")
# NASA centres and contractors whose credits stay public domain, plus the partner names
# above (handled separately); removed before looking for universities.
_NASA_AFFILIATES = re.compile(
    r"(?i)Johns Hopkins University Applied Physics Laborator\w*|JHU\s*/?\s*APL|JHUAPL"
    r"|Jet Propulsion Laborator\w*|JPL[-/ ]?Caltech|Caltech|California Institute of Technology"
    r"|Southwest Research Institute|Goddard Institute for Space Studies"
    r"|Space Telescope Science Institute|Association of Universities for Research in Astronomy"
)

# Organisations whose credit keeps a NASA record public domain.
_US_GOV_ACRONYMS = frozenset(
    "NASA JPL JSC GSFC KSC MSFC LARC GRC AFRC SSC ARC HQ ISS NOAA USGS USAF USN".split()
)
# File titles that point at charts, figures and other non-photographic material.
_NOT_A_PHOTO = re.compile(
    r"\b(map|maps|diagram|chart|graph|plot|figure|fig|infographic|logo|stamp|poster|"
    r"bathymetry|sem|micrograph|animation|data|table|schematic|cover|label|coin|spectra|"
    r"spectrum|spectroscopy|graphic|timeline|comparison|types of|structure of|"
    r"measurements?|profile)\b"
    r"|\s(?:af|ar|bg|ca|cs|da|de|el|en|es|et|eu|fa|fi|fr|gl|he|hr|hu|hy|id|it|ja|ka|ko|lt|"
    r"lv|nl|no|pl|pt|ro|ru|sk|sl|sr|sv|th|tr|uk|vi|zh)$",  # "Star structure hy": labelled
    re.IGNORECASE,
)

# Diagrams, size comparisons and labelled illustrations: text printed in the
# picture collides with the rank badge and the captions. Checked in titles ...
_DIAGRAM_TITLE = re.compile(
    r"\bcompar(?:ing|ed|es|e|isons?)\b|\bversus\b|\bvs\.?(?=\s)|\bdiagrams?\b"
    r"|\binfographics?\b|\bcharts?\b|\bgraphs?\b|\blabel(?:s|ed|led)?\b"
    r"|\bannotated\b|\bschematics?\b|\bcutaway\b|\bcross[- ]sections?\b|\bto scale\b"
    r"|\bsizes? of\b|\bscale of\b|\bsizes\b",
    re.IGNORECASE,
)
# ... and, with stricter phrases only, in descriptions.
_DIAGRAM_DESC = re.compile(
    r"\bsize comparisons?\b|\bcompar(?:es|ing) the (?:relative )?sizes?\b"
    r"|\bcomparison of the sizes?\b|\bnot to scale\b|\binfographics?\b|\bdiagrams?\b"
    r"|\blabel(?:s|ed|led)\b|\bannotated\b|\bannotations?\b|\bschematics?\b"
    r"|\b(?:artist'?s?|artist’s) (?:concept|illustration|rendering)s? with labels\b",
    re.IGNORECASE,
)


def diagram_check(title: str, description: str = "") -> str:
    """Empty string, or why the image looks like a diagram, chart, map, size
    comparison or labelled illustration (text printed in the picture)."""
    m = _DIAGRAM_TITLE.search(title)
    if m:
        return f"diagram/infographic (title: {m.group(0)!r})"
    m = _DIAGRAM_DESC.search(description)
    if m:
        return f"diagram/infographic (description: {m.group(0)!r})"
    return ""


_STOPWORDS = frozenset("""
a an and are as at be been being but by can could did do does down ever for from had has
have how if in into is it its it's just less like more most much never no not of off on
only or our out over so than that the their them then there these they this those through
to too under up very was we were what when where which while who why will with would you
your yours top ten facts fact mind-blowing mind blowing terrifying amazing incredible
surprising shocking things thing didn't know need biggest largest smallest longest
deepest highest hidden lives live lived holds hold comes come vanish really
""".split())


class AssetError(RuntimeError):
    """A candidate image cannot be used (network, format, size)."""


PROVIDER_NAMES: dict[str, str] = {"nasa": "NASA", "noaa": "NOAA",
                                  "wikimedia": "Wikimedia Commons"}
# Author fields that name nobody: never shown, never accepted as a CC attribution.
_NO_AUTHOR = re.compile(
    r"\bunknown(?:\s+author)?\b|\bnull\b|\bnone\b|\bnil\b|\bn/?a\b|\bundefined\b"
    r"|\banonymous\b|\bunbekannt\b|\binconnu\b|\bdesconocido\b|\bown work\b"
    r"|\bnot provided\b|\bno author\b|[-?_.:;,/|()\[\]]",
    re.IGNORECASE,
)


NO_ATTRIBUTION = "atıf bilgisi yok (no author or institution for the CC attribution)"


def clean_author(value: Any) -> str:
    """Plain-text author/credit, or ``""`` when it names nobody (``None``,
    ``"null"``, ``"Unknown author Unknown author"``, ``"Own work"``, HTML only ...)."""
    if value is None:
        return ""
    text = _strip_html(str(value))
    text = re.sub(r"^(?:photographer|photo|author|artist|by|credit|image)\s*:\s*", "", text,
                  flags=re.IGNORECASE).strip()
    if not _NO_AUTHOR.sub(" ", text).strip():
        return ""
    return re.sub(r"\s+", " ", text)


# Hosting sites are not authors: their domain never stands for one.
_HOSTING = frozenset("flickr wikimedia wikipedia archive youtube google github imgur "
                     "smugmug pexels unsplash pixabay staticflickr".split())


def _credit_org(credit_html: str, title: str, description: str) -> str:
    """The institution behind a credit that only links to its image bank
    (``image.ifremer.fr`` -> ``Ifremer``), when the title or description names it too."""
    for host in re.findall(r'href="https?://([^/"]+)', credit_html):
        parts = host.lower().split(".")
        org = parts[-2] if len(parts) >= 2 else ""
        if len(org) > 2 and org not in _HOSTING and \
                re.search(rf"\b{re.escape(org)}\b", f"{title} {description}", re.IGNORECASE):
            m = re.search(rf"\b{re.escape(org)}\b", f"{title} {description}", re.IGNORECASE)
            return m.group(0) if m else org.capitalize()
    return ""


_DESC_AUTHOR = re.compile(
    r"(?i:\bauthor|\bphotograph(?:er|ed by)|\bphoto(?: credit)?|\bimage credit|\bcredit"
    r"|\bcourtesy of|©)\s*:?\s*([A-Z][^.;:\n<>()]{2,60})")


def commons_author(meta: Mapping[str, Any], title: str) -> str:
    """Attribution for a Commons file: ``Artist``, then ``Attribution``, ``Credit``
    (unless it only repeats the file's title), an "Author:"/"Photo:" line of the
    description, then the institution its credit links to (Ifremer). ``""`` when
    nobody can be named."""
    for key in ("Artist", "Attribution"):
        author = clean_author(_meta_value(meta, key))
        if author:
            return author
    credit_html = _meta_value(meta, "Credit")
    credit = clean_author(credit_html)
    description = _strip_html(_meta_value(meta, "ImageDescription"))
    object_name = _strip_html(_meta_value(meta, "ObjectName"))
    hosting_only = not set(re.findall(r"[a-z]+", credit.lower())) - _HOSTING - {"com", "www"}
    if credit and not hosting_only \
            and credit.lower() not in (title.lower(), object_name.lower()) \
            and not title.lower().startswith(credit.lower()):
        return credit
    m = _DESC_AUTHOR.search(description)
    if m and clean_author(m.group(1)):
        return clean_author(m.group(1)).strip()
    return _credit_org(credit_html, title, description)


@dataclass(frozen=True)
class ImageAsset:
    path: Path
    title: str
    author: str
    license: str  # "Public Domain", "CC BY 4.0", ...
    source_url: str  # human-readable page of the image (for the credits)
    provider: Provider

    @property
    def credit_line(self) -> str:
        """Short on-screen credit: ``Image: NASA`` / ``Image: Author / CC BY 4.0``;
        a public-domain picture without an author: ``Image: Wikimedia Commons /
        Public Domain``."""
        if self.provider == "nasa" and self.license == "Public Domain":
            return "Image: NASA"
        if self.provider == "noaa" and self.license == "Public Domain":
            return "Image: NOAA"
        author = _shorten(clean_author(self.author) or PROVIDER_NAMES[self.provider], 48)
        return f"Image: {author} / {self.license}"


@dataclass(frozen=True)
class Candidate:
    """A licence-checked image before download."""

    download_url: str
    title: str
    author: str
    license: str
    source_url: str
    provider: Provider
    width: int | None = None
    height: int | None = None
    description: str = ""  # plain text, used for relevance/people checks
    categories: tuple[str, ...] = ()  # Commons categories / NASA keywords


@dataclass
class Rejection:
    key: str
    provider: str
    title: str
    source_url: str
    reason: str


@dataclass
class _Run:
    key: str
    rejected: list[Rejection] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    used_sources: set[str] = field(default_factory=set)

    def reject(self, provider: str, title: str, url: str, reason: str) -> None:
        self.rejected.append(Rejection(self.key, provider, title, url, reason))


# --- HTTP ----------------------------------------------------------------------


class NetworkError(AssetError):
    """The request failed (connection, HTTP status) - says nothing about the image."""


_last_request: dict[str, float] = {}
_blocked_until: dict[str, float] = {}  # host group -> monotonic time it may be asked again
MIN_INTERVAL = 1.0  # seconds between requests to the same host (be polite)


WIKIMEDIA_INTERVAL = 1.5  # seconds between any two Wikimedia requests (API and files)


def _host_group(url: str) -> str:
    """Throttle key: all Wikimedia hosts (API, uploads) share one."""
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    return "wikimedia" if host.endswith(("wikimedia.org", "wikipedia.org")) else host


def _throttle(url: str) -> None:
    group = _host_group(url)
    interval = WIKIMEDIA_INTERVAL if group == "wikimedia" else MIN_INTERVAL
    wait = _last_request.get(group, 0.0) + interval - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    _last_request[group] = time.monotonic()


def host_blocked(url_or_host: str) -> bool:
    """The host answered with a repeated 429 and asked us to stay away. A pause of
    ``upload.wikimedia.org`` (files) leaves the Commons search API usable."""
    host = (urllib.parse.urlparse(url_or_host).hostname or "") if "://" in url_or_host \
        else url_or_host
    return _blocked_until.get(host.lower(), 0.0) > time.monotonic()


RETRY_DELAYS = (2.0, 4.0, 8.0)  # back-off between attempts (429 / 5xx / connection)
MAX_RETRY_AFTER = 120.0  # a Retry-After up to this is waited for (once per request)


def user_agent() -> str:
    """``USER_AGENT`` plus a contact URL from ``OMNIFACTS_CONTACT`` (Wikimedia's
    User-Agent policy asks for contact details and answers anonymous clients with
    HTTP 429). E-mail addresses are not sent: a value with ``@`` is ignored."""
    contact = os.environ.get("OMNIFACTS_CONTACT", DEFAULT_CONTACT).strip()
    if "@" in contact:
        log.warning("OMNIFACTS_CONTACT looks like an e-mail address; not sent")
        contact = DEFAULT_CONTACT
    return f"{USER_AGENT} (+{contact})" if contact else USER_AGENT


def http_get(url: str, *, max_bytes: int = MAX_DOWNLOAD_BYTES) -> bytes:
    """GET ``url`` with :func:`user_agent`.

    429/5xx and connection errors are retried after ``RETRY_DELAYS``; a 429 with
    ``Retry-After`` up to ``MAX_RETRY_AFTER`` is waited for once. If the host still
    answers 429 (or asks for longer), it is blocked for the time it named: later
    requests to it fail at once, so the search moves on to NASA instead of
    queueing minutes per Commons file."""
    group = (urllib.parse.urlparse(url).hostname or "").lower()  # paused per host
    if host_blocked(group):
        raise NetworkError(f"HTTP 429 earlier from {group}: not asked again yet for {url}")
    req = urllib.request.Request(url, headers={"User-Agent": user_agent()})
    attempts = len(RETRY_DELAYS) + 1
    waited_retry_after = False
    for attempt in range(attempts):
        _throttle(url)
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:  # noqa: S310
                data: bytes = resp.read(max_bytes + 1)
            if len(data) > max_bytes:
                raise AssetError(f"larger than {max_bytes} bytes")
            return data
        except urllib.error.HTTPError as exc:
            retry_after = exc.headers.get("Retry-After", "") if exc.headers else ""
            wait = float(retry_after) if retry_after.isdigit() else 0.0
            if exc.code == 429 and wait > 0:
                if wait > MAX_RETRY_AFTER or waited_retry_after or attempt == attempts - 1:
                    _blocked_until[group] = time.monotonic() + wait
                    hint = "" if user_agent() != USER_AGENT else \
                        " (set OMNIFACTS_CONTACT for the Wikimedia User-Agent policy)"
                    raise NetworkError(f"HTTP 429 for {url}: Retry-After {retry_after} s; "
                                       f"{group} paused{hint}") from exc
                waited_retry_after = True
                time.sleep(wait)
                continue
            if exc.code in (429, 500, 502, 503, 504) and attempt < attempts - 1:
                time.sleep(max(wait, RETRY_DELAYS[attempt]))
                continue
            raise NetworkError(f"HTTP {exc.code} for {url}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            if attempt < attempts - 1:
                time.sleep(RETRY_DELAYS[attempt])
                continue
            raise NetworkError(f"{exc} for {url}") from exc
    raise NetworkError(f"giving up on {url}")  # pragma: no cover


def _get_json(url: str) -> Any:
    try:
        return json.loads(http_get(url, max_bytes=8 * 1024 * 1024))
    except json.JSONDecodeError as exc:
        raise AssetError(f"{url}: invalid JSON") from exc


# --- text helpers ----------------------------------------------------------------


def _strip_html(value: str) -> str:
    text = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _clean_file_title(title: str) -> str:
    """``File:Blue_whale.jpg`` -> ``Blue whale``."""
    name = title.split(":", 1)[1] if title.lower().startswith("file:") else title
    name = re.sub(r"\.(jpe?g|png|tiff?|gif|webp|svg)$", "", name, flags=re.IGNORECASE)
    return name.replace("_", " ").strip()


def is_url(text: str) -> bool:
    parsed = urllib.parse.urlparse(text.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def _keywords(text: str) -> list[str]:
    words = re.findall(r"[A-Za-z][A-Za-z'\-]*", text)
    keywords: list[str] = []
    for word in words:
        w = re.sub(r"'s$", "", word.lower().strip("'-"))
        if len(w) < 3 or w in _STOPWORDS or w in keywords:
            continue
        keywords.append(w)
    return keywords


def _stem(word: str) -> str:
    w = word.lower()
    if len(w) > 4 and w.endswith("es") and w[-3] in "sxz":
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def search_queries(text: str) -> list[str]:
    """Search variants for ``text``: all keywords, then keyword pairs, then single words.

    ``"The Ocean Holds 97% of Earth's Water"`` -> ``["ocean earth water",
    "ocean earth", "earth water", "ocean"]``.
    """
    keywords = _keywords(text)
    if not keywords:
        return [text.strip()] if text.strip() else []
    variants = [" ".join(keywords)]
    if len(keywords) > 2:
        variants.append(" ".join(keywords[:2]))
        variants.append(" ".join(keywords[-2:]))
        variants.append(" ".join(keywords[1:3]))
    variants.extend(keywords)  # single words last
    seen: list[str] = []
    for v in variants:
        if v not in seen:
            seen.append(v)
    return seen[:MAX_QUERIES]


_GENERIC = frozenset("""
earth ocean oceans sea seas planet world water today scientists scientist celsius fahrenheit
omnifacts welcome let lets one two three why so and but that it its there here then when
""".split())
_NEGATION = re.compile(r"\b(?:not|never|no|isn't|aren't|wasn't|weren't|doesn't|don't|"
                       r"didn't|won't|can't)\b|n't\b", re.IGNORECASE)
PRIORITY_SCORE = 2.0  # subjects at least this specific are searched before the headline


def _is_generic(words: Sequence[str]) -> bool:
    return all(w.lower() in _GENERIC or w.lower() in _STOPWORDS for w in words)


def subject_scores(text: str, context: str = "") -> list[tuple[float, str]]:
    """Specific subjects named in narration ``text``, best first, with a score.

    Capitalised names (``Mariana Trench``), names followed by a headline word
    (``Greenland shark`` for a headline about a shark) and lowercase pairs used
    at least twice (``blue whale`` / ``blue whales``). Sharing a word with the
    ``context`` (the headline) adds to the score.
    """
    ctx = {_stem(w) for w in _keywords(context)}
    proper: dict[str, float] = {}
    pairs: dict[str, int] = {}
    display: dict[str, str] = {}

    def key_of(words: Sequence[str]) -> str:
        key = " ".join(_stem(w) for w in words)
        display.setdefault(key, " ".join(w.lower() for w in words))
        return key

    for sentence in re.split(r"(?<=[.!?])\s+", text):
        tokens = re.findall(r"[A-Za-z][A-Za-z\-]*", sentence)
        # "It isn't the Andes or the Himalayas": names in a negated sentence are
        # what the fact is NOT about.
        negated = bool(_NEGATION.search(sentence))
        i = 0 if not negated else len(tokens)
        while i < len(tokens):
            if not (tokens[i][0].isupper() and tokens[i].lower() not in _STOPWORDS):
                i += 1
                continue
            j = i
            while j < len(tokens) and tokens[j][0].isupper() \
                    and tokens[j].lower() not in _STOPWORDS:
                j += 1
            run = tokens[i:j]
            if j < len(tokens) and _stem(tokens[j]) in ctx:
                run = [*run, tokens[j]]  # "Greenland" + "shark"
            if (len(run) > 1 or i > 0) and not _is_generic(run):
                key = key_of(run)
                proper[key] = proper.get(key, 0.0) + (1.5 if len(run) > 1 else 1.0)
            i = j
        low = [t.lower() for t in tokens]
        for x, y in zip(low, low[1:]):
            if len(x) > 2 and len(y) > 2 and not (x in _STOPWORDS or y in _STOPWORDS) \
                    and not _is_generic([x, y]):
                key = key_of([x, y])
                pairs[key] = pairs.get(key, 0) + 1

    scores = dict(proper)
    for key, count in pairs.items():
        if count >= 2:
            scores[key] = max(scores.get(key, 0.0), float(count))
    ranked = sorted(
        ((score + (2.0 if ctx & set(key.split()) else 0.0), key) for key, score in scores.items()),
        key=lambda t: (-t[0], -len(t[1])),
    )
    out: list[tuple[float, str]] = []
    for score, key in ranked:
        phrase = display[key]
        if not any(phrase in o or o in phrase for _, o in out):
            out.append((score, phrase))
    return out


def segment_queries(headline: str, text: str = "", topic: str = "", *,
                    subjects: int = 2) -> list[str]:
    """Guessed queries for a segment without an explicit ``image``.

    Only specific ones: strong subjects named in the narration, all headline
    keywords together, then weaker subjects. Subjects are quoted, so the image
    must show them as a phrase ("Challenger Deep", not a "Dodge Challenger in
    deep water"). Looser variants (keyword pairs, the topic word) found too
    many wrong images; put a query in ``image`` instead. ``topic`` is unused
    and kept for compatibility.
    """
    head = search_queries(headline)[:1]
    found = subject_scores(text, headline)[:subjects]
    strong = [f'"{p}"' for score, p in found if score >= PRIORITY_SCORE]
    weak = [f'"{p}"' for score, p in found if score < PRIORITY_SCORE]
    out: list[str] = []
    for q in [*strong, *head, *weak]:
        if q and q not in out:
            out.append(q)
    return out


# --- relevance and people filter (pure, tested) ------------------------------------

# Clearly a picture of people: checked in title, description and categories.
_PEOPLE_STRONG = re.compile(
    r"\bportraits?\b|\bselfies?\b|\bheadshots?\b|\bposing\b|\bposes\b|\bgroup photo"
    r"|\bphotographs? of people\b",
    re.IGNORECASE,
)
# Weaker hints, only in titles and categories (descriptions use them for other things).
_PEOPLE_WEAK = re.compile(
    r"\bpeople\b|\bpersons?\b|\bcrew\b|\bmen\b|\bwomen\b|\bman\b|\bwoman\b"
    r"|\bgirls?\b|\bboys?\b|\bchildren\b|\bscientists?\b|\bastronauts?\b|\bteams?\b"
    r"|\bstaff\b|\bengineers?\b|\btechnicians?\b|\bstudents?\b|\bvisitors?\b"
    r"|\baudience\b|\bemployees?\b|\bfamil(?:y|ies)\b|\bceremony\b|\bpress conference\b"
    r"|\bmeeting\b|\bspectators?\b|\bdivers?\b|\badministrators?\b|\bvisits?\b",
    re.IGNORECASE,
)
# Descriptions that describe people at work ("Members of the ... office record ...").
_PEOPLE_DESC = re.compile(
    r"\bmembers of\b|\bteam members?\b|\bcrew members?\b|\btechnicians?\b|\bengineers?\b"
    r"|\bworkers?\b|\bpictured\b|\bfrom left\b|\bleft to right\b|\bis seen\b|\bare seen\b",
    re.IGNORECASE,
)
# "Optics Lead Takashi Okajima installs ...": a named person doing something.
_PEOPLE_NAMED_DESC = re.compile(
    r"\b[A-Z][a-z]+ [A-Z][a-z]+(?:-[A-Z][a-z]+)? (?:installs|prepares|adjusts|inspects|"
    r"examines|holds|checks|works|monitors|operates|handles|assembles|attaches|stands|sits|"
    r"looks|smiles|poses|speaks|talks|points|wears|carries|applies|records|shows off|"
    r"waves|gives|answers|reviews|discusses|presents|explains)\b"
)
# Titles (case-sensitive): "Dr. Dawn Wright", "with Snoopy", "Astronaut John Doe".
_PEOPLE_NAMED = re.compile(
    r"\b(?:Dr|Mr|Mrs|Ms|Prof)\.?\s+[A-Z]|\bwith\s+(?:Dr\.?\s+)?[A-Z][a-z]+"
    r"|\b[Aa]stronauts?\s+[A-Z][a-z]+\s+[A-Z]"
)
_NAME_KEYWORD = re.compile(r"^[A-Z][a-z]+(?:-[A-Z][a-z]+)?,\s*[A-Z][a-z]+")  # "Wright, Dawn"
_LOW_VALUE = re.compile(
    r"\bdioramas?\b|\bmuseums?\b|\bexhibits?\b|\bexhibitions?\b|\btaxiderm\w*|\bmounted\b"
    r"|\breplicas?\b|\bscale models?\b|\btoys?\b|\bsouvenirs?\b|\blogos?\b|\bpatch\b"
    r"|\bemblems?\b|\binsignia\b|\bstamps?\b|\bcoins?\b|\bposters?\b|\bpostcards?\b"
    r"|\bscreenshots?\b|\bbook cover\b|\bfigurines?\b|\bstatues?\b|\baquarium\b"
    r"|\bbuildings?\b|\bcampus\b|\bheadquarters\b|\boffices?\b|\bsigns?\b",
    re.IGNORECASE,
)


# Ceremonies and other events (people, wreaths, podiums): title and categories ...
_EVENT = re.compile(
    r"\bremembrance\b|\bceremon(?:y|ies|ial)\b|\bcemeter(?:y|ies)\b|\bmemorials?\b"
    r"|\bwreaths?\b|\bfunerals?\b|\bawards?\b|\bhono(?:u)?r guards?\b"  # portraits: _PEOPLE_STRONG
    r"|\bpress conferences?\b|\bpress briefings?\b|\bvisits?\b|\bvisited\b|\bmeetings?\b"
    r"|\bcommemorat\w*|\bribbon[- ]cutting\b|\bgala\b|\bbanquet\b|\breceptions?\b"
    r"|\bparades?\b|\bconventions?\b|\bcomic-?con\b|\bcosplay\b|\bsigning\b",
    re.IGNORECASE,
)
# ... and, with unambiguous phrases only, descriptions.
_EVENT_DESC = re.compile(
    r"\bwreath\b|\bhono(?:u)?r guard\b|\bfuneral\b|\bcemetery\b|\bday of remembrance\b"
    r"|\b(?:award|memorial|wreath-laying|commemoration) ceremony\b|\bpress conference\b",
    re.IGNORECASE,
)


def event_check(title: str, description: str = "", categories: Sequence[str] = ()) -> str:
    """Empty string, or why the image looks like a ceremony, event or visit."""
    for where, text in (("title", title), ("categories", " | ".join(categories))):
        m = _EVENT.search(text)
        if m:
            return f"event/ceremony ({where}: {m.group(0)!r})"
    m = _EVENT_DESC.search(description)
    if m:
        return f"event/ceremony (description: {m.group(0)!r})"
    return ""


def people_check(title: str, description: str = "", categories: Sequence[str] = ()) -> str:
    """Empty string, or why the image looks like a photo of (recognisable) people,
    or of a ceremony or event (:func:`event_check`)."""
    event = event_check(title, description, categories)
    if event:
        return event
    cats = " | ".join(categories)
    for where, text in (("title", title), ("categories", cats), ("description", description)):
        m = _PEOPLE_STRONG.search(text)
        if m:
            return f"shows people ({where}: {m.group(0)!r})"
    for where, text in (("title", title), ("categories", cats)):
        m = _PEOPLE_WEAK.search(text)
        if m:
            return f"shows people ({where}: {m.group(0)!r})"
    m = _PEOPLE_DESC.search(description) or _PEOPLE_NAMED_DESC.search(description)
    if m:
        return f"shows people (description: {m.group(0)!r})"
    m = _PEOPLE_NAMED.search(title)
    if m:
        return f"shows people (title: {m.group(0)!r})"
    for cat in categories:
        if _NAME_KEYWORD.match(cat.strip()):
            return f"shows people (person name: {cat.strip()[:40]!r})"
    return ""


# Topics about celestial objects ...
_CELESTIAL = re.compile(
    r"\b(?:stars?|neutron|pulsars?|magnetars?|galax(?:y|ies)|nebula[es]?|black holes?"
    r"|quasars?|supernova[es]?|sun|solar|planets?|exoplanets?|moons?|asteroids?|comets?"
    r"|meteors?|venus|mars|jupiter|saturn|mercury|uranus|neptune|pluto|universe|cosmos"
    r"|cosmic|dark matter|deep field|coronal|nova|dwarfs?|clusters?|eclipses?)\b",
    re.IGNORECASE,
)
# ... get no photos of the hardware that observes them ("Neutron star Interior
# Composition Explorer (NICER)" is a factory photo of X-ray concentrators). Titles:
_HARDWARE_TITLE = re.compile(
    r"\b(?:instruments?|spacecraft|payloads?|explorer|assembl(?:y|ies|ed|ing)|clean ?rooms?"
    r"|engineers?|technicians?|testing|tested|hardware|mirror segments?|mission patch"
    r"|integration|laborator(?:y|ies)|factory|facility|mock-?ups?|prototypes?"
    r"|launch(?:es|ed|ing|pad)?|rockets?|thermal vacuum|vacuum chamber|flight units?"
    r"|detectors?|concentrators?|antennas?)\b",
    re.IGNORECASE,
)
# Descriptions mention instruments in every science caption: only workshop phrases
# ("laboratory" is not one: "produced at the JPL Image Processing Laboratory").
_HARDWARE_DESC = re.compile(
    r"\bclean ?rooms?\b|\bengineers?\b|\btechnicians?\b|\bflight hardware\b"
    r"|\bmirror segments?\b|\bmission patch\b|\bintegration and test|\bthermal vacuum\b"
    r"|\bvacuum chamber\b|\bfactory\b|\bassembly (?:building|hall|area)\b"
    r"|\bbeing (?:installed|assembled|tested|integrated)\b|\bpayload processing\b",
    re.IGNORECASE,
)
HARDWARE_FACTOR = 0.3  # relevance multiplied by this: below every threshold


def hardware_check(intent: str, title: str, description: str = "") -> str:
    """Empty string, or why the image shows spacecraft/instrument hardware although
    ``intent`` is about a celestial object (and not itself about hardware)."""
    plain = intent.replace('"', " ")
    if not _CELESTIAL.search(plain) or _HARDWARE_TITLE.search(plain):
        return ""
    m = _HARDWARE_TITLE.search(title)
    if m:
        return f"off-topic hardware (title: {m.group(0)!r})"
    m = _HARDWARE_DESC.search(_NASA_AFFILIATES.sub(" ", description))  # "Jet Propulsion Lab."
    if m:
        return f"off-topic hardware (description: {m.group(0)!r})"
    return ""


# Not a picture of the subject at all: food, games, art and entertainment. Checked in
# titles and categories ("Edvard Munch - Vampire" is in "Paintings by Edvard Munch").
_OFF_TOPIC = re.compile(
    r"\b(?:dish(?:es)?|soups?|recipes?|cuisine|restaurants?|foods?|tartare|dumplings?|sushi"
    r"|sashimi|noodles?|markets?|cooking|cooked|fried|grilled|menu|seafood|takoyaki"
    r"|as food|fish balls?|octopus balls?"
    r"|gameplay|video ?games?|screenshots?|game screen|playstation|xbox|nintendo"
    r"|(?<!artist's )(?<!artist’s )paintings?|poster|theme parks?|amusement parks?"
    r"|roller ?coasters?|rides?|films?|movies?|logos?|toys?|plush|figurines?|cosplay"
    r"|costumes?|album covers?|cartoons?|comics?|tattoos?|murals?|sculptures?|statues?"
    r"|emblems?|mascots?|merchandise|t-shirts?)\b",
    re.IGNORECASE,
)


def off_topic_check(title: str, categories: Sequence[str] = ()) -> str:
    """Empty string, or why the image is food, a game, artwork or entertainment."""
    for where, text in (("title", title), ("categories", " | ".join(categories))):
        m = _OFF_TOPIC.search(text)
        if m:
            return f"off-topic (food/game/art; {where}: {m.group(0)!r})"
    return ""


# Animals and other organisms: a request naming one needs the organism's name on the
# picture's page ("vampire squid", not every "Vampire ..." file).
_ORGANISMS = frozenset("""
fish anglerfish monkfish snailfish barreleye squid octopus octopuses cuttlefish nautilus isopod
isopods worm worms jellyfish shark sharks whale whales dolphin dolphins seal seals crab crabs
shrimp lobster krill eel eels coral corals sponge sponges starfish urchin cucumber ray rays
turtle turtles siphonophore ctenophore amphipod copepod tardigrade bird birds frog frogs
snake snakes lizard spider spiders insect insects beetle ant ants bee bees butterfly moth
bacteria microbe microbes plankton algae mollusc mollusk clam clams snail snails
""".split())
_MODIFIERS = frozenset("""
deep sea ocean marine bioluminescent glowing giant baby small tiny large huge rare strange
weird bizarre alien wild live living dead young female male eggs egg hydrothermal vent
""".split())


def organism_names(intent: str) -> tuple[list[str], list[str]]:
    """``(common names, scientific names)`` an organism request needs on the page.

    ``"vampire squid"`` -> ``(["vampire squid"], [])``; ``"giant isopod Bathynomus"``
    -> ``(["isopod"], ["bathynomus"])``; no organism word -> ``([], [])``. The common
    name is the organism word plus the word before it unless that is a generic
    modifier ("bioluminescent jellyfish" -> "jellyfish"); capitalised words of the
    request are taken as genus/species names."""
    raw = re.findall(r"[A-Za-z][A-Za-z\-]*", intent.replace('"', " "))
    words = [w.lower() for w in raw]
    common: list[str] = []
    for i, w in enumerate(words):
        if w not in _ORGANISMS:
            continue
        prev = words[i - 1] if i > 0 else ""
        if prev and prev not in _MODIFIERS and prev not in _STOPWORDS \
                and prev not in _ORGANISMS:
            common.append(f"{prev} {w}")
        else:
            common.append(w)
    if not common:
        return [], []
    scientific = [w.lower() for w in raw[1:] if w[0].isupper() and w.lower() not in _ORGANISMS]
    if raw and raw[0][0].isupper() and words[0] not in _ORGANISMS and words[0] not in _MODIFIERS:
        scientific.insert(0, words[0])  # "Graneledone octopus eggs"
    return common, scientific


WIKIDATA_API = "https://www.wikidata.org/w/api.php"
_TAXON_DESC = re.compile(
    r"\b(?:species|genus|family|order|class|suborder|subfamily|superfamily|phylum|taxon"
    r"|common name)\b", re.IGNORECASE)
_taxon_cache: dict[str, tuple[str, ...]] = {}


def taxon_names(common_name: str) -> tuple[str, ...]:
    """Scientific names (Wikidata P225) for ``common_name`` - ``"vampire squid"`` ->
    ``("Vampyroteuthis infernalis",)``; empty when unknown or offline. Cached."""
    key = common_name.lower().strip()
    if key in _taxon_cache:
        return _taxon_cache[key]
    names: list[str] = []
    try:
        found = _get_json(f"{WIKIDATA_API}?" + urllib.parse.urlencode({
            "action": "wbsearchentities", "search": key, "language": "en", "type": "item",
            "limit": "3", "format": "json"}))
        ids = [str(e["id"]) for e in found.get("search", [])
               if _TAXON_DESC.search(str(e.get("description", "")))
               and key in (str(e.get("label", "")).lower(),
                           str(e.get("match", {}).get("text", "")).lower())][:3]
        if ids:
            data = _get_json(f"{WIKIDATA_API}?" + urllib.parse.urlencode({
                "action": "wbgetentities", "ids": "|".join(ids), "props": "claims",
                "format": "json"}))
            for ent in data.get("entities", {}).values():
                for claim in ent.get("claims", {}).get("P225", []):
                    value = claim.get("mainsnak", {}).get("datavalue", {}).get("value")
                    if isinstance(value, str) and value not in names:
                        names.append(value)
    except (AssetError, AttributeError, KeyError, TypeError) as exc:
        log.info("no taxon names for %r: %s", key, exc)
    singular = " ".join(_stem(w) for w in key.split())
    if not names and singular != key:  # "tube worms" -> "tube worm"
        names = list(taxon_names(singular))
    _taxon_cache[key] = tuple(names)
    return _taxon_cache[key]


_NOT_IN_NAMES = frozenset("deep sea ocean marine bioluminescent glowing hydrothermal vent".split())


def _taxon_lookups(intent: str, common: Sequence[str]) -> list[str]:
    """Common names to look up: each one, and with up to two words before it
    ("giant tube worms" -> Riftia pachyptila, "giant isopod" -> Bathynomus)."""
    words = [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z\-]*", intent.replace('"', " "))]
    out = list(common)
    for i, w in enumerate(words):
        if w in _ORGANISMS:
            phrase = " ".join(x for x in words[max(0, i - 2):i + 1]
                              if x not in _NOT_IN_NAMES and x not in _STOPWORDS)
            if phrase and phrase not in out:
                out.append(phrase)
    return out


def organism_check(intent: str, title: str, description: str = "",
                   categories: Sequence[str] = ()) -> str:
    """Empty string, or why the picture does not name the organism of ``intent``:
    its full common name, a capitalised genus/species word of the request, or a
    scientific name from Wikidata (:func:`taxon_names`), in title, description or
    categories."""
    common, scientific = organism_names(intent)
    if not common:
        return ""
    if scientific_name_in(intent, title, description, categories):
        return ""
    text = " | ".join((title, description, *categories))
    if any(_phrase_in(c, text) for c in common):
        return ""
    names = common + scientific + [t for n in _taxon_lookups(intent, common)
                                   for t in taxon_names(n)]
    return f"organism not named ({' / '.join(names)})"


def scientific_name_in(intent: str, title: str, description: str = "",
                       categories: Sequence[str] = ()) -> str:
    """The scientific name of the organism of ``intent`` found on the picture's page
    (capitalised request words, or Wikidata taxon names and their genus), or ``""``."""
    common, scientific = organism_names(intent)
    if not common:
        return ""
    for name in _taxon_lookups(intent, common):
        for taxon in taxon_names(name):
            scientific += [taxon.lower(), taxon.split()[0].lower()]
    text = " | ".join((title, description, *categories))
    for n in scientific:
        if len(n) > 3 and re.search(rf"\b{re.escape(n)}", text, re.IGNORECASE):
            return n
    return ""


def _words_in(text: str) -> set[str]:
    return {_stem(w) for w in re.findall(r"[a-z0-9]+", text.lower())}


def _phrase_in(phrase: str, text: str) -> bool:
    """``phrase`` words appear next to each other (case/plural-insensitive)."""
    want = [_stem(w) for w in re.findall(r"[a-z0-9]+", phrase.lower())]
    have = [_stem(w) for w in re.findall(r"[a-z0-9]+", text.lower())]
    n = len(want)
    if any(have[i:i + n] == want for i in range(len(have) - n + 1)):
        return True
    squashed = "".join(re.findall(r"[a-z0-9]+", text.lower()))  # "BlueWhale877"
    return len("".join(want)) > 6 and "".join(want) in squashed


def keywords_close(intent: str, title: str, categories: Sequence[str] = ()) -> bool:
    """All of ``intent``'s keywords occur close together (any order, within a window of
    keyword count + 1 words) in the title or in one category. ``"Erawan Waterfall
    2nd floor has underwater trees"`` is not about an underwater waterfall."""
    keywords = [_stem(k) for k in _keywords(intent.replace('"', " "))]
    keywords = [p for k in keywords for p in re.split(r"[-\s]+", k) if p]
    if len(keywords) < 2:
        return True
    window = len(keywords) + 1
    for text in (title, *categories):
        words = [_stem(w) for w in re.findall(r"[a-z0-9]+", text.lower())]
        for i in range(len(words)):
            if set(keywords) <= set(words[i:i + window]):
                return True
    return False


def relevance_score(intent: str, title: str, description: str = "",
                    categories: Sequence[str] = ()) -> float:
    """How well an image matches ``intent`` (0..~1.1).

    Share of the intent's keywords found in the title or categories (a word
    only in the description counts ``DESCRIPTION_WEIGHT``; with no keyword in
    the title or categories the score stays below the threshold), plus a
    small bonus for title words. A ``"quoted phrase"`` in the intent must appear
    as a phrase, otherwise the score is 0. Dioramas, museum pieces, logos and
    the like are multiplied by ``LOW_VALUE_FACTOR``; spacecraft/instrument
    hardware for a celestial ``intent`` by ``HARDWARE_FACTOR``.
    """
    cats = " | ".join(categories)
    strong_text = f"{title} | {cats}"
    full_text = f"{strong_text} | {description}"
    for phrase in re.findall(r'"([^"]+)"', intent):
        if not _phrase_in(phrase, full_text):
            return 0.0
    keywords = _keywords(intent.replace('"', " ")) or intent.lower().split()
    if not keywords:
        return 0.0
    strong, title_words = _words_in(strong_text), _words_in(title)
    weak = _words_in(description)
    squashed = re.sub(r"[^a-z0-9]+", "", strong_text.lower())

    def weight(word: str) -> float:
        parts = [_stem(p) for p in re.split(r"[-\s]+", word) if p]
        if all(p in strong or (len(p) > 3 and p in squashed) for p in parts):
            return 1.0
        if all(p in strong or p in weak for p in parts):
            return DESCRIPTION_WEIGHT
        return 0.0

    weights = [weight(k) for k in keywords]
    score = sum(weights) / len(keywords)
    if not any(w == 1.0 for w in weights):
        score *= 0.9  # nothing in the title or categories: never enough on its own
    score += 0.1 * sum(1 for k in keywords if _stem(k) in title_words) / len(keywords)
    if _LOW_VALUE.search(strong_text):
        score *= LOW_VALUE_FACTOR
    if hardware_check(intent, title, description):
        score *= HARDWARE_FACTOR
    return round(score, 3)


# --- licence filters (pure, tested branch by branch) ----------------------------


def normalize_license(short_name: str) -> str | None:
    """Wikimedia ``LicenseShortName`` -> display licence, or ``None`` if not allowed."""
    name = re.sub(r"\s+", " ", _strip_html(short_name)).strip()
    low = name.lower()
    if low in _PD_NAMES or low.startswith("public domain") or low.startswith("pd-"):
        return "CC0" if low.startswith("cc") else "Public Domain"
    if _CC_BY.match(low):
        return "CC " + name[3:].upper()
    return None


def wikimedia_license_check(extmetadata: Mapping[str, Any]) -> tuple[str | None, str]:
    """``(licence, "")`` if allowed, else ``(None, reason)``."""
    raw = extmetadata.get("LicenseShortName", {})
    short = raw.get("value", "") if isinstance(raw, Mapping) else ""
    if not isinstance(short, str) or not short.strip():
        return None, "no LicenseShortName"
    lic = normalize_license(short)
    if lic is None:
        return None, f"license not allowed: {_strip_html(short)}"
    restr = extmetadata.get("Restrictions", {})
    restr_value = restr.get("value", "") if isinstance(restr, Mapping) else ""
    if isinstance(restr_value, str) and "trademark" in restr_value.lower():
        return None, "trademark restriction"
    return lic, ""


def partner_credit(credit: str, description: str = "") -> tuple[str, str]:
    """Check a credit line for non-NASA partners.

    Returns ``("", "")`` when nothing applies, ``("CC BY 4.0", "ESA, STScI")``
    when CC BY partners are named (in the credit or the description), or
    ``("reject", reason)`` for partners without a free licence and for
    universities/institutes in the credit (licence unknown).
    """
    for text, where in ((credit, "credit"), (description, "description")):
        m = _REJECT_PARTNER.search(text)
        if m:
            return "reject", f"partner without free licence in {where}: {m.group(0)!r}"
    m = _UNIVERSITY.search(_NASA_AFFILIATES.sub(" ", credit))
    if m:
        return "reject", f"university/institute in credit: {m.group(0)!r} (licence unknown)"
    names: list[str] = []
    for text in (credit, description):
        for m in _CC_BY_PARTNER.finditer(text):
            name = _PARTNER_SHORT.get(m.group(0).lower(), m.group(0))
            if name not in names:
                names.append(name)
    if names:
        return "CC BY 4.0", ", ".join(names)
    return "", ""


_PARTNER_SHORT = {
    "hubble heritage": "Hubble Heritage",
    "european space agency": "ESA",
    "european southern observatory": "ESO",
    "space telescope science institute": "STScI",
    "association of universities for research in astronomy": "AURA",
}


def _with_partners(author: str, partners: str) -> str:
    """``"NASA"`` + ``"ESA, STScI"`` -> ``"NASA, ESA, STScI"`` (no duplicates)."""
    missing = [p for p in partners.split(", ") if p and p.lower() not in author.lower()]
    return ", ".join([author, *missing]) if author else ", ".join(missing)


def nasa_rights_check(data: Mapping[str, Any]) -> str:
    """Empty string if the NASA record looks public domain, else the reason."""
    texts = [
        _strip_html(str(data.get(k, "")))
        for k in ("description", "description_508", "title", "photographer",
                  "secondary_creator", "location")
    ]
    joined = "\n".join(texts)
    match = _THIRD_PARTY.search(joined)
    if match:
        return f"third-party rights notice: {match.group(0).strip()!r}"
    for credit in _CREDIT.finditer(joined):
        holder = credit.group(1).strip()
        if holder and "nasa" not in holder.lower() and not _CC_BY_PARTNER.search(holder):
            return f"third-party credit: {holder[:60]!r}"
    status, detail = partner_credit(_nasa_credit_text(data))
    if status == "reject":
        return detail
    for k in ("photographer", "secondary_creator"):
        v = _CC_BY_PARTNER.sub(" ", str(data.get(k, "")))
        foreign = [a for a in re.findall(r"\b[A-Z]{2,}\b", v) if a not in _US_GOV_ACRONYMS]
        if foreign:
            return f"non-NASA creator: {str(data.get(k, ''))[:60]!r}"
    return ""


def _nasa_credit_text(data: Mapping[str, Any]) -> str:
    """Credit-like parts of a NASA record: creator fields and "Credit: ..." lines."""
    desc = _strip_html(str(data.get("description", "")))
    parts = [str(data.get(k, "")) for k in ("photographer", "secondary_creator", "center")]
    parts += [m.group(1) for m in _CREDIT.finditer(desc)]
    return " | ".join(p for p in parts if p.strip())


def nasa_license(data: Mapping[str, Any]) -> tuple[str, str]:
    """(licence, author) for a NASA record that passed ``nasa_rights_check``."""
    author = _nasa_author(data)
    desc = _strip_html(str(data.get("description", "")))
    status, partners = partner_credit(_nasa_credit_text(data), desc)
    if status == "CC BY 4.0":
        return "CC BY 4.0", _with_partners(author, partners)
    return "Public Domain", author


# --- providers ---------------------------------------------------------------------


def _nasa_author(data: Mapping[str, Any]) -> str:
    for k in ("photographer", "secondary_creator"):
        v = str(data.get(k, "")).strip()
        if v:
            return f"NASA / {v}" if "nasa" not in v.lower() else v
    center = str(data.get("center", "")).strip()
    return f"NASA {center}".strip() if center else "NASA"


def _nasa_candidates(results: Any, run: _Run, *, landscape: bool) -> Iterator[Candidate]:
    items = results.get("collection", {}).get("items", []) if isinstance(results, Mapping) else []
    for item in items:
        data_list = item.get("data") or [{}]
        data = data_list[0]
        if data.get("media_type") != "image":
            continue
        nasa_id = str(data.get("nasa_id", ""))
        title = str(data.get("title", nasa_id))
        page = f"https://images.nasa.gov/details/{urllib.parse.quote(nasa_id)}"
        if page in run.used_sources:
            continue
        keywords = tuple(str(k) for k in data.get("keywords", []) or [])
        if _NOT_A_PHOTO.search(title):  # obvious charts/maps: skipped silently
            continue
        reason = diagram_check(title, _strip_html(str(data.get("description", ""))))
        if reason:
            run.reject("nasa", title, page, reason)
            continue
        reason = nasa_rights_check(data)
        if reason:
            run.reject("nasa", title, page, reason)
            continue
        links = [ln for ln in item.get("links", []) if ln.get("render") == "image"]
        sized = [ln for ln in links if isinstance(ln.get("width"), int)]
        big = [ln for ln in sized if ln["width"] >= MIN_WIDTH]
        if sized and not big:
            run.reject("nasa", title, page, f"too small ({max(ln['width'] for ln in sized)} px)")
            continue
        width = height = None
        if big:
            best = min((ln for ln in big if ln["width"] >= 1920), key=lambda ln: ln["width"],
                       default=max(big, key=lambda ln: ln["width"]))
            url, width, height = str(best["href"]), best["width"], best.get("height")
            if landscape and isinstance(height, int) and height and width / height < MIN_ASPECT:
                run.reject("nasa", title, page, f"not landscape ({width}x{height})")
                continue
        else:
            # No sizes in the search result: the "~large" rendition is usually 1920+.
            url = f"https://images-assets.nasa.gov/image/{nasa_id}/{nasa_id}~large.jpg"
        description = _strip_html(str(data.get("description", "")))
        lic, author = nasa_license(data)
        yield Candidate(url, title, author, lic, page, "nasa",
                        width, height if isinstance(height, int) else None,
                        description[:2000], keywords)


def nasa_search(query: str, run: _Run, *, page: int = 1) -> Iterator[Candidate]:
    args: dict[str, str | int] = {"q": query, "media_type": "image", "page_size": SEARCH_LIMIT}
    if page > 1:
        args["page"] = page
    params = urllib.parse.urlencode(args)
    yield from _nasa_candidates(_get_json(f"{NASA_SEARCH}?{params}"), run, landscape=True)


def nasa_search_more(query: str, run: _Run) -> Iterator[Candidate]:
    """Second page of :func:`nasa_search` (second-round search)."""
    yield from nasa_search(query, run, page=2)


def nasa_by_id(nasa_id: str, run: _Run) -> Iterator[Candidate]:
    params = urllib.parse.urlencode({"nasa_id": nasa_id, "media_type": "image"})
    yield from _nasa_candidates(_get_json(f"{NASA_SEARCH}?{params}"), run, landscape=False)


_COMMONS_PROPS = {
    "prop": "imageinfo",
    "iiprop": "url|size|mime|extmetadata",
    "iiurlwidth": "1920",
    "iiextmetadatafilter":
        "LicenseShortName|Artist|Credit|ObjectName|Restrictions|ImageDescription|Categories",
    "format": "json",
    "formatversion": "2",
}


def _meta_value(meta: Mapping[str, Any], key: str) -> str:
    raw = meta.get(key, {})
    value = raw.get("value", "") if isinstance(raw, Mapping) else ""
    return value if isinstance(value, str) else ""


def _commons_candidates(results: Any, run: _Run, *, landscape: bool) -> Iterator[Candidate]:
    pages = results.get("query", {}).get("pages", []) if isinstance(results, Mapping) else []
    pages = sorted(pages, key=lambda p: p.get("index", 0))
    for page in pages:
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        title = _clean_file_title(str(page.get("title", "")))
        src = str(info.get("descriptionurl", ""))
        if src in run.used_sources:
            continue
        meta = info.get("extmetadata") or {}
        if _NOT_A_PHOTO.search(title):  # obvious charts/maps: skipped silently
            continue
        reason = diagram_check(title, _strip_html(_meta_value(meta, "ImageDescription")))
        if reason:
            run.reject("wikimedia", title, src, reason)
            continue
        if info.get("mime") not in ("image/jpeg", "image/png", "image/webp", "image/tiff"):
            run.reject("wikimedia", title, src, f"unsupported type {info.get('mime')}")
            continue
        lic, reason = wikimedia_license_check(meta)
        if lic is None:
            run.reject("wikimedia", title, src, reason)
            continue
        author = commons_author(meta, title)
        if lic == "Public Domain":
            # "PD-USGov-NASA" is often applied to joint NASA/ESA/STScI images.
            credit = " | ".join(_strip_html(_meta_value(meta, k)) for k in ("Artist", "Credit"))
            status, detail = partner_credit(
                credit, _strip_html(_meta_value(meta, "ImageDescription")))
            if status == "reject":
                run.reject("wikimedia", title, src, f"labelled public domain, but {detail}")
                continue
            if status == "CC BY 4.0":
                lic, author = "CC BY 4.0", _with_partners(author, detail)
        if not author:
            if lic != "Public Domain" and lic != "CC0":
                run.reject("wikimedia", title, src, NO_ATTRIBUTION)
                continue
            author = PROVIDER_NAMES["wikimedia"]  # "Image: Wikimedia Commons / Public Domain"
        width, height = info.get("width"), info.get("height")
        if not isinstance(width, int) or not isinstance(height, int) or width < MIN_WIDTH:
            run.reject("wikimedia", title, src, f"too small ({width} px)")
            continue
        if landscape and width / max(height, 1) < MIN_ASPECT:
            run.reject("wikimedia", title, src, f"not landscape ({width}x{height})")
            continue
        url = commons_download_url(info)
        description = _strip_html(_meta_value(meta, "ImageDescription"))[:2000]
        categories = tuple(c.strip() for c in _meta_value(meta, "Categories").split("|")
                           if c.strip())
        yield Candidate(url, title, _shorten(author, 120), lic, src, "wikimedia", width, height,
                        description, categories)


THUMB_WIDTHS = (1920, 1280)  # Wikimedia's standard thumbnail steps (others: HTTP 400)


def commons_download_url(info: Mapping[str, Any]) -> str:
    """A standard-size thumbnail instead of the original file where possible
    (served from the thumbnail cache, lighter on the rate limit): the API's
    1920 px ``thumburl``, or a 1280 px thumbnail of a 1281-1920 px JPEG/PNG."""
    thumb = str(info.get("thumburl") or "")
    original = str(info.get("url") or thumb)
    if "/thumb/" in thumb:
        return thumb
    width = info.get("width")
    m = re.match(r"(https://upload\.wikimedia\.org/wikipedia/commons)/(\w/\w\w)/([^/?]+)(?:\?|$)",
                 original)
    if m and isinstance(width, int) and width > THUMB_WIDTHS[1] \
            and info.get("mime") in ("image/jpeg", "image/png"):
        return f"{m.group(1)}/thumb/{m.group(2)}/{m.group(3)}/{THUMB_WIDTHS[1]}px-{m.group(3)}"
    return thumb or original


def commons_search(query: str, run: _Run, *, page: int = 1) -> Iterator[Candidate]:
    args = {
        "action": "query", "generator": "search", "gsrsearch": f"{query} filetype:bitmap",
        "gsrnamespace": "6", "gsrlimit": str(SEARCH_LIMIT), **_COMMONS_PROPS,
    }
    if page > 1:
        args["gsroffset"] = str(SEARCH_LIMIT * (page - 1))
    params = urllib.parse.urlencode(args)
    yield from _commons_candidates(_get_json(f"{COMMONS_API}?{params}"), run, landscape=True)


def commons_search_more(query: str, run: _Run) -> Iterator[Candidate]:
    """Second page of :func:`commons_search` (second-round search)."""
    yield from commons_search(query, run, page=2)


def commons_by_title(file_title: str, run: _Run) -> Iterator[Candidate]:
    params = urllib.parse.urlencode({"action": "query", "titles": file_title, **_COMMONS_PROPS})
    yield from _commons_candidates(_get_json(f"{COMMONS_API}?{params}"), run, landscape=False)


def _noaa_candidate(url: str, run: _Run) -> Iterator[Candidate]:
    path = urllib.parse.urlparse(url).path
    if re.search(r"\.(jpe?g|png)$", path, re.IGNORECASE):
        title = _clean_file_title(Path(path).name)
        yield Candidate(url, title, "NOAA", "Public Domain", url, "noaa")
        return
    page = http_get(url, max_bytes=4 * 1024 * 1024).decode("utf-8", "replace")
    if _THIRD_PARTY.search(_strip_html(page)):
        run.reject("noaa", url, url, "page mentions a third-party rights holder")
        return
    m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', page)
    if not m:
        run.reject("noaa", url, url, "no og:image on the page")
        return
    img = urllib.parse.urljoin(url, html.unescape(m.group(1)))
    host = urllib.parse.urlparse(img).hostname or ""
    if not (host == "noaa.gov" or host.endswith(".noaa.gov")):
        run.reject("noaa", url, img, f"image not hosted by NOAA ({host})")
        return
    t = re.search(r"<title>([^<]+)</title>", page, re.IGNORECASE)
    title = _strip_html(t.group(1)) if t else url
    yield Candidate(img, title, "NOAA", "Public Domain", url, "noaa")


def candidates_for_url(url: str, run: _Run) -> Iterator[Candidate]:
    """Candidates for a direct Commons / NASA / NOAA page or file URL."""
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    path = urllib.parse.unquote(parsed.path)
    if host.endswith("wikimedia.org") or host.endswith("wikipedia.org"):
        if host == "upload.wikimedia.org":
            parts = [p for p in path.split("/") if p]
            name = parts[-2] if "thumb" in parts and len(parts) >= 2 else parts[-1]
            yield from commons_by_title(f"File:{name}", run)
            return
        m = re.search(r"(File|Datei|Archivo|Fichier|Arquivo|Dosya):(.+)$", path)
        if m:
            yield from commons_by_title(f"File:{m.group(2)}", run)
            return
    elif host in ("images.nasa.gov", "images-assets.nasa.gov"):
        m = re.search(r"/details[-/]([^/]+?)(?:\.html)?$", path) or \
            re.search(r"/image/([^/]+)/", path)
        if m:
            yield from nasa_by_id(m.group(1), run)
            return
    elif host == "noaa.gov" or host.endswith(".noaa.gov"):
        yield from _noaa_candidate(url, run)
        return
    run.reject("url", url, url, "not a NASA, NOAA or Wikimedia Commons URL")


# --- pixel checks (pure numpy, tested with synthetic images) --------------------------
#
# Headlines are small and captions are not burned in, so the photo fills the screen:
# near-black frames, side-by-side panels, red marker rings and printed labels show.

ANALYSIS_WIDTH = 1280  # images are analysed at this width (faster, scale-independent)
DARK_MEAN = 35.0  # "too dark": mean brightness below this ...
DARK_STD = 25.0  # ... and little contrast ...
DARK_P99 = 60.0  # ... and little bright detail (99th percentile) ...
DARK_GRID = 4  # ... unless a star field: bright points in at least half of 4x4 cells ...
DARK_MIN_BRIGHT = 0.001  # ... and at least 0.1 % of the pixels above 100
PANEL_LINE_CONTRAST = 6.0  # a divider line differs from both sides by this much ...
PANEL_LINE_SHARE = 0.9  # ... along this share of the full height/width
DIAG_WIDTH = 640  # straight-line search at this width
DIAG_CONTRAST = 18.0  # thin-line pixels differ this much from their 5x5 surroundings
DIAG_MIN_LENGTH = 0.6  # a divider covers this share of the shorter side ...
DIAG_MIN_SHARE = 0.85  # ... with at least this share of line pixels along it ...
DIAG_MIN_STRENGTH = 35.0  # ... and a crisp, drawn contrast (a shoreline: 20-30; a border: 40+)
DIAG_PEAKS = 12  # Hough peaks verified
DIAG_MIN_ANGLE = 8.0  # only lines tilted more than this from level/upright
PANEL_GUTTER_MIN = 200.0  # a full-height/width column/row this bright and flat: a gutter
PANEL_MARGIN = 0.04  # lines this close to the border are frames, not dividers
MARK_MIN_SAT = 140  # marker rings/boxes: saturated (HSV S, V 0..255) ...
MARK_MIN_VAL = 140
MARK_MIN_RINGS = 3  # ... thin rings of one hue; this many make a marked-up image
TEXT_MIN_CHARS = 5  # aligned character-like blobs in one row = a printed label ...
TEXT_VERTICAL_MIN_H = 14  # sideways text: letters at least this tall ...
TEXT_VERTICAL_MIN_ASPECT = 0.4  # ... and not thin slivers (width/height)
TEXT_VARIETY = 0.2  # ... of varied shapes (rows of identical holes/dots are not text)
TEXT_CONTRAST = 70.0  # text pixels differ this much from the local background

U8 = NDArray[np.uint8]
F32 = NDArray[np.float32]


def _analysis_image(img: Image.Image) -> Image.Image:
    rgb = img.convert("RGB")
    if rgb.width > ANALYSIS_WIDTH:
        h = max(1, round(rgb.height * ANALYSIS_WIDTH / rgb.width))
        rgb = rgb.resize((ANALYSIS_WIDTH, h), Image.Resampling.BOX)
    return rgb


def _bright_cells(grey: F32, grid: int = DARK_GRID) -> int:
    """Cells of a ``grid`` x ``grid`` split with a few bright (> 100) pixels."""
    h, w = grey.shape
    return sum(
        int((grey[i * h // grid:(i + 1) * h // grid, j * w // grid:(j + 1) * w // grid]
             > 100).sum() >= 3)
        for i in range(grid) for j in range(grid)
    )


def dark_check(grey: F32) -> str:
    """Empty string, or why the picture is too dark / flat to show full-screen.

    Dark, low-contrast pictures without bright detail are rejected - except star
    fields: bright points (at least ``DARK_MIN_BRIGHT`` of the pixels) spread over
    at least half of the picture. A night sky over a tree line has a few faint
    stars in every cell, but far fewer bright pixels."""
    mean, std = float(grey.mean()), float(grey.std())
    p99 = float(np.percentile(grey, 99))
    stars = float((grey > 100).mean()) >= DARK_MIN_BRIGHT \
        and _bright_cells(grey) >= DARK_GRID * DARK_GRID // 2
    if mean < DARK_MEAN and std < DARK_STD and p99 < DARK_P99 and not stars:
        return f"too dark (mean {mean:.0f}, std {std:.0f}, p99 {p99:.0f})"
    return ""


def _line_share(grey: F32, axis: int) -> tuple[float, int]:
    """Best share of rows (axis=1: vertical lines) or columns (axis=0: horizontal
    lines) in which one column/row is a thin line: brighter (or darker) than the
    pixels 2-4 px to both sides by ``PANEL_LINE_CONTRAST``, with the same sign."""
    g = grey if axis == 1 else grey.T
    width = g.shape[1]
    margin = max(5, round(width * PANEL_MARGIN))
    best, where = 0.0, -1
    for k in (2, 3, 4, 6):
        if width <= 2 * k + 1:
            continue
        mid = g[:, k:-k]
        r = mid - np.maximum(g[:, : -2 * k], g[:, 2 * k:])  # brighter than both sides
        s = np.minimum(g[:, : -2 * k], g[:, 2 * k:]) - mid  # darker than both sides
        for resp in (r, s):
            share = (resp > PANEL_LINE_CONTRAST).mean(axis=0)
            lo, hi = margin - k, width - margin - k
            if hi <= lo:
                continue
            i = int(np.argmax(share[lo:hi])) + lo
            if share[i] > best:
                best, where = float(share[i]), i + k
    return best, where


def _gutter(lines: F32, margin: int, size: int) -> int:
    """Index of a narrow white, flat column of ``lines`` (away from the border)
    with structured content on both sides, or -1. A bright sky or the glow of a
    star is wide; a gutter between panels is a few pixels."""
    flat = (lines.mean(axis=0) >= PANEL_GUTTER_MIN) & (lines.std(axis=0) <= 6)
    std = lines.std(axis=0)
    max_width = max(3, round(size * 0.02))
    x = margin
    while x < size - margin:
        if not flat[x]:
            x += 1
            continue
        end = x
        while end < size and flat[end]:
            end += 1
        left, right = x - 3, end + 2
        if end - x <= max_width and left >= 0 and right < size \
                and std[left] > 12 and std[right] > 12:
            return x
        x = end
    return -1


def _longest_covered_run(hits: NDArray[np.bool_],
                         max_gap: int = 4) -> tuple[int, float, slice]:
    """Longest stretch of ``hits`` with gaps of at most ``max_gap`` samples:
    (length, share of hits inside it, the stretch)."""
    idx = np.flatnonzero(hits)
    if len(idx) == 0:
        return 0, 0.0, slice(0, 0)
    breaks = np.flatnonzero(np.diff(idx) > max_gap + 1)
    starts = np.concatenate([[0], breaks + 1])
    ends = np.concatenate([breaks, [len(idx) - 1]])
    lengths = idx[ends] - idx[starts] + 1
    best = int(np.argmax(lengths))
    return (int(lengths[best]), float((ends[best] - starts[best] + 1) / lengths[best]),
            slice(int(idx[starts[best]]), int(idx[ends[best]]) + 1))


def straight_line_check(grey: F32) -> str:
    """Empty string, or why the picture is divided by a long, thin, straight line
    at a slant (diagonal panel borders; level and upright lines are left to
    :func:`panel_check`, so horizons and masts do not count). Hough transform of thin-line pixels,
    each strong peak verified along the line: a covered stretch of at least
    ``DIAG_MIN_LENGTH`` of the picture's shorter side with a mean contrast of
    ``DIAG_MIN_STRENGTH``."""
    im = Image.fromarray(np.clip(grey, 0, 255).astype(np.uint8))
    if im.width > DIAG_WIDTH:
        im = im.resize((DIAG_WIDTH, max(1, round(im.height * DIAG_WIDTH / im.width))),
                       Image.Resampling.BOX)
    g = np.asarray(im, dtype=np.float32)
    blur = np.asarray(im.filter(ImageFilter.BoxBlur(2)), dtype=np.float32)
    contrast = np.abs(g - blur)
    h, w = g.shape
    diag = int(np.ceil(np.hypot(h, w)))
    degrees = np.arange(0.0, 180.0, 1.0)
    off_axis = np.minimum(degrees % 90, 90 - degrees % 90) > DIAG_MIN_ANGLE
    thetas = np.deg2rad(degrees[off_axis])  # level/upright lines: panel_check, horizons
    cos, sin = np.cos(thetas), np.sin(thetas)
    for mask in ((g - blur > DIAG_CONTRAST) & (g > 100), (blur - g > DIAG_CONTRAST) & (g < 80)):
        if not 50 <= mask.sum() <= 0.12 * mask.size:
            continue
        ys, xs = np.nonzero(mask)
        rho = np.rint(np.outer(xs, cos) + np.outer(ys, sin)).astype(np.int64) + diag
        flat = (rho + np.arange(len(thetas)) * (2 * diag + 1)).ravel()
        acc = np.bincount(flat, minlength=len(thetas) * (2 * diag + 1))
        wide = _filter(mask, 3, "max")
        need = DIAG_MIN_LENGTH * min(h, w)
        for peak in np.argsort(acc)[-DIAG_PEAKS:][::-1]:
            if acc[peak] < need * 0.8:
                break
            ti, r = divmod(int(peak), 2 * diag + 1)
            r -= diag
            t = np.arange(-diag, diag, 1.0)
            px = np.rint(r * cos[ti] - t * sin[ti]).astype(np.int64)
            py = np.rint(r * sin[ti] + t * cos[ti]).astype(np.int64)
            inside = (px >= 0) & (px < w) & (py >= 0) & (py < h)
            py, px = py[inside], px[inside]
            length, share, run = _longest_covered_run(wide[py, px])
            if length < need or share < DIAG_MIN_SHARE:
                continue
            # mean contrast along the line, best of three parallel offsets (rounding)
            strength = max(
                float(contrast[np.clip(py[run] + round(d * sin[ti]), 0, h - 1),
                               np.clip(px[run] + round(d * cos[ti]), 0, w - 1)].mean())
                for d in (-1, 0, 1))
            if strength >= DIAG_MIN_STRENGTH:
                angle = (90 - round(float(np.rad2deg(thetas[ti])))) % 180
                return f"composite/panels (straight divider line at {angle} deg)"
    return ""


def panel_check(grey: F32) -> str:
    """Empty string, or why the picture looks like a composite of panels: a straight
    divider line, or a white gutter, across the full height or width, or a long
    straight thin line at any angle (:func:`straight_line_check`)."""
    for axis, name in ((1, "vertical"), (0, "horizontal")):
        size = grey.shape[1] if axis == 1 else grey.shape[0]
        share, where = _line_share(grey, axis)
        if share >= PANEL_LINE_SHARE:
            return f"composite/panels ({name} divider at {where * 100 // size}%)"
        margin = max(5, round(size * PANEL_MARGIN))
        lines = grey if axis == 1 else grey.T  # columns of ``lines`` = candidate dividers
        inner = lines[:, margin:size - margin]
        where = _gutter(lines, margin, size)
        if where >= 0:
            return f"composite/panels ({name} white gutter at {where * 100 // size}%)"
    return straight_line_check(grey)


@dataclass
class _Blob:
    x0: int
    y0: int
    x1: int  # exclusive
    y1: int
    count: int = 0

    @property
    def w(self) -> int:
        return self.x1 - self.x0

    @property
    def h(self) -> int:
        return self.y1 - self.y0


def label_blobs(mask: NDArray[np.bool_]) -> tuple[NDArray[np.int32], list[_Blob]]:
    """8-connected components of ``mask``: label image (0 = background, blob i has
    label i + 1) and bounding boxes. Run-length union-find, numpy only."""
    height, width = mask.shape
    padded = np.zeros((height, width + 2), dtype=np.int8)
    padded[:, 1:-1] = mask
    edges = np.diff(padded, axis=1)
    starts_y, starts_x = np.nonzero(edges == 1)
    _, ends_x = np.nonzero(edges == -1)
    n = len(starts_x)
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    ys, xs, xe = starts_y.tolist(), starts_x.tolist(), ends_x.tolist()
    prev_lo = prev_hi = 0
    prev_y = -2
    i = 0
    while i < n:
        y = ys[i]
        j = i
        while j < n and ys[j] == y:
            j += 1
        if prev_y == y - 1:
            p = prev_lo
            for a in range(i, j):
                while p < prev_hi and xe[p] < xs[a]:  # previous run ends left of a (8-conn)
                    p += 1
                q = p
                while q < prev_hi and xs[q] <= xe[a]:
                    ra, rq = find(a), find(q)
                    if ra != rq:
                        parent[max(ra, rq)] = min(ra, rq)
                    q += 1
        prev_lo, prev_hi, prev_y = i, j, y
        i = j
    labels = np.zeros((height, width), dtype=np.int32)
    roots: dict[int, int] = {}
    blobs: list[_Blob] = []
    for a in range(n):
        r = find(a)
        idx = roots.get(r)
        if idx is None:
            idx = roots[r] = len(blobs)
            blobs.append(_Blob(xs[a], ys[a], xe[a], ys[a] + 1))
        b = blobs[idx]
        b.x0, b.x1 = min(b.x0, xs[a]), max(b.x1, xe[a])
        b.y0, b.y1 = min(b.y0, ys[a]), max(b.y1, ys[a] + 1)
        b.count += xe[a] - xs[a]
        labels[ys[a], xs[a]:xe[a]] = idx + 1
    return labels, blobs


def _filter(mask: NDArray[np.bool_], size: int, kind: Literal["min", "max"]) -> NDArray[np.bool_]:
    im = Image.fromarray(mask.astype(np.uint8) * 255)
    flt = ImageFilter.MinFilter(size) if kind == "min" else ImageFilter.MaxFilter(size)
    return np.asarray(im.filter(flt)) > 127


def marking_check(rgb: Image.Image) -> str:
    """Empty string, or why the picture looks marked up: several thin rings (or a
    box outline) drawn in one saturated colour."""
    hsv = np.asarray(rgb.convert("HSV"), dtype=np.int16)
    hue, sat, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    mask = (sat >= MARK_MIN_SAT) & (val >= MARK_MIN_VAL)
    if not mask.any():
        return ""
    opened = _filter(_filter(mask, 5, "min"), 5, "max")
    thin = mask & ~opened  # strokes narrower than ~5 px
    labels, blobs = label_blobs(thin)
    if not blobs:
        return ""
    yy, xx = np.nonzero(labels)
    lab = labels[yy, xx] - 1
    cnt = np.bincount(lab, minlength=len(blobs)).astype(np.float64)
    cx = np.bincount(lab, weights=xx, minlength=len(blobs)) / np.maximum(cnt, 1)
    cy = np.bincount(lab, weights=yy, minlength=len(blobs)) / np.maximum(cnt, 1)
    dist = np.hypot(xx - cx[lab], yy - cy[lab])
    d1 = np.bincount(lab, weights=dist, minlength=len(blobs)) / np.maximum(cnt, 1)
    d2 = np.bincount(lab, weights=dist * dist, minlength=len(blobs)) / np.maximum(cnt, 1)
    dstd = np.sqrt(np.maximum(d2 - d1 * d1, 0.0))
    # hue is circular (0..255): average as an angle
    ang = hue[yy, xx].astype(np.float64) * (2 * np.pi / 256)
    hx = np.bincount(lab, weights=np.cos(ang), minlength=len(blobs))
    hy = np.bincount(lab, weights=np.sin(ang), minlength=len(blobs))
    blob_hue = (np.arctan2(hy, hx) % (2 * np.pi)) * 256 / (2 * np.pi)
    rings: list[float] = []
    for i, b in enumerate(blobs):
        w, h = b.w, b.h
        if b.count < 12:
            continue
        hollow = not mask[min(int(cy[i]), mask.shape[0] - 1), min(int(cx[i]), mask.shape[1] - 1)]
        fill = b.count / (w * h)
        if 8 <= w <= 160 and 8 <= h <= 160 and 0.6 <= w / h <= 1.6 and hollow and fill < 0.5 \
                and d1[i] > 3 and dstd[i] / d1[i] < 0.2:
            rings.append(float(blob_hue[i]))  # ring / circle
        elif w >= 40 and h >= 30 and hollow and fill < 0.3:
            edge = 3
            sub = labels[b.y0:b.y1, b.x0:b.x1] == i + 1
            border = sub.copy()
            border[edge:-edge, edge:-edge] = False
            if border.sum() >= 0.9 * b.count and sub[:, :edge].any() and sub[:, -edge:].any() \
                    and sub[:edge].any() and sub[-edge:].any():
                return f"marked up (box outline {w}x{h} px)"
    if len(rings) >= MARK_MIN_RINGS:
        hues = np.array(rings)
        for h0 in hues:  # most rings share one hue (within ~20 of 256)
            diff = np.abs((hues - h0 + 128) % 256 - 128)
            if int((diff <= 20).sum()) >= MARK_MIN_RINGS:
                return f"marked up ({int((diff <= 20).sum())} marker rings)"
    return ""


def text_check(grey: F32) -> str:
    """Empty string, or why the picture seems to carry printed text: a row of at
    least ``TEXT_MIN_CHARS`` sharp, high-contrast, character-sized blobs of similar
    height on a common baseline (white on dark or dark on light).

    Text printed sideways (micrograph scale bars: "TILT 82° ROT 976°") is looked for
    in the transposed picture, with stricter shapes: rows of slats or foam wedges
    turned on their side look like thin, small letters."""
    found = _text_rows(grey, min_h=7, min_aspect=0.0)
    if found:
        return f"text in picture ({found})"
    found = _text_rows(np.ascontiguousarray(grey.T), min_h=TEXT_VERTICAL_MIN_H,
                       min_aspect=TEXT_VERTICAL_MIN_ASPECT)
    if found:
        return f"text in picture ({found}, vertical)"
    return ""


def _text_rows(grey: F32, *, min_h: int, min_aspect: float) -> str:
    im = Image.fromarray(np.clip(grey, 0, 255).astype(np.uint8))
    bg = np.asarray(im.filter(ImageFilter.BoxBlur(12)), dtype=np.float32)
    for name, mask in (("light", (grey - bg > TEXT_CONTRAST) & (grey > 150)),
                       ("dark", (bg - grey > TEXT_CONTRAST) & (grey < 110))):
        if mask.mean() > 0.2:
            continue
        _, blobs = label_blobs(mask)
        chars = [b for b in blobs
                 if min_h <= b.h <= 60 and max(2.0, min_aspect * b.h) <= b.w <= 1.6 * b.h
                 and 0.12 * b.w * b.h <= b.count <= 0.85 * b.w * b.h]
        line = _longest_text_line(chars)
        if len(line) >= TEXT_MIN_CHARS and _varied(line):
            return f"{len(line)} aligned {name} characters"
    return ""


def _longest_text_line(chars: Sequence[_Blob]) -> list[_Blob]:
    """Longest chain of blobs left to right with a common baseline, similar
    heights and character-sized gaps."""
    by_x = sorted(chars, key=lambda b: b.x0)
    chain_len = [1] * len(by_x)
    prev = [-1] * len(by_x)
    for i, b in enumerate(by_x):
        for j in range(i - 1, -1, -1):
            a = by_x[j]
            if b.x0 - a.x1 > 1.2 * max(a.h, b.h):
                if b.x0 - a.x0 > 6 * max(a.h, b.h):
                    break
                continue
            if a.x1 > b.x0 + 1:
                continue  # overlapping: not side by side
            hmax, hmin = max(a.h, b.h), min(a.h, b.h)
            if hmax > 1.8 * hmin or abs(a.y1 - b.y1) > 0.2 * hmax + 1:
                continue
            if chain_len[j] + 1 > chain_len[i]:
                chain_len[i], prev[i] = chain_len[j] + 1, j
    if not by_x:
        return []
    i = max(range(len(by_x)), key=lambda k: chain_len[k])
    out: list[_Blob] = []
    while i >= 0:
        out.append(by_x[i])
        i = prev[i]
    return out[::-1]


def _varied(blobs: Sequence[_Blob]) -> bool:
    """Letters differ in width and ink; rows of identical holes or dots do not."""
    widths = np.array([b.w for b in blobs], dtype=np.float64)
    fills = np.array([b.count / (b.w * b.h) for b in blobs], dtype=np.float64)
    return bool(widths.std() / widths.mean() >= TEXT_VARIETY
                or fills.std() / fills.mean() >= TEXT_VARIETY)


def pixel_check(img: Image.Image) -> str:
    """Empty string, or why the picture is unfit as a full-screen background:
    too dark, a composite of panels, marked up with rings/boxes, or printed text."""
    rgb = _analysis_image(img)
    grey = np.asarray(rgb.convert("L"), dtype=np.float32)
    return dark_check(grey) or panel_check(grey) or marking_check(rgb) or text_check(grey)


# --- download + store ---------------------------------------------------------------


def _store(cand: Candidate, dest: Path) -> tuple[int, int]:
    """Download, verify size and pixel quality, save as JPEG at ``dest``; return the
    stored size."""
    data = http_get(cand.download_url)
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.load()
            img = im.convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise AssetError(f"not a readable image ({exc})") from exc
    if img.width < MIN_WIDTH:
        raise AssetError(f"too small ({img.width} px)")
    reason = pixel_check(img)
    if reason:
        raise AssetError(reason)
    if img.width > MAX_STORED_WIDTH:
        h = round(img.height * MAX_STORED_WIDTH / img.width)
        img = img.resize((MAX_STORED_WIDTH, h), Image.Resampling.LANCZOS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    img.save(tmp, "JPEG", quality=92)
    tmp.replace(dest)
    return img.size


SearchFn = Callable[[str, _Run], Iterator[Candidate]]


def _download(cands: Sequence[Candidate], run: _Run, dest: Path) -> ImageAsset | None:
    """First candidate that downloads and passes the size check."""
    for cand in cands:
        try:
            _store(cand, dest)
        except NetworkError as exc:
            run.errors.append(f"{run.key}: {exc}")
            continue
        except AssetError as exc:
            run.reject(cand.provider, cand.title, cand.source_url, str(exc))
            run.used_sources.add(cand.source_url)  # not downloaded (and rejected) again
            continue
        run.used_sources.add(cand.source_url)
        return ImageAsset(dest, cand.title, cand.author, cand.license, cand.source_url,
                          cand.provider)
    return None


def _collect(search: SearchFn, query: str, run: _Run, limit: int) -> list[Candidate]:
    out: list[Candidate] = []
    try:
        for cand in search(query, run):
            out.append(cand)
            if len(out) >= limit:
                break
    except AssetError as exc:  # the search request itself failed
        log.warning("image search failed: %s", exc)
        run.errors.append(f"{run.key}: search failed: {exc}")
    return out


def rank_candidates(cands: Sequence[Candidate], intent: str, run: _Run,
                    threshold: float = MIN_RELEVANCE, *, subject: str = "") -> list[Candidate]:
    """Drop photos of people (recorded as rejected) and candidates below
    ``threshold``; the rest sorted by relevance (earlier = preferred on ties).
    At ``MIN_AUTO_RELEVANCE`` the keywords must also be close together."""
    scored: list[tuple[float, int, Candidate]] = []
    for i, cand in enumerate(cands):
        reason = people_check(cand.title, cand.description, cand.categories) \
            or diagram_check(cand.title, cand.description) \
            or off_topic_check(cand.title, cand.categories) \
            or organism_check(intent, cand.title, cand.description, cand.categories) \
            or (organism_check(subject, cand.title, cand.description, cand.categories)
                if subject and subject != intent else "")
        if reason:
            run.reject(cand.provider, cand.title, cand.source_url, reason)
            continue
        score = relevance_score(intent, cand.title, cand.description, cand.categories)
        if scientific_name_in(intent, cand.title, cand.description, cand.categories) \
                or (subject and subject != intent
                    and scientific_name_in(subject, cand.title, cand.description,
                                           cand.categories)):
            score = max(score, 1.0)  # "Vampyroteuthis infernalis" is a "vampire squid"
        elif threshold >= MIN_AUTO_RELEVANCE and not keywords_close(intent, cand.title,
                                                                    cand.categories):
            continue
        if score >= threshold:
            scored.append((score, i, cand))
            continue
        hardware = hardware_check(intent, cand.title, cand.description)
        if hardware and score / HARDWARE_FACTOR >= threshold:  # only the penalty stopped it
            run.reject(cand.provider, cand.title, cand.source_url, hardware)
    scored.sort(key=lambda t: (-t[0], t[1]))
    return [c for _, _, c in scored]


def _query_plan(request: str, queries: Sequence[str]) -> list[tuple[str, str, float]]:
    """(query, intent, threshold): request variants are judged against the whole
    request with ``MIN_RELEVANCE``; headline/subject queries against themselves
    with ``MIN_AUTO_RELEVANCE``."""
    plan: list[tuple[str, str, float]] = []
    if request:
        plan += [(q, request, MIN_RELEVANCE) for q in search_queries(request)]
    plan += [(q.replace('"', "").strip(), q, MIN_AUTO_RELEVANCE)  # search text unquoted
             for q in queries]
    seen: set[str] = set()
    out = []
    for q, intent, threshold in plan:
        if q and q not in seen:
            seen.add(q)
            out.append((q, intent, threshold))
    return out


def find_image(request: str, queries: Sequence[str], run: _Run, dest: Path,
               searchers: Sequence[SearchFn] = (nasa_search, commons_search)) -> ImageAsset | None:
    """Pick the image for one segment.

    ``request`` URL -> exactly that image (the author's choice: no relevance or
    people check). Otherwise per query (``request`` variants, then ``queries``):
    up to ``TOP_CANDIDATES`` licence-checked candidates from NASA and from
    Commons are scored; the most relevant one at or above the threshold
    (``MIN_RELEVANCE`` for the author's query, ``MIN_AUTO_RELEVANCE`` for
    guessed ones) wins (NASA first on ties). ``None`` when nothing qualifies - a wrong image
    is worse than the plain card.
    """
    request = request.strip()
    if request and is_url(request):
        direct = dataclasses.replace(run, used_sources=set())  # may repeat another image
        given = _collect(lambda _q, r: candidates_for_url(request, r), request, direct, 1)
        found = _download(given, direct, dest)
        if found:
            return found
        request = ""
    for query, intent, threshold in _query_plan(request, queries):
        cands: list[Candidate] = []
        for search in searchers:
            cands += _collect(search, query, run, TOP_CANDIDATES)
        found = _download(rank_candidates(cands, intent, run, threshold), run, dest)
        if found:
            return found
    return None


# --- credits.json / cache -----------------------------------------------------------


def _load_cache(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict) or data.get("version") != CACHE_VERSION:
        return {}
    return data


def _asset_from_cache(entry: Any, images_dir: Path) -> ImageAsset | None:
    if not isinstance(entry, Mapping):
        return None
    try:
        path = images_dir / str(entry["file"])
        provider = entry["provider"]
        if provider not in ("nasa", "noaa", "wikimedia") or not path.is_file():
            return None
        if diagram_check(str(entry["title"])):  # picked before the diagram filter
            return None
        author, lic = clean_author(entry["author"]), str(entry["license"])
        if not author:
            if lic.startswith("CC BY"):  # picked before the attribution check
                return None
            author = PROVIDER_NAMES[provider]
        return ImageAsset(path, str(entry["title"]), author, lic,
                          str(entry["source_url"]), provider)
    except KeyError:
        return None


def _segment_requests(episode: Episode) -> list[tuple[str, str, list[str]]]:
    """(key, image request, fallback queries) per segment that should get an image."""
    intro_image = getattr(episode, "intro_image", None)
    intro_request = intro_image.strip() if isinstance(intro_image, str) else ""
    out = [("intro", intro_request, segment_queries(episode.topic, episode.intro["en"]))]
    for item in episode.items:
        image = getattr(item, "image", None)
        request = image.strip() if isinstance(image, str) else ""
        out.append((f"item{item.rank:02d}", request,
                    segment_queries(item.headline["en"], item.text["en"], episode.topic)))
    return out


def fetch_images(episode: Episode, out_dir: Path, *, offline: bool = False) -> dict[str, ImageAsset]:
    """Segment key -> image, for every item and (when found) the intro.

    Images go to ``out_dir/images/<key>.jpg``; ``out_dir/images/credits.json``
    lists the chosen images (with attribution) and every rejected candidate
    with its reason. Cached entries are reused while their request is
    unchanged; with ``offline=True`` only the cache is used. Segments without
    a usable image are missing from the result.
    """
    images_dir = Path(out_dir) / IMAGES_DIRNAME
    images_dir.mkdir(parents=True, exist_ok=True)
    credits_path = images_dir / CREDITS_FILENAME
    cache = _load_cache(credits_path)
    cached_images: Mapping[str, Any] = cache.get("images", {}) or {}
    old_rejected = [r for r in cache.get("rejected", []) if isinstance(r, Mapping)]

    result: dict[str, ImageAsset] = {}
    entries: dict[str, dict[str, Any]] = {}
    rejected: list[dict[str, Any]] = []
    errors: list[str] = []
    used: set[str] = set()

    for key, request, queries in _segment_requests(episode):
        req_id = request or " | ".join(queries)
        entry = cached_images.get(key)
        asset = None
        if isinstance(entry, Mapping) and entry.get("request") == req_id:
            asset = _asset_from_cache(entry, images_dir)
        if asset is not None:
            rejected.extend(dict(r) for r in old_rejected if r.get("key") == key)
        elif not offline:
            run = _Run(key, used_sources=used)
            asset = find_image(request, queries, run, images_dir / f"{key}.jpg")
            rejected.extend(asdict(r) for r in run.rejected)
            errors.extend(run.errors)
        if asset is None:
            continue
        used.add(asset.source_url)
        result[key] = asset
        entries[key] = {
            "request": req_id,
            "file": asset.path.name,
            "title": asset.title,
            "author": asset.author,
            "license": asset.license,
            "source_url": asset.source_url,
            "provider": asset.provider,
        }

    credits = {"version": CACHE_VERSION, "episode": episode.id, "images": entries,
               "rejected": rejected, "errors": errors}
    credits_path.write_text(json.dumps(credits, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
    return result


# --- several images per segment ---------------------------------------------------------

SETS_DIRNAME = "sets"  # out_dir/images/sets/<key>-<n>.jpg + credits.json
SETS_CACHE_VERSION = 4  # 2: duplicate pictures, anchored extras; 4: pixel checks


DUPLICATE_DIFF = 12.0  # max mean abs difference (0..255) of 32x18 grey thumbnails ...
DUPLICATE_CORR = 0.95  # ... and min correlation: the same picture under two source pages


def image_signature(path: Path) -> bytes:
    """Tiny grey thumbnail used to spot the same picture under two source pages."""
    with Image.open(path) as im:
        return im.convert("L").resize((32, 18), Image.Resampling.BILINEAR).tobytes()


def _correlation(a: bytes, b: bytes) -> float:
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    if va == 0 or vb == 0:
        return 1.0 if va == vb else 0.0
    return float(cov / (va * vb) ** 0.5)


def is_duplicate(sig: bytes, seen: Sequence[bytes]) -> bool:
    """Same picture (resized, recompressed, slightly recoloured), not just two dark
    space photos: close in brightness *and* in structure."""
    for other in seen:
        if len(other) != len(sig):
            continue
        diff = sum(abs(a - b) for a, b in zip(sig, other)) / len(sig)
        if diff < DUPLICATE_DIFF and _correlation(sig, other) >= DUPLICATE_CORR:
            return True
    return False


def title_key(title: str) -> str:
    """``"Neutron star Interior Composition Explorer (NICER)"`` ->
    ``"neutron star interior composition explorer"``: titles compared for variety."""
    t = re.sub(r"\s*\([^()]*\)\s*$", "", title.strip())
    return " ".join(re.findall(r"[a-z0-9]+", (t or title).lower()))


def _download_many(cands: Sequence[Candidate], run: _Run, dest_for: Callable[[int], Path],
                   limit: int, seen: list[bytes],
                   titles: set[str] | None = None) -> list[ImageAsset]:
    """Download candidates in order until ``limit`` images are stored, skipping
    sources already used, titles already in ``titles`` (one picture per title, for
    variety) and pictures that look like one in ``seen``. ``seen`` and ``titles``
    are extended with every stored image."""
    titles = set() if titles is None else titles
    found: list[ImageAsset] = []
    for cand in cands:
        if len(found) >= limit:
            break
        if cand.source_url in run.used_sources:
            continue
        tkey = title_key(cand.title)
        if tkey in titles:
            run.reject(cand.provider, cand.title, cand.source_url,
                       "same title as another image of this segment")
            run.used_sources.add(cand.source_url)  # not offered (and rejected) again
            continue
        dest = dest_for(len(found))
        asset = _download([cand], run, dest)
        if asset is None:
            continue
        sig = image_signature(dest)
        if is_duplicate(sig, seen):
            run.reject(cand.provider, cand.title, cand.source_url, "duplicate of another image")
            dest.unlink(missing_ok=True)
            continue
        seen.append(sig)
        titles.add(tkey)
        found.append(asset)
    return found


def _shares_keyword(query: str, anchor: str) -> bool:
    words = {_stem(w) for w in _keywords(anchor.replace('"', " "))}
    return any(_stem(w) in words for w in _keywords(query.replace('"', " ")))


# Second-round search terms for subjects that the headline names in everyday words.
_DEBRIS_TERMS = ("orbital debris", "space debris", "satellite collision", "debris impact",
                 "hypervelocity impact", "micrometeoroid impact", "iss window impact",
                 "whipple shield impact test", "debris field earth orbit")
RELATED_QUERIES: dict[str, tuple[str, ...]] = {"junk": _DEBRIS_TERMS, "debris": _DEBRIS_TERMS}

Plan = list[tuple[str, str, float]]


def fallback_queries(request: str, headline: str) -> tuple[Plan, Plan]:
    """Second-round (query, intent, threshold) lists for a segment with too few
    images: ``(first page, one page deeper)``, all judged with
    ``MIN_AUTO_RELEVANCE`` against the query itself.

    First page: the first two keywords of the ``headline`` ("Space Junk Faster
    Than a Bullet" -> ``space junk``) - for a text ``request`` only if they share
    a word with it (the headline of a neutron-star fact names a "sugar cube") -
    then ``RELATED_QUERIES`` for words of the headline or request ("junk" ->
    "orbital debris", ...). Deeper: the request's first query variants (deeper
    pages are noisier: every request word close together in the title or a
    category), or the headline pair without a text request.
    """
    text_request = request.strip() if request and not is_url(request) else ""
    first: Plan = []
    words = [w for w in _keywords(headline) if w not in _GENERIC]
    if len(words) >= 2:
        pair = " ".join(words[:2])
        if not text_request or _shares_keyword(pair, text_request):
            first.append((pair, pair, MIN_AUTO_RELEVANCE))
    for word in _keywords(f"{headline} {text_request}"):
        for term in RELATED_QUERIES.get(_stem(word), ()):
            if all(term != q for q, _, _ in first):
                first.append((term, term, MIN_AUTO_RELEVANCE))
    if text_request:
        deeper = [(q, text_request, MIN_AUTO_RELEVANCE) for q in search_queries(text_request)[:2]]
    else:
        deeper = first[:1]
    return first, deeper


def find_images(request: str, queries: Sequence[str], run: _Run, dest_for: Callable[[int], Path],
                limit: int, *, anchor: str = "", seen: list[bytes] | None = None,
                headline: str = "",
                searchers: Sequence[SearchFn] = (nasa_search, commons_search),
                more_searchers: Sequence[SearchFn] = (nasa_search_more, commons_search_more),
                ) -> list[ImageAsset]:
    """Up to ``limit`` images for one segment, best first.

    Same rules as :func:`find_image`: a ``request`` URL is taken as the first
    image (the author's choice, but it must pass the pixel checks); then the
    request's query variants (judged against the request with ``MIN_RELEVANCE``)
    and the guessed ``queries`` (``MIN_AUTO_RELEVANCE``) fill up the rest. Every
    candidate passes the licence, people, hardware, relevance and pixel filters;
    images already in ``run.used_sources`` are skipped, and so are pictures that
    look like one in ``seen`` (the same image under another source page) and a
    second picture with the same title.

    Guessed queries only fill up a segment with an author ``request`` when they
    share a keyword with ``anchor`` (the request text and the headline): the
    narration names side subjects ("magnetic field") that make poor extras.

    Still short of ``limit``: a second round with :func:`fallback_queries` from
    the ``headline`` and related terms (``searchers``), then the request one
    page deeper (``more_searchers``).
    """
    seen = [] if seen is None else seen
    titles: set[str] = set()
    found: list[ImageAsset] = []
    request = request.strip()
    original = request
    has_request = bool(request)
    if request and is_url(request):
        given = _collect(lambda _q, r: candidates_for_url(request, r), request, run, 1)
        found += _download_many(given, run, dest_for, 1, seen, titles)
        request = ""
    tried: set[tuple[str, str]] = set()
    # The segment's subject: the request, or the file name of an author's URL. Its
    # organism must be named by every extra picture ('"her eggs"' -> hens).
    subject = original
    if is_url(original):
        subject = _clean_file_title(urllib.parse.unquote(
            urllib.parse.urlparse(original).path.rsplit("/", 1)[-1]))

    def search_round(plan: Sequence[tuple[str, str, float]],
                     engines: Sequence[SearchFn], *, anchored: bool = True) -> None:
        for query, intent, threshold in plan:
            if len(found) >= limit:
                return
            if anchored and has_request and threshold >= MIN_AUTO_RELEVANCE and anchor \
                    and not _shares_keyword(intent, anchor):
                continue
            cands: list[Candidate] = []
            for search in engines:
                cands += _collect(search, query, run, TOP_CANDIDATES)
            if (host_blocked("commons.wikimedia.org") or host_blocked("upload.wikimedia.org")) \
                    and nasa_search in engines:
                # Commons is rate-limited: take more from NASA instead
                cands += _collect(nasa_search_more, query, run, TOP_CANDIDATES)
            ranked = rank_candidates(cands, intent, run, threshold, subject=subject)
            found.extend(_download_many(ranked, run, lambda i: dest_for(len(found) + i),
                                        limit - len(found), seen, titles))

    plan = _query_plan(request, queries)
    tried.update((q, i) for q, i, _ in plan)
    search_round(plan, searchers)
    if len(found) < limit and headline:
        first, deeper = fallback_queries(original, headline)
        search_round([p for p in first if (p[0], p[1]) not in tried], searchers, anchored=False)
        search_round(deeper, more_searchers, anchored=False)
    return found


def _asset_entry(asset: ImageAsset) -> dict[str, Any]:
    return {"file": asset.path.name, "title": asset.title, "author": asset.author,
            "license": asset.license, "source_url": asset.source_url,
            "provider": asset.provider}


def fetch_image_sets(episode: Episode, out_dir: Path, *, per_segment: int = 4,
                     offline: bool = False) -> dict[str, list[ImageAsset]]:
    """Segment key -> 0..``per_segment`` relevant, licence-checked images, best first.

    Same sources and filters as :func:`fetch_images`; no image is used in two
    segments (an author's URL ``image`` is reserved for its own segment).
    Files: ``out_dir/images/sets/<key>-<n>.jpg`` and
    ``out_dir/images/sets/credits.json`` (chosen images with attribution,
    rejected candidates with reasons, ``underfilled``: segments with fewer than
    ``per_segment`` images; also the cache, reused while a segment's request and
    ``per_segment`` are unchanged). Every stored picture is credited: a segment
    hit by network errors keeps its credited images and is marked ``"retry"``
    (fetched again on the next online run); pictures without a credit are
    deleted. ``offline=True`` uses the
    cache only. Every segment key of the episode except the outro is in the
    result (possibly with an empty list).
    """
    if per_segment < 1:
        raise ValueError("per_segment must be at least 1")
    sets_dir = Path(out_dir) / IMAGES_DIRNAME / SETS_DIRNAME
    sets_dir.mkdir(parents=True, exist_ok=True)
    credits_path = sets_dir / CREDITS_FILENAME
    cache = _load_sets_cache(credits_path)
    cached: Mapping[str, Any] = cache.get("images", {}) or {}
    old_rejected = [r for r in cache.get("rejected", []) if isinstance(r, Mapping)]

    requests = _segment_requests(episode)
    reserved = {req for _, req, _ in requests if req and is_url(req)}
    result: dict[str, list[ImageAsset]] = {}
    entries: dict[str, dict[str, Any]] = {}
    rejected: list[dict[str, Any]] = []
    errors: list[str] = []
    used: set[str] = set()
    seen: list[bytes] = []
    anchors = {"intro": episode.topic}
    anchors.update({f"item{it.rank:02d}": it.headline["en"] for it in episode.items})
    headlines = dict(anchors)

    # Pass 1: valid cache entries (their images are taken before anything is fetched).
    todo: list[tuple[str, str, list[str], str]] = []
    for key, request, queries in requests:
        req_id = request or " | ".join(queries)
        entry = cached.get(key)
        assets_: list[ImageAsset] | None = None
        if isinstance(entry, Mapping) and entry.get("request") == req_id \
                and entry.get("per_segment") == per_segment \
                and (offline or not entry.get("retry")):
            items = entry.get("images")
            if isinstance(items, list):
                loaded = [_asset_from_cache(e, sets_dir) for e in items]
                if all(a is not None for a in loaded):
                    assets_ = [a for a in loaded if a is not None]
        if assets_ is None:
            todo.append((key, request, queries, req_id))
            result[key] = []
            continue
        result[key] = assets_
        used.update(a.source_url for a in assets_)
        seen.extend(image_signature(a.path) for a in assets_)
        entries[key] = {"request": req_id, "per_segment": per_segment,
                        "images": [_asset_entry(a) for a in assets_]}
        rejected.extend(dict(r) for r in old_rejected if r.get("key") == key)

    # Pass 2: fetch the rest.
    for key, request, queries, req_id in todo:
        if offline:
            continue
        own = request if request in reserved else ""
        run = _Run(key, used_sources=used | (reserved - {own}))
        for old in sets_dir.glob(f"{key}-*.jpg"):
            old.unlink()
        anchor = f"{'' if is_url(request) else request} {anchors.get(key, '')}"
        found = find_images(request, queries, run, functools.partial(_set_path, sets_dir, key),
                            per_segment, anchor=anchor, seen=seen,
                            headline=headlines.get(key, ""))
        rejected.extend(asdict(r) for r in run.rejected)
        errors.extend(run.errors)
        result[key] = found
        used.update(a.source_url for a in found)
        # Every stored image is credited, also after a network failure; such a
        # segment is marked "retry" and fetched again next time (online).
        entries[key] = {"request": req_id, "per_segment": per_segment,
                        "images": [_asset_entry(a) for a in found]}
        if run.errors:
            entries[key]["retry"] = True

    # Author's "skip_images": also drops cached pictures, without searching again
    # (a new search gives different pictures from run to run).
    skip = [s.casefold() for s in episode.skip_images]
    if skip:
        def keep(title: str) -> bool:
            return not any(s in title.casefold() for s in skip)

        result = {k: [a for a in v if keep(a.title)] for k, v in result.items()}
        for entry in entries.values():
            entry["images"] = [e for e in entry["images"] if keep(e["title"])]

    # No picture on disk without a credit (left over from older runs, or offline).
    credited = {e["file"] for v in entries.values() for e in v["images"]}
    for path in sets_dir.glob("*.jpg"):
        if path.name not in credited:
            path.unlink()

    underfilled = {k: len(v) for k, v in result.items() if len(v) < per_segment}
    for k, n in underfilled.items():
        log.warning("%s: only %d of %d images passed the filters (fewer good pictures "
                    "rather than weak ones)%s", k, n, per_segment,
                    "; network errors, fetched again next run"
                    if entries.get(k, {}).get("retry") else "")
    credits = {"version": SETS_CACHE_VERSION, "episode": episode.id, "images": entries,
               "underfilled": underfilled, "rejected": _unique_rejections(rejected),
               "errors": errors}
    credits_path.write_text(json.dumps(credits, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
    return result


def _unique_rejections(rejected: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Rejections without repeats (a candidate found by several queries)."""
    out: list[dict[str, Any]] = []
    keys: set[tuple[str, str, str]] = set()
    for r in rejected:
        k = (str(r.get("key")), str(r.get("source_url")), str(r.get("reason")))
        if k not in keys:
            keys.add(k)
            out.append(dict(r))
    return out


def _set_path(sets_dir: Path, key: str, index: int) -> Path:
    return sets_dir / f"{key}-{index}.jpg"


def _load_sets_cache(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict) or data.get("version") != SETS_CACHE_VERSION:
        return {}
    return data


def unique_credits(images: Mapping[str, ImageAsset]) -> list[ImageAsset]:
    """Images in segment order without duplicates (same source page)."""
    seen: set[str] = set()
    out: list[ImageAsset] = []
    for asset in images.values():
        if asset.source_url not in seen:
            seen.add(asset.source_url)
            out.append(asset)
    return out
