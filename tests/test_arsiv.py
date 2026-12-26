"""tools/arsiv: only trusted collections with a clear licence, clip syntax, and the ffmpeg steps on a local film."""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

YOL = Path(__file__).resolve().parent.parent / "tools" / "arsiv" / "arsiv_klip.py"
spec = importlib.util.spec_from_file_location("arsiv_klip", YOL)
assert spec and spec.loader
ak = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ak)

PD = "http://creativecommons.org/licenses/publicdomain/"


@pytest.mark.parametrize(("meta", "beklenen"), [
    ({"collection": "prelinger", "licenseurl": PD}, "prelinger"),
    ({"collection": ["FedFlix", "usgovfilms"], "licenseurl": "http://creativecommons.org/publicdomain/zero/1.0/"}, "FedFlix"),
    ({"collection": ["nasa"], "rights": "Public Domain"}, "nasa"),
    ({"collection": ["nasa"], "creator": "NASA/Johnson Space Center"}, "nasa"),
    ({"collection": ["nasa"], "creator": "Someone"}, None),
    ({"collection": "prelinger"}, None),                                       # hakkı yazılmamış
    ({"collection": "prelinger", "licenseurl": "http://creativecommons.org/licenses/by-nc/3.0/"}, None),
    ({"collection": ["nasa"], "creator": "NASA", "licenseurl": "http://creativecommons.org/licenses/by-nc/3.0/"}, None),
    ({"collection": "feature_films", "licenseurl": "http://creativecommons.org/publicdomain/mark/1.0/"}, None),  # yükleyenin etiketi
])
def test_kaynak(meta: dict, beklenen: str | None) -> None:
    assert ak.kaynak(meta) == beklenen


@pytest.mark.parametrize(("durum", "gecer"), [("Unrestricted", True), ("Restricted - Possibly", False), (None, False)])
def test_ulusal_arsiv(durum: str | None, gecer: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    kayit = {"useRestriction": {"status": durum}} if durum else {}
    monkeypatch.setattr(ak, "getir", lambda url: json.dumps({"body": {"hits": {"hits": [{"_source": {"record": kayit}}]}}}).encode())
    if gecer:
        assert ak.ulusal_arsiv("gov.archives.arc.39131") == "NARA 39131: Unrestricted"
    else:
        with pytest.raises(SystemExit):
            ak.ulusal_arsiv("gov.archives.arc.654133")
    with pytest.raises(SystemExit):
        ak.ulusal_arsiv("gov.ntis.ava12345")                                    # numarası yok, doğrulanamaz


def test_puan_once_farkli_kelime() -> None:
    kel = ak.kelimeler("The penguins and Antarctica")
    assert kel == ["penguins", "antarctica"]
    ikisi = {"title": "Penguin island", "subject": ["Antarctica"]}
    biri = {"title": "Antarctica", "subject": "antarctica", "description": "antarctica"}
    assert ak.puan(ikisi, kel) > ak.puan(biri, kel)


def test_video_en_buyuk_mp4() -> None:
    f = [{"name": "a.mpeg", "height": "480"}, {"name": "a_512kb.mp4", "format": "512Kb MPEG4", "height": "240"},
         {"name": "a.mp4", "format": "h.264", "height": "480", "size": "9"}, {"name": "b.mp4", "height": "480", "size": "5"}]
    assert ak.video(f)["name"] == "b.mp4"
    assert ak.video(f[:2])["name"] == "a_512kb.mp4"
    with pytest.raises(SystemExit):
        ak.video(f[:1])


def test_yil_bul() -> None:
    assert ak.yil_bul({"date": "ca. 1949"}) == "1949"
    assert ak.yil_bul({"year": "1935", "date": "1999"}) == "1935"
    assert ak.yil_bul({"date": ["1944-08-01"]}) == "1944"
    assert ak.yil_bul({}) == ""


def test_aralik() -> None:
    assert ak.aralik("gov.archives.arc.39131@12.5+8", "+") == ("gov.archives.arc.39131", 12.5, 8.0)
    assert ak.aralik("4080_Turkey-A@60-120", "-") == ("4080_Turkey-A", 60.0, 120.0)
    for kotu in ("AboutBan1935", "AboutBan1935@300-8", "../x@1+2", "a b@1+2"):
        with pytest.raises(SystemExit):
            ak.aralik(kotu, "+")


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg yok")
def test_kart_ve_klip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    kaynak = tmp_path / "film.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=640x480:r=30:d=12", "-f", "lavfi", "-i", "sine=d=12",
                    "-pix_fmt", "yuv420p", str(kaynak)], check=True)
    kare = tmp_path / "kare.jpg"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(kaynak), "-frames:v", "1", str(kare)], check=True)
    monkeypatch.setattr(ak, "adres", lambda kimlik, dosya: str(kaynak))
    monkeypatch.setattr(ak, "getir", lambda url: kare.read_bytes())
    f = {"id": "x", "file": "film.mp4", "duration": 12.0, "_kareler": [f"x.thumbs/x_{i:06d}.jpg" for i in (1, 4, 8)]}
    ak.seyrek_kart(f, tmp_path / "seyrek.jpg")
    ak.sik_kart(f, 2, 8, tmp_path / "sik.jpg")
    assert (tmp_path / "seyrek.jpg").stat().st_size > 1000 and (tmp_path / "sik.jpg").stat().st_size > 1000
    assert not (tmp_path / "seyrek").exists()
    m = ak.kes(f, 3, 4, tmp_path / "klip.mp4")
    assert m["duration"] == pytest.approx(4, abs=.15) and "_kareler" not in m
    akis = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height", "-of", "csv=p=0", str(tmp_path / "klip.mp4")],
                          capture_output=True, text=True, check=True).stdout.split()
    assert akis == ["video,1440,1080"]                                          # sessiz, 4:3 kırpılmadan
    with pytest.raises(SystemExit):
        ak.kes(f, 10, 8, tmp_path / "tasan.mp4")
