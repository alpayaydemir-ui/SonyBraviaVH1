"""Licence-filtered Wikimedia Commons photos for tools/top5 (public domain, CC0, CC BY, CC BY-SA).

The Commons API rate-limits this cloud network, so this reads the ordinary search and file
pages. Every picked photo must still be checked by eye (correct subject, crop).

usage:
  python tools/top5/fetch.py search KEY "query" [n]   candidates -> $TOP5_WORK/cand/KEY/, one sheet
  python tools/top5/fetch.py pick KEY "File:Name" [focus_x focus_y] [cover|contain]
                                                     large copy -> $TOP5_WORK/img/KEY.jpg + images.json
"""
from __future__ import annotations

import html
import io
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from top5 import HERE, WORK, image_index

UA = "GenericMediaBot/1.0 (educational video project)"
ALLOWED = re.compile(r"^(public domain|cc0|cc[ -]by(-sa)?[ -]?\d|pd\b)", re.I)
INDEX = HERE / "images.json"
PAUSE = 4.0  # seconds between requests


def get(url: str, tries: int = 60) -> bytes:
    """One polite request at a time (Wikimedia robot policy): a pause before each, and on 429
    the server's Retry-After is waited out."""
    for i in range(tries):
        time.sleep(PAUSE)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code != 429 or i == tries - 1:
                raise
            wait = int(e.headers.get("Retry-After") or 0) or 15 * (i + 1)
            print(f"429, waiting {wait}s", flush=True)
            time.sleep(min(wait, 900) + 5)
    raise RuntimeError(url)


def text(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def licence_ok(short: str) -> bool:
    low = short.lower()
    return bool(ALLOWED.match(low)) and "nc" not in re.split(r"[ -]", low) and "nd" not in re.split(r"[ -]", low)


def page_files(url: str) -> list[str]:
    """Photo files linked from a Commons category page or a Wikipedia article."""
    page = get(url).decode("utf-8", "replace")
    titles = []
    for m in re.finditer(r'href="(?:(?:https:)?//(?:commons\.wikimedia|en\.wikipedia)\.org)?/wiki/(File:[^"#?]+\.(?:jpe?g|png|JPG|JPEG|PNG))"', page):
        t = urllib.parse.unquote(html.unescape(m.group(1))).replace("_", " ")
        if t not in titles:
            titles.append(t)
    return titles


def search(query: str, limit: int = 30) -> list[str]:
    """``cat:Name`` (Commons category), ``wiki:Title`` (English Wikipedia article) or words."""
    kind, _, name = query.partition(":")
    if kind in ("cat", "wiki"):
        base = "https://commons.wikimedia.org/wiki/Category:" if kind == "cat" else "https://en.wikipedia.org/wiki/"
        return page_files(base + urllib.parse.quote(name.replace(" ", "_"), safe="(),_-"))
    for attempt in range(3):  # a throttled search page comes back without results
        titles = _search(query, limit)
        if titles:
            return titles
        time.sleep(10 * (attempt + 1))
    return []


def _search(query: str, limit: int) -> list[str]:
    q = urllib.parse.urlencode({"title": "Special:Search", "search": query + " filetype:bitmap", "ns6": 1,
                                "profile": "advanced", "fulltext": 1, "limit": limit})
    page = get("https://commons.wikimedia.org/w/index.php?" + q).decode("utf-8", "replace")
    titles = []
    for m in re.finditer(r'class="mw-search-result-heading[^"]*".*?title="(File:[^"]+)"|<a href="/wiki/(File:[^"#]+)" title="File:', page, re.S):
        t = html.unescape(urllib.parse.unquote(m.group(1) or m.group(2))).replace("_", " ")
        if t not in titles and re.search(r"\.(jpe?g|png)$", t, re.I):
            titles.append(t)
    return titles


def info(title: str) -> dict | None:
    url = "https://commons.wikimedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"), safe=":/(),_-")
    page = get(url).decode("utf-8", "replace").replace("&#95;", "_")
    lic = re.search(r'class="licensetpl_short"[^>]*>(.*?)</span>', page, re.S)
    orig = re.search(r'<div class="fullImageLink" id="file"><a href="([^"]+)"', page)
    if not lic or not orig:
        return None
    short = text(lic.group(1))
    if not licence_ok(short):
        return None
    aut = re.search(r'id="fileinfotpl_aut"[^>]*>.*?</td>\s*<td[^>]*>(.*?)</td>', page, re.S)
    author = text(aut.group(1)) if aut else ""
    if not author:
        cred = re.search(r'class="licensetpl_attr"[^>]*>(.*?)</span>', page, re.S)
        author = text(cred.group(1)) if cred else "unknown author"
    dims = re.search(r'class="fileInfo">\s*\(?.{0,20}?([\d,]+)\s*×\s*([\d,]+) pixels', page, re.S)
    w, h = (int(x.replace(",", "")) for x in dims.groups()) if dims else (0, 0)
    original = html.unescape(orig.group(1))
    if original.startswith("//"):
        original = "https:" + original
    return {"title": title, "author": author[:90], "license": short, "page": url, "original": original, "w": w, "h": h}


def sized(m: dict, width: int) -> str:
    """A standard-size thumbnail URL (originals are throttled much harder than thumbnails)."""
    u = m["original"].split("?")[0]
    steps = [x for x in (330, 500, 960, 1280, 1920) if x <= width and (not m["w"] or x < m["w"])]
    if not steps:
        return u
    name = u.rsplit("/", 1)[1]
    return u.replace("/wikipedia/commons/", "/wikipedia/commons/thumb/") + f"/{steps[-1]}px-{name}"


def cmd_search(key: str, query: str, n: int = 4) -> None:
    from PIL import Image, ImageDraw
    d = WORK / "cand" / key
    d.mkdir(parents=True, exist_ok=True)
    found = []
    for title in search(query):
        if len(found) >= n:
            break
        try:
            m = info(title)
            if not m or min(m["w"], m["h"]) < 600:
                continue
            im = Image.open(io.BytesIO(get(sized(m, 330)))).convert("RGB")
        except Exception as exc:  # noqa: BLE001 - one bad candidate must not stop the search
            print("skip", title, exc)
            continue
        im.save(d / f"{len(found)}.jpg")
        found.append(m)
    (d / "cand.json").write_text(json.dumps(found, ensure_ascii=False, indent=1))
    sheet = Image.new("RGB", (400 * max(1, n), 330), "black")
    draw = ImageDraw.Draw(sheet)
    for i, m in enumerate(found):
        im = Image.open(d / f"{i}.jpg")
        im.thumbnail((400, 300))
        sheet.paste(im, (400 * i, 0))
        draw.text((400 * i + 4, 306), f"{key} #{i} {m['title'][5:52]}", fill="yellow")
    sheet.save(d / "sheet.jpg")
    for i, m in enumerate(found):
        print(key, i, "|", m["title"], "|", m["license"], "|", m["author"][:40], f"| {m['w']}x{m['h']}")


def cmd_pick(key: str, title: str, fx: float = 0.5, fy: float = 0.5, fit: str = "cover") -> None:
    from PIL import Image
    cj = WORK / "cand" / key / "cand.json"
    cands = json.loads(cj.read_text()) if cj.exists() else []
    if title.isdigit():
        m = cands[int(title)]
    else:
        m = next((c for c in cands if c["title"] == title), None) or info(title)
    if not m:
        raise SystemExit(f"{title}: not a usable licence")
    (WORK / "img").mkdir(parents=True, exist_ok=True)
    big = WORK / "cand" / key / f"big-{cands.index(m) if m in cands else 'x'}.jpg"
    im = Image.open(big if big.exists() else io.BytesIO(get(sized(m, 1920)))).convert("RGB")
    im.thumbnail((2400, 2400))
    im.save(WORK / "img" / f"{key}.jpg", quality=90)
    idx = image_index()
    idx[key] = {k: m[k] for k in ("title", "author", "license", "page")} | {"focus": [fx, fy], "fit": fit}
    INDEX.write_text(json.dumps(idx, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "search":
        cmd_search(a[1], a[2], int(a[3]) if len(a) > 3 else 4)
    else:
        cmd_pick(a[1], a[2], *[float(x) for x in a[3:5]], *a[5:6])
