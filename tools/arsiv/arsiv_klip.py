#!/usr/bin/env python3
"""Internet Archive'dan gerçek dönem filmi: ara → kareye bak → kes (ücretsiz, anahtarsız; yalnız stdlib + ffmpeg).

  arsiv_klip.py search <çıktı> --sorgu "telephone operator" [--yil 1920-1960] [--plan episodes/ep028/clips.json --anahtar hook]
  arsiv_klip.py frames <çıktı> "AboutBan1935@280-340"          # bir bölümün sık kareleri
  arsiv_klip.py fetch  <çıktı> "AboutBan1935@300+8" [...]      # sessiz H.264 klip + meta.json künyesi

Yalnız üç güvenilir koleksiyon aranır ve lisans ayrıca denetlenir. Arşivin geri kalanında "public domain" etiketini
yükleyen kişi yazar: 1982 yapımı ticari filmler bile öyle işaretli, bu yüzden etikete tek başına güvenilmez.
ABD Ulusal Arşivi filmlerinde (FedFlix) CC0 etiketi de yanıltabilir: kullanım hakkı arşivin kendi kataloğundan sorulur.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

KAYNAK = {"prelinger": "Prelinger Archives", "FedFlix": "U.S. National Archives (FedFlix)", "nasa": "NASA"}
SERBEST = re.compile(r"creativecommons\.org/(licenses/publicdomain|publicdomain/(zero|mark)/1\.0)/?$")
FONT = pathlib.Path(__file__).resolve().parents[2] / "assets/fonts/archivoblack/ArchivoBlack-Regular.ttf"
KIMLIK = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_son = 0.0


def getir(url: str, deneme: int = 4) -> bytes:
    """Saniyede en çok bir istek; 429/503'te Retry-After kadar (yoksa katlanarak) bekler."""
    global _son
    for i in range(deneme):
        time.sleep(max(0.0, _son + 1.0 - time.monotonic()))
        _son = time.monotonic()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "omnifacts-clips"}), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or i == deneme - 1:
                raise
            bekle = exc.headers.get("Retry-After", "")
            time.sleep(min(120, int(bekle) if bekle.isdigit() else 5 * 2 ** i))
        except urllib.error.URLError:
            if i == deneme - 1:
                raise
            time.sleep(5 * 2 ** i)
    raise RuntimeError("ulaşılamaz")


def liste(x: object) -> list[str]:
    return [str(q) for q in x] if isinstance(x, list) else [str(x)] if x else []


def kaynak(m: dict) -> str | None:
    """Kullanılabilir filmin koleksiyonu; güvenilir değilse ya da hakkı belirsizse None."""
    kol = next((k for k in KAYNAK if k in liste(m.get("collection"))), None)
    if kol and any(SERBEST.search(u.strip()) for u in liste(m.get("licenseurl"))):
        return kol
    if kol == "nasa" and not m.get("licenseurl") and (
            "public domain" in " ".join(liste(m.get("rights"))).lower()
            or any(c.upper().startswith("NASA") for c in liste(m.get("creator")))):
        return kol
    return None


def ulusal_arsiv(kimlik: str) -> str:
    """FedFlix filminin asıl kaydı (catalog.archives.gov). Yalnız "Unrestricted" kabul edilir; numarası yoksa film kullanılmaz."""
    m = re.match(r"(?:gov\.archives\.arc\.|ARC-)(\d+)", kimlik)
    if not m:
        raise SystemExit(f"HATA: {kimlik} ulusal arşiv numarası taşımıyor, hakkı doğrulanamaz")
    d = json.loads(getir(f"https://catalog.archives.gov/proxy/v3/records/search?naId_is={m.group(1)}"))
    vurus = d["body"]["hits"]["hits"]
    durum = (vurus[0]["_source"]["record"].get("useRestriction") or {}).get("status", "") if vurus else "kayıt yok"
    if durum != "Unrestricted":
        raise SystemExit(f"HATA: {kimlik} ulusal arşivde {durum or 'belirsiz'!r}; kullanılmaz")
    return f"NARA {m.group(1)}: Unrestricted"


def kelimeler(q: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", q.lower()) if len(w) > 2 and w not in ("the", "and", "for", "with")]


def puan(m: dict, kel: list[str]) -> tuple[int, int]:
    """(kaç ayrı kelime tuttu, ağırlık): başlıkta 5, konu etiketinde 3, açıklamada 1; çoğul eki fark etmez."""
    alan = [(5, m.get("title")), (3, m.get("subject")), (1, m.get("description"))]
    tut = [sum(p for p, a in alan if re.search(rf"\b{re.escape(w.rstrip('s'))}", " ".join(liste(a)).lower())) for w in kel]
    return sum(map(bool, tut)), sum(tut)


def ara(sorgu: str, yil: str = "", n: int = 4) -> list[dict]:
    kel = kelimeler(sorgu)
    if not kel:
        return []
    temel = f"mediatype:movies AND collection:({' OR '.join(KAYNAK)})"
    if yil:
        a, b = yil.split("-")
        temel += f" AND year:[{int(a)} TO {int(b)}]"
    bul: dict[str, dict] = {}
    for bag in (" AND ", " OR "):                       # önce bütün kelimeler, sonuç azsa herhangi biri
        q = bag.join(f"(title:{w} OR subject:{w} OR description:{w})" for w in kel)
        par = [("q", f"{temel} AND ({q})"), ("rows", "80"), ("output", "json"), ("sort[]", "downloads desc")]
        par += [("fl[]", f) for f in ("identifier", "title", "year", "subject", "description", "collection", "licenseurl", "rights", "creator")]
        for m in json.loads(getir("https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(par)))["response"]["docs"]:
            if kaynak(m):
                bul.setdefault(m["identifier"], m)
        if len(bul) >= n or len(kel) == 1:
            break
    return sorted(bul.values(), key=lambda m: puan(m, kel), reverse=True)[:n]


def video(dosyalar: list[dict]) -> dict:
    """En yüksek çözünürlüklü MP4; eşitlikte küçük dosya (sunucuyu yormaz)."""
    mp4 = [f for f in dosyalar if f["name"].lower().endswith(".mp4") and f.get("format") != "512Kb MPEG4"] or \
          [f for f in dosyalar if f["name"].lower().endswith(".mp4")]
    if not mp4:
        raise SystemExit("HATA: filmde MP4 yok")
    return min(mp4, key=lambda f: (-int(f.get("height") or 0), int(f.get("size") or 0)))


def yil_bul(m: dict) -> str:
    """"ca. 1949" ve "1949-05-02" → "1949"; yoksa boş."""
    y = re.search(r"\b(1[89]\d\d|20\d\d)\b", " ".join(liste(m.get("year")) + liste(m.get("date"))))
    return y.group(1) if y else ""


def film(kimlik: str) -> dict:
    if not KIMLIK.fullmatch(kimlik):
        raise SystemExit(f"HATA: geçersiz kimlik {kimlik!r}")
    d = json.loads(getir(f"https://archive.org/metadata/{kimlik}"))
    m = d.get("metadata") or {}
    kol = kaynak(m)
    if not kol:
        raise SystemExit(f"HATA: {kimlik} güvenilir koleksiyonda değil ya da hakkı belirsiz; kullanılmaz")
    hak = ulusal_arsiv(kimlik) if kol == "FedFlix" else ""
    v = video(d["files"])
    baslik, tarih = " ".join(liste(m.get("title"))), yil_bul(m)
    sayfa = f"https://archive.org/details/{kimlik}"
    lisans = hak or (liste(m.get("licenseurl")) or ["NASA media, public domain (no endorsement)"])[0]
    return {"id": kimlik, "url": sayfa, "title": baslik, "year": tarih, "collection": kol, "license": lisans,
            "duration": round(float(v.get("length") or 0), 1), "provider": "Internet Archive", "author": KAYNAK[kol],
            "attribution": f'"{baslik}"{f" ({tarih})" if tarih else ""}, {KAYNAK[kol]} via Internet Archive, {sayfa}',
            "file": v["name"], "file_md5": v.get("md5"), "size": f'{v.get("width")}x{v.get("height")}',
            "_kareler": [f["name"] for f in d["files"] if f.get("format") == "Thumbnail"]}


def adres(kimlik: str, dosya: str) -> str:
    return f"https://archive.org/download/{kimlik}/{urllib.parse.quote(dosya)}"


def acik(f: dict) -> dict:
    return {k: v for k, v in f.items() if not k.startswith("_")}


def ff(*k: str) -> None:
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *k], check=True, timeout=600)


def saat(sn: float) -> str:
    return f"{int(sn) // 60}\\:{int(sn) % 60:02d}"


YAZI = "drawtext=fontfile={font}:text='{metin}':x=6:y=6:fontsize=22:fontcolor=yellow:box=1:boxcolor=black@0.7:boxborderw=5"


def seyrek_kart(f: dict, hedef: pathlib.Path, n: int = 16) -> None:
    """Arşivin hazır önizleme karelerinden zaman yazılı temas kâğıdı (video indirilmez)."""
    kar = sorted((int(m.group(1)), ad) for ad in f["_kareler"] if (m := re.search(r"_(\d{6})\.jpg$", ad)))
    if not kar:
        raise RuntimeError("önizleme karesi yok")
    kar = [kar[round(i * (len(kar) - 1) / max(1, min(n, len(kar)) - 1))] for i in range(min(n, len(kar)))]
    gecici = hedef.with_suffix("")
    gecici.mkdir()
    for i, (sn, ad) in enumerate(kar):
        (gecici / "h.jpg").write_bytes(getir(adres(f["id"], ad)))
        ff("-i", str(gecici / "h.jpg"), "-vf", "scale=320:240:force_original_aspect_ratio=decrease,pad=320:240:(ow-iw)/2:(oh-ih)/2,"
           + YAZI.format(font=FONT, metin=saat(sn)), str(gecici / f"k{i:02d}.jpg"))
    ff("-framerate", "1", "-i", str(gecici / "k%02d.jpg"), "-vf", "tile=4x4:padding=4", "-frames:v", "1", "-q:v", "4", str(hedef))
    for x in gecici.iterdir():
        x.unlink()
    gecici.rmdir()


def sik_kart(f: dict, a: float, b: float, hedef: pathlib.Path) -> None:
    """[a, b] sn arasından 24 kare; tek bağlantıyla okunur."""
    metin = f"%{{pts\\:gmtime\\:{int(a)}\\:%M\\\\\\:%S}}"
    ff("-ss", str(a), "-t", str(b - a), "-i", adres(f["id"], f["file"]), "-an", "-vf",
       f"fps={24 / (b - a):.5f},scale=320:240:force_original_aspect_ratio=decrease,pad=320:240:(ow-iw)/2:(oh-ih)/2,"
       + YAZI.format(font=FONT, metin=metin) + ",tile=6x4:padding=4", "-frames:v", "1", "-q:v", "4", str(hedef))


def aralik(s: str, ayrac: str) -> tuple[str, float, float]:
    """'kimlik@300+8' → (kimlik, 300, 8); 'kimlik@60-120' → (kimlik, 60, 120)."""
    m = re.fullmatch(rf"({KIMLIK.pattern})@(\d+(?:\.\d+)?){re.escape(ayrac)}(\d+(?:\.\d+)?)", s)
    if not m:
        raise SystemExit(f"HATA: {s!r} biçimi yanlış (örnek: AboutBan1935@{'300+8' if ayrac == '+' else '60-120'})")
    return m.group(1), float(m.group(2)), float(m.group(3))


def kes(f: dict, a: float, sure: float, hedef: pathlib.Path) -> dict:
    """Sessiz (filmdeki müziğin hakkı ayrı olabilir), kırpılmamış, 1080 px yüksekliğe büyütülmüş klip."""
    if not 1 <= sure <= 60 or (f["duration"] and a + sure > f["duration"] + .5):
        raise SystemExit(f"HATA: {f['id']} {a}+{sure} aralığı geçersiz (film {f['duration']} sn, klip 1–60 sn)")
    ff("-ss", str(a), "-t", str(sure), "-i", adres(f["id"], f["file"]), "-an", "-vf",
       "yadif=deint=interlaced,scale=-2:1080:flags=lanczos,fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
       "-movflags", "+faststart", str(hedef))
    olc = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(hedef)],
                               capture_output=True, text=True, check=True).stdout)
    if abs(olc - sure) > .15:
        raise SystemExit(f"HATA: {hedef.name} {olc:.2f} sn çıktı, istenen {sure}")
    return acik(f) | {"start": a, "duration": round(olc, 2), "film_duration": f["duration"]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("mod", choices=("search", "frames", "fetch"))
    ap.add_argument("cikti", type=pathlib.Path)
    ap.add_argument("secim", nargs="*")
    ap.add_argument("--sorgu", default="", help="noktalı virgülle ayrılmış aramalar")
    ap.add_argument("--plan", help="clips.json")
    ap.add_argument("--anahtar", default="", help="yalnız bu clips.json anahtarları")
    ap.add_argument("--yil", default="")
    a = ap.parse_args()
    if a.yil and not re.fullmatch(r"\d{4}-\d{4}", a.yil):
        raise SystemExit("HATA: yıl biçimi 1920-1960")
    a.cikti.mkdir(parents=True, exist_ok=True)
    meta: dict[str, dict] = {}
    if a.mod == "search":
        plan = {f"q{i}": [q.strip()] for i, q in enumerate(a.sorgu.split(";")) if q.strip()}
        if not plan and a.plan:
            plan = json.loads(pathlib.Path(a.plan).read_text(encoding="utf-8"))["queries"]
            plan = {k: v for k, v in plan.items() if not a.anahtar.split() or k in a.anahtar.split()}
        gorulen: set[str] = set()
        for anahtar, sorgular in plan.items():
            for qi, q in enumerate(sorgular):
                yeni = [m["identifier"] for m in ara(q, a.yil) if m["identifier"] not in gorulen]
                gorulen.update(yeni)
                print(f"{anahtar}: {q!r} → {len(yeni)} yeni film", flush=True)
                for n, kimlik in enumerate(yeni):
                    ad = f"{anahtar}_{qi}_{n}_{kimlik[:60]}.jpg"
                    try:
                        f = film(kimlik)
                        seyrek_kart(f, a.cikti / ad)
                    except (SystemExit, Exception) as exc:      # bir film açılmazsa arama sürer
                        print("  atlandı", kimlik, exc)
                        continue
                    meta[ad] = acik(f) | {"query": q, "line": anahtar}
                    print("  ", f["year"], f["title"][:70], f["duration"], "sn", kimlik, flush=True)
        if not meta:
            raise SystemExit("HATA: uygun film bulunamadı")
    for i, s in enumerate(a.secim if a.mod != "search" else []):
        kimlik, x, y = aralik(s, "+" if a.mod == "fetch" else "-")
        f = film(kimlik)
        if a.mod == "fetch":
            ad = f"{kimlik}_{x:g}.mp4"
            meta[ad] = kes(f, x, y, a.cikti / ad)
        else:
            if not 2 <= y - x <= 300:
                raise SystemExit("HATA: kare aralığı 2–300 sn olmalı")
            ad = f"{i}_{kimlik}_{x:g}-{y:g}.jpg"
            sik_kart(f, x, y, a.cikti / ad)
            meta[ad] = acik(f)
        print(ad, "ok", flush=True)
    (a.cikti / "meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
