"""tools/hareket (motion-graphics Shorts): the example film builds a gap-free page; no npm, browser or voice needed."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

DIR = Path(__file__).resolve().parent.parent / "tools" / "hareket"
FILMS = sorted(p.stem for p in (DIR / "filmler").glob("*.py"))


def _load(path: Path) -> ModuleType:
    sys.path.insert(0, str(DIR))
    try:
        spec = importlib.util.spec_from_file_location(f"hareket_{path.stem}", path)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(str(DIR))


hareket = _load(DIR / "hareket.py")


def _timing(film: ModuleType) -> list[dict[str, object]]:
    """Fake narration, 0.3 s a word: every film must build whatever the voice's pace is."""
    t, out = 0.12, []
    for _, text in film.SATIR:
        words = [[w, round(t + i * 0.3, 3), round(t + i * 0.3 + 0.25, 3)] for i, w in enumerate(text.split())]
        out.append({"bas": t, "son": words[-1][2], "kelime": words})
        t = round(words[-1][2] + 0.28, 3)
    return out


@pytest.mark.parametrize("name", FILMS)
def test_film_page_is_valid(name: str) -> None:
    film = _load(DIR / "filmler" / f"{name}.py")
    js = (DIR / "filmler" / f"{name}.js").read_text(encoding="utf-8")
    html = hareket.sayfa(film, js, _timing(film), sesli=False)
    assert hareket.denetle(html) == []
    assert "@" not in "".join(p for p in ("@SON@", "@SAHNELER@", "@ALTYAZI@", "@SES@", "@C@", "@JS@") if p in html)
    assert sum(len(t.split()) for _, t in film.SATIR) <= 110


def test_example_with_recorded_timing() -> None:
    film = _load(DIR / "filmler" / "ekmek.py")
    timing = json.loads((DIR / "ornek" / "ekmek_zaman.json").read_text(encoding="utf-8"))
    assert [" ".join(k[0] for k in z["kelime"]) for z in timing] == [t for _, t in film.SATIR]
    assert hareket.denetle(hareket.sayfa(film, "", timing)) == []


def test_checker_finds_gaps_and_missing_ids() -> None:
    film = _load(DIR / "filmler" / "ekmek.py")
    html = hareket.sayfa(film, 'ft("#yokboyle",{},{},0);', _timing(film))
    assert hareket.denetle(html) == ["JS'te geçen #yokboyle sayfada yok"]
    twice = hareket.denetle(hareket.sayfa(film, "", _timing(film)).replace("<script>const C=", '<i id="damga"></i><script>const C=', 1))
    assert twice == ["#damga kimliği 2 kez kullanılmış (JS hepsini birden oynatır)"]
    assert any(e.startswith("s2 → s3") for e in hareket.denetle(html.replace('id="s2" class="clip sahne" data-start="', 'id="s2" class="clip sahne" data-start="0')
                                                                 .replace('<div id="s3" class="clip sahne" data-start="', '<div id="s3" class="clip sahne" data-start="9')))


def test_captions_and_word_split() -> None:
    timing = [{"son": 1.0, "kelime": [["Title", 0, 1]]},
              {"son": 5.0, "kelime": [[w, 1 + i / 2, 1.4 + i / 2] for i, w in enumerate("a very long line, then a shorter one".split())]}]
    caps = hareket.altyazi(timing, 9.0)
    assert [" ".join(k[0] for k in u) for _, _, u in caps] == ["a very long line,", "then a shorter one"]
    assert all(a[1] <= b[0] for a, b in zip(caps, caps[1:]))
    assert [k[0] for k in hareket.kelimeler("one two three", [[0, 1, "one two"], [1, 2, "three"]])] == ["one", "two", "three"]
    assert hareket.kelimeler("one two", [[0, 2, "different count of words"]])[-1][2] == 2


def test_effects_track_length() -> None:
    pytest.importorskip("numpy")
    efekt = _load(DIR / "efekt.py")
    assert len(efekt.iz([("gum", 0.1, 1.0), ("zil", 1.9, 0.3, {"f": 900})], 2.0)) == 2 * efekt.SR


def test_ready_music_replaces_generated_bed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """--muzik FILE: the given piece is mixed in and the synthetic pad is never made."""
    np = pytest.importorskip("numpy")
    from omnifacts import music

    monkeypatch.syspath_prepend(str(DIR))
    film = ModuleType("film")
    film.efektler = lambda C: [("tik", 0.5, 0.2)]
    (tmp_path / "assets").mkdir()
    t = np.arange(48000 * 2) / 48000
    hareket._wav(tmp_path / "anlatim.wav", 0.5 * np.sin(2 * np.pi * 220 * t), 48000)
    piece = tmp_path / "parca.wav"
    hareket._wav(piece, 0.3 * np.sin(2 * np.pi * 330 * t), 48000)
    used = []
    real = music.mix_music
    monkeypatch.setattr(music, "make_ambient", lambda *a, **k: pytest.fail("synthetic bed made"))
    monkeypatch.setattr(music, "mix_music", lambda v, m, o, **k: used.append(m) or real(v, m, o, **k))
    hareket.karistir(film, {}, tmp_path, 2.0, piece)
    assert used == [piece]
    assert (tmp_path / "assets" / "ses.wav").stat().st_size > 48000 * 2
