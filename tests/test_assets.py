"""Image search, licence filter and cache - all offline (fake HTTP)."""

from __future__ import annotations

import dataclasses
import hashlib
import io
import json
import urllib.parse
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from omnifacts import assets
from omnifacts.assets import (
    ImageAsset,
    nasa_rights_check,
    normalize_license,
    search_queries,
    segment_queries,
    subject_scores,
    wikimedia_license_check,
)
from omnifacts.episode import Episode, load_episode

from conftest import EP001_DIR, EP002_DIR

REAL_TAXON_NAMES = assets.taxon_names

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "assets"


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def jpeg_bytes(width: int = 1920, height: int = 1080, color: tuple[int, int, int] = (20, 90, 140)
               ) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, "JPEG", quality=60)
    return buf.getvalue()


class FakeHTTP:
    """Routes URLs to canned responses and records every request."""

    def __init__(self, routes: dict[str, bytes | Callable[[str], bytes]]) -> None:
        self.routes = routes
        self.calls: list[str] = []

    def __call__(self, url: str, *, max_bytes: int = 0) -> bytes:
        self.calls.append(url)
        for prefix, response in self.routes.items():
            if prefix in url:
                return response(url) if callable(response) else response
        raise assets.NetworkError(f"HTTP 404 for {url}")


def _query(url: str) -> dict[str, str]:
    return {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}


@pytest.fixture
def episode(episode_dict: dict[str, Any], write_episode: Callable[[Any], Path]) -> Episode:
    episode_dict["topic"] = "10 Amazing Ocean Facts"
    for item in episode_dict["items"]:
        item["headline"]["en"] = "The Biggest Whale Ever" if item["rank"] == 10 else \
            f"Greenland Shark Fact {item['rank']}"
    return load_episode(write_episode(episode_dict))


@pytest.fixture(autouse=True)
def _fresh_network_state(monkeypatch: pytest.MonkeyPatch) -> None:
    """No rate-limit pauses, taxon lookups or contact from other tests/the shell."""
    monkeypatch.setattr(assets, "_blocked_until", {})
    monkeypatch.setattr(assets, "_taxon_cache", {})
    monkeypatch.setattr(assets, "taxon_names", lambda name: ())  # no Wikidata in tests
    monkeypatch.delenv("OMNIFACTS_CONTACT", raising=False)


@pytest.fixture
def no_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(assets.time, "sleep", lambda s: None)


# --- licence filter: Wikimedia ------------------------------------------------------


@pytest.mark.parametrize(
    ("short", "expected"),
    [
        ("Public domain", "Public Domain"),
        ("PD-USGov-NOAA", "Public Domain"),
        ("CC0", "CC0"),
        ("CC BY 4.0", "CC BY 4.0"),
        ("CC BY-SA 3.0", "CC BY-SA 3.0"),
        ("CC BY-SA 2.0 de", "CC BY-SA 2.0 DE"),
        ("cc by 2.0", "CC BY 2.0"),
    ],
)
def test_wikimedia_allowed_licenses(short: str, expected: str) -> None:
    assert normalize_license(short) == expected
    lic, reason = wikimedia_license_check({"LicenseShortName": {"value": short}})
    assert lic == expected and reason == ""


@pytest.mark.parametrize(
    "short",
    ["CC BY-NC 4.0", "CC BY-NC-SA 2.0", "CC BY-ND 3.0", "GFDL", "Attribution", "Fair use",
     "Copyrighted free use", "FAL", "All rights reserved"],
)
def test_wikimedia_rejected_licenses(short: str) -> None:
    assert normalize_license(short) is None
    lic, reason = wikimedia_license_check({"LicenseShortName": {"value": short}})
    assert lic is None and reason.startswith("license not allowed")


def test_wikimedia_missing_license_or_trademark() -> None:
    assert wikimedia_license_check({}) == (None, "no LicenseShortName")
    assert wikimedia_license_check({"LicenseShortName": {"value": " "}})[0] is None
    lic, reason = wikimedia_license_check({
        "LicenseShortName": {"value": "Public domain"},
        "Restrictions": {"value": "trademarked"},
    })
    assert lic is None and "trademark" in reason


# --- licence filter: NASA --------------------------------------------------------------


@pytest.mark.parametrize(
    "data",
    [
        {"description": "Earth from the ISS.", "photographer": "Jane Astronaut"},
        {"description": "Image credit: NASA/JPL-Caltech"},
        {"description": "Ocean color. <b>Follow us on <a href='http://x.org'>Twitter</a></b>",
         "secondary_creator": "NASA/GSFC"},
        {"description": "Vent plume.", "secondary_creator": "NOAA"},
    ],
)
def test_nasa_public_domain_accepted(data: dict[str, str]) -> None:
    assert nasa_rights_check(data) == ""


@pytest.mark.parametrize(
    ("data", "fragment"),
    [
        ({"description": "A reef. © 2019 Jane Diver"}, "©"),
        ({"description": "Copyright Ocean Photos Inc."}, "Copyright"),
        ({"description": "Image courtesy of Some Museum."}, "courtesy of"),
        ({"description": "Launch. Credit: SpaceX"}, "SpaceX"),
        ({"description": "Plume.", "secondary_creator": "NOAA/C. German (WHOI)"}, "WHOI"),
        ({"description": "Mars.", "secondary_creator": "ESA/DLR/FU Berlin"}, "DLR"),
        ({"description": "Asteroid. Credit: JAXA, University of Tokyo"}, "JAXA"),
        ({"description": "ISS arm.", "secondary_creator": "NASA/CSA"}, "CSA"),
        ({"description": "Nebula.", "secondary_creator": "NASA, University of Arizona"},
         "University"),
    ],
)
def test_nasa_third_party_rejected(data: dict[str, str], fragment: str) -> None:
    reason = nasa_rights_check(data)
    assert reason and fragment.lower() in reason.lower()


# --- partner credits: ESA / STScI ... -> CC BY 4.0; JAXA, universities -> rejected ---------


@pytest.mark.parametrize(
    ("credit", "description", "expected"),
    [
        ("NASA/JPL-Caltech", "", ("", "")),
        ("NASA/Johns Hopkins University Applied Physics Laboratory/Southwest Research Institute",
         "", ("", "")),
        ("NASA Earth Observatory images by Joshua Stevens", "", ("", "")),
        ("NASA, ESA, S. Beckwith (STScI) and the HUDF Team", "", ("CC BY 4.0", "ESA, STScI")),
        ("NASA", "Taken by the NASA/ESA Hubble Space Telescope", ("CC BY 4.0", "ESA")),
        ("ESO/L. Calçada", "", ("CC BY 4.0", "ESO")),
        ("NASA and The Hubble Heritage Team (STScI/AURA)", "",
         ("CC BY 4.0", "STScI, AURA, Hubble Heritage")),
        ("NASA, Space Telescope Science Institute", "", ("CC BY 4.0", "STScI")),
    ],
)
def test_partner_credit_allowed(credit: str, description: str,
                                expected: tuple[str, str]) -> None:
    from omnifacts.assets import partner_credit
    status, detail = partner_credit(credit, description)
    assert status == expected[0]
    assert set(detail.split(", ")) == set(expected[1].split(", "))


@pytest.mark.parametrize(
    ("credit", "description", "fragment"),
    [
        ("JAXA", "", "JAXA"),
        ("NASA", "Image from the Canadian Space Agency archive", "Canadian Space Agency"),
        ("NASA/CSA", "", "CSA"),
        ("NASA, ESA, P. Simon (University of Bonn)", "", "Universit"),
        ("Max Planck Institute for Astronomy", "", "Institut"),
    ],
)
def test_partner_credit_rejected(credit: str, description: str, fragment: str) -> None:
    from omnifacts.assets import partner_credit
    status, reason = partner_credit(credit, description)
    assert status == "reject" and fragment in reason


def test_nasa_license_partner_cc_by() -> None:
    from omnifacts.assets import nasa_license
    data = {"description": "Galaxies. Credit: NASA, ESA, and the Hubble Heritage Team (STScI)",
            "center": "GSFC", "secondary_creator": "NASA/ESA"}
    assert nasa_rights_check(data) == ""
    lic, author = nasa_license(data)
    assert lic == "CC BY 4.0"
    assert author.startswith("NASA/ESA") and "STScI" in author and "Hubble Heritage" in author
    plain = {"description": "Earth from orbit.", "center": "JSC"}
    assert nasa_license(plain) == ("Public Domain", "NASA JSC")


def _commons_page(lic: str, artist: str, description: str = "") -> dict[str, Any]:
    return {"title": "File:Deep_field.jpg", "index": 1, "imageinfo": [{
        "width": 2400, "height": 1600, "mime": "image/jpeg",
        "thumburl": "https://upload.wikimedia.org/x/1920px-Deep_field.jpg",
        "descriptionurl": "https://commons.wikimedia.org/wiki/File:Deep_field.jpg",
        "extmetadata": {"LicenseShortName": {"value": lic}, "Artist": {"value": artist},
                        "ImageDescription": {"value": description}}}]}


@pytest.mark.parametrize(
    ("lic", "artist", "description", "expected_lic", "expected_author"),
    [
        ("Public domain", "NASA, ESA, S. Beckwith (STScI) and the HUDF Team", "",
         "CC BY 4.0", "NASA, ESA, S. Beckwith (STScI) and the HUDF Team"),
        ("Public domain", "NASA", "A NASA/ESA Hubble view", "CC BY 4.0", "NASA, ESA"),
        ("Public domain", "NASA/JPL-Caltech", "", "Public Domain", "NASA/JPL-Caltech"),
        ("CC BY-SA 3.0", "ESO", "", "CC BY-SA 3.0", "ESO"),  # explicit licence kept
        ("CC0", "Jane Doe, University of X", "", "CC0", "Jane Doe, University of X"),
    ],
)
def test_commons_public_domain_with_partner(lic: str, artist: str, description: str,
                                            expected_lic: str, expected_author: str) -> None:
    run = assets._Run("intro")
    cands = list(assets._commons_candidates({"query": {"pages": [
        _commons_page(lic, artist, description)]}}, run, landscape=True))
    assert len(cands) == 1 and run.rejected == []
    assert (cands[0].license, cands[0].author) == (expected_lic, expected_author)


@pytest.mark.parametrize("artist", ["JAXA/ISAS", "NASA, ESA, P. Simon (University of Bonn)"])
def test_commons_public_domain_with_unknown_partner_rejected(artist: str) -> None:
    run = assets._Run("intro")
    cands = list(assets._commons_candidates({"query": {"pages": [
        _commons_page("Public domain", artist)]}}, run, landscape=True))
    assert cands == []
    assert run.rejected[0].reason.startswith("labelled public domain, but")


def test_credit_line_for_partner_images(tmp_path: Path) -> None:
    nasa_cc = ImageAsset(tmp_path, "t", "NASA, ESA, STScI", "CC BY 4.0", "u", "nasa")
    assert nasa_cc.credit_line == "Image: NASA, ESA, STScI / CC BY 4.0"


# --- queries ------------------------------------------------------------------------------


def test_search_queries() -> None:
    assert search_queries("The Ocean Holds 97% of Earth's Water") == [
        "ocean earth water", "ocean earth", "earth water", "ocean"]
    assert search_queries("Shark") == ["shark"]


def test_subjects_from_narration() -> None:
    text = ("The blue whale isn't just the largest animal alive today. It's bigger than any "
            "dinosaur. Blue whales can grow up to about 33 meters.")
    assert subject_scores(text, "The Biggest Animal That Ever Lived")[0][1] == "blue whale"
    text = "In the icy waters of the Arctic lives the Greenland shark. It lives 250 years."
    assert segment_queries("A Shark That Lives for Centuries", text)[0] == '"greenland shark"'


def test_segment_queries_only_specific() -> None:
    queries = segment_queries("Below 1,000 Meters, It's Pitch Black", "", "Ocean Facts")
    assert queries == ["below meters pitch black"]  # no pairs, no topic word


# --- relevance score and people filter ------------------------------------------------------


def test_relevance_score() -> None:
    from omnifacts.assets import relevance_score
    assert relevance_score("blue whale", "Blow of a blue whale in the Arctic sea") >= 1.0
    assert relevance_score("blue whale", "Bluewhale877") >= 0.5  # squashed file names
    assert relevance_score("blue whale", "Bloom in the Ross Sea") == 0.0
    # categories count fully; the description only half and never on its own
    assert relevance_score("hydrothermal vent", "Black smoker",
                           "A hydrothermal vent on the seafloor") < assets.MIN_RELEVANCE
    assert relevance_score("hydrothermal vent", "Hydrothermal chimney",
                           "A hydrothermal vent on the seafloor") >= assets.MIN_RELEVANCE
    assert relevance_score("hydrothermal vent", "Black smoker", "",
                           ["Hydrothermal vents"]) == 1.0
    # half of the keywords is the threshold
    assert relevance_score("venus surface magellan", "Venus seen by Magellan") >= 0.5
    assert relevance_score("venus surface magellan", "Venus at dusk") < 0.5
    # dioramas, museum pieces, logos: lower score
    real = relevance_score("greenland shark", "Greenland shark swimming")
    diorama = relevance_score("greenland shark", "Greenland shark diorama")
    assert diorama < real and diorama == pytest.approx(real * assets.LOW_VALUE_FACTOR)
    assert relevance_score("mid-ocean ridge", "Mid-Atlantic ridge map") < 1.0
    assert relevance_score("mid-ocean ridge", "The mid-ocean ridge from above") >= 1.0
    # quoted names must appear as a phrase
    assert relevance_score('"challenger deep"', "Dodge Challenger in Deep Water Blue") == 0.0
    assert relevance_score('"challenger deep"', "Bathymetry near the Challenger Deep") >= 1.0
    assert relevance_score('"blue whale"', "Bluewhale877") >= 1.0
    # a long description full of words is not enough on its own
    assert relevance_score("pitch black ocean", "Testing solar arrays",
                           "in a pitch black room, far from any ocean") < assets.MIN_RELEVANCE


@pytest.mark.parametrize(
    ("title", "description", "categories"),
    [
        ("Photo of Dr. Dawn Wright with Snoopy at Challenger Deep", "", ()),
        ("Dr Dawn Wright and CDR Victor Vescovo", "", ()),
        ("Diver with Snoopy", "", ()),
        ("Official portrait", "", ()),
        ("Deep sea", "A scientist poses next to the sub.", ()),
        ("Deep sea", "Selfie taken in the submersible", ()),
        ("Expedition 38 crew", "", ()),
        ("Astronaut Jane Doe Smith in training", "", ()),
        ("Beach", "", ("People on beaches", "Florida")),
        ("Sub", "", ("Photographs of people",)),
        ("Sub", "", ("Wright, Dawn", "Oceanography")),
        ("Two women on a boat", "", ()),
        ("DART command team at Johns Hopkins APL", "", ()),
        ("Engineers inspect the heat shield", "", ()),
        ("STS-125 Orbital Debris", "Members of the Orbital Debris Program Office record "
         "images of impact craters.", ()),
        ("Mars sample", "Technicians at JPL prepare the sample tubes.", ()),
        ("Neutron star Interior Composition Explorer (NICER)",
         "NICER Optics Lead Takashi Okajima installs one of NICER's X-ray concentrators.", ()),
    ],
)
def test_people_filter_rejects(title: str, description: str,
                               categories: tuple[str, ...]) -> None:
    from omnifacts.assets import people_check
    assert people_check(title, description, categories).startswith("shows people")


@pytest.mark.parametrize(
    ("title", "description", "categories"),
    [
        ("Earth Observations taken by Expedition 38 crewmember", "", ()),
        ("Blow of a blue whale in the Arctic sea", "", ("Balaenoptera musculus",)),
        ("Hubble deep field", "Galaxies with many shapes", ("Hubble images",)),
        ("Venus surface", "Home to no people at all", ()),  # weak hint in description only
        ("NICER", "A photo taken at NASA's Goddard Space Flight Center shows the plate.", ()),
    ],
)
def test_people_filter_accepts(title: str, description: str,
                               categories: tuple[str, ...]) -> None:
    from omnifacts.assets import people_check
    assert people_check(title, description, categories) == ""


def test_rank_candidates_threshold_and_order() -> None:
    def cand(title: str, provider: str = "wikimedia") -> assets.Candidate:
        return assets.Candidate(f"https://x/{title}", title, "A", "CC0", f"https://p/{title}",
                                provider)  # type: ignore[arg-type]

    run = assets._Run("item01")
    ranked = assets.rank_candidates(
        [cand("Venus at dusk", "nasa"), cand("Venus surface by Magellan", "nasa"),
         cand("Magellan radar map of Venus surface"), cand("Portrait of a Venus researcher"),
         cand("Venus surface diorama")],
        "venus surface magellan", run)
    assert [c.title for c in ranked] == ["Venus surface by Magellan",
                                         "Magellan radar map of Venus surface"]
    assert [r.title for r in run.rejected] == ["Portrait of a Venus researcher"]
    assert assets.rank_candidates([cand("Venus at dusk")], "venus surface magellan",
                                  assets._Run("x")) == []


def test_no_relevant_candidate_means_no_image(
    episode: Episode, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_sleep: None
) -> None:
    # Every search returns the Commons fixture, but nothing in it is about a whale.
    http = _routes({}, {"whale": "commons_search.json"})
    monkeypatch.setattr(assets, "http_get", http)
    assert "item10" not in assets.fetch_images(episode, tmp_path)


def test_headline_queries_skip_single_words() -> None:
    queries = segment_queries("Mount Everest Would Vanish in the Deep")
    assert queries == ["mount everest deep"]
    assert segment_queries("The Biggest Animal That Ever Lived") == ["animal"]


# --- fetch_images end to end (fake HTTP) ---------------------------------------------------


def _routes(nasa: dict[str, str], commons: dict[str, str]) -> FakeHTTP:
    """``nasa``/``commons``: query text -> fixture file name (default: empty)."""

    def nasa_search(url: str) -> bytes:
        params = _query(url)
        if "nasa_id" in params:  # lookup by id: that record from the search fixture
            data = json.loads(_fixture("nasa_search.json"))
            data["collection"]["items"] = [
                it for it in data["collection"]["items"]
                if it["data"][0]["nasa_id"] == params["nasa_id"]]
            return json.dumps(data).encode()
        return _fixture(nasa.get(params.get("q", ""), "nasa_empty.json"))

    def commons_search(url: str) -> bytes:
        q = _query(url).get("gsrsearch", "").replace(" filetype:bitmap", "")
        return _fixture(commons.get(q, "commons_empty.json"))

    return FakeHTTP({
        "images-api.nasa.gov/search": nasa_search,
        "commons.wikimedia.org/w/api.php": commons_search,
        "images-assets.nasa.gov/image/": jpeg_bytes(3000, 2000),
        "upload.wikimedia.org/": jpeg_bytes(1920, 1280),
    })


def test_fetch_images_nasa_first_then_commons(
    episode: Episode, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_sleep: None
) -> None:
    http = _routes({"whale": "nasa_search.json"},
                   {"greenland shark": "commons_search.json"})
    monkeypatch.setattr(assets, "http_get", http)
    images = assets.fetch_images(episode, tmp_path)

    whale = images["item10"]
    assert whale.provider == "nasa" and whale.license == "Public Domain"
    assert whale.source_url == "https://images.nasa.gov/details/ok1"
    assert whale.author == "NASA / Jane Astronaut"
    assert whale.credit_line == "Image: NASA"
    with Image.open(whale.path) as im:
        assert im.width == assets.MAX_STORED_WIDTH  # 3000 px original was downscaled
    # the 1920 px "large" rendition was preferred over the 3000 px original
    assert any(u.endswith("ok1~large.jpg") for u in http.calls)

    shark = images["item09"]
    assert shark.provider == "wikimedia"
    assert shark.license == "CC BY-SA 4.0"
    assert shark.author == "Diver & Friend"
    assert shark.title == "Greenland shark swimming"
    assert shark.credit_line == "Image: Diver & Friend / CC BY-SA 4.0"
    # the same Commons file is not reused: the next shark item gets the PD one
    assert images["item08"].title == "Greenland shark pd"
    assert images["item08"].license == "Public Domain"
    # nothing left for the other shark items, and nothing for the intro ("ocean")
    assert "item07" not in images and "intro" not in images

    credits = json.loads((tmp_path / "images" / "credits.json").read_text(encoding="utf-8"))
    assert set(credits["images"]) == set(images)
    assert credits["images"]["item09"]["license"] == "CC BY-SA 4.0"
    reasons = {(r["key"], r["title"]): r["reason"] for r in credits["rejected"]}
    assert "©" in reasons[("item10", "Whale shark photo")]
    assert "courtesy of" in reasons[("item10", "Whale breaching")]
    assert "JAXA" in reasons[("item10", "Whale nebula")]
    assert "WHOI" in reasons[("item10", "Whale vent survey")]
    assert reasons[("item10", "Whale from orbit")].startswith("too small")
    assert reasons[("item10", "Whale tail")].startswith("not landscape")
    assert reasons[("item09", "Shark nc")] == "license not allowed: CC BY-NC 4.0"
    assert reasons[("item09", "Shark nolicense")] == "no LicenseShortName"
    assert reasons[("item09", "Shark gfdl")] == "license not allowed: GFDL"
    assert reasons[("item09", "Shark small")].startswith("too small")
    assert "attribution" in reasons[("item09", "Shark noauthor")]
    assert ("item09", "Shark map") not in reasons  # charts/maps are skipped, not "rejected"
    # people are rejected with a reason; dioramas / off-topic files just lose on score
    assert reasons[("item09", "Dr Dawn Wright with Snoopy shark dive")].startswith("shows people")
    assert reasons[("item09", "Shark tank visitors")].startswith("shows people")
    assert all("diorama" not in a.title and "reef" not in a.title.lower()
               for a in images.values())


def test_fetch_images_cache_and_offline(
    episode: Episode, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_sleep: None
) -> None:
    http = _routes({"whale": "nasa_search.json"}, {})
    monkeypatch.setattr(assets, "http_get", http)
    first = assets.fetch_images(episode, tmp_path)
    assert list(first) == ["item10"]

    def no_network(url: str, *, max_bytes: int = 0) -> bytes:
        raise AssertionError(f"unexpected request {url}")

    monkeypatch.setattr(assets, "http_get", no_network)
    again = assets.fetch_images(episode, tmp_path, offline=True)
    assert again == first
    credits = json.loads((tmp_path / "images" / "credits.json").read_text(encoding="utf-8"))
    assert any(r["key"] == "item10" for r in credits["rejected"])  # kept from the cache

    # A deleted image file invalidates its cache entry; offline -> simply missing.
    first["item10"].path.unlink()
    assert assets.fetch_images(episode, tmp_path, offline=True) == {}


def test_fetch_images_offline_without_cache(episode: Episode, tmp_path: Path,
                                            monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(assets, "http_get", FakeHTTP({}))
    assert assets.fetch_images(episode, tmp_path, offline=True) == {}
    assert assets.http_get.calls == []  # type: ignore[attr-defined]
    assert (tmp_path / "images" / "credits.json").is_file()


def test_network_errors_are_not_rejections(
    episode: Episode, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_sleep: None
) -> None:
    monkeypatch.setattr(assets, "http_get", FakeHTTP({}))  # every request fails
    assert assets.fetch_images(episode, tmp_path) == {}
    credits = json.loads((tmp_path / "images" / "credits.json").read_text(encoding="utf-8"))
    assert credits["rejected"] == []
    assert credits["errors"] and "search failed" in credits["errors"][0]


def _with_image(episode: Episode, rank: int, image: str) -> Episode:
    items = tuple(dataclasses.replace(it, image=image) if it.rank == rank else it
                  for it in episode.items)
    return dataclasses.replace(episode, items=items)


def test_item_image_url_commons(episode: Episode, tmp_path: Path,
                                monkeypatch: pytest.MonkeyPatch, no_sleep: None) -> None:
    page = next(p for p in json.loads(_fixture("commons_search.json"))["query"]["pages"]
                if p["title"] == "File:Greenland_shark_pd.jpg")
    http = FakeHTTP({
        "commons.wikimedia.org/w/api.php": json.dumps({"query": {"pages": [page]}}).encode(),
        "upload.wikimedia.org/": jpeg_bytes(1920, 1280),
    })
    monkeypatch.setattr(assets, "http_get", http)
    ep = _with_image(episode, 5, "https://commons.wikimedia.org/wiki/File:Greenland_shark_pd.jpg")
    images = assets.fetch_images(ep, tmp_path)
    assert images["item05"].title == "Greenland shark pd"
    assert any(_query(u).get("titles") == "File:Greenland_shark_pd.jpg" for u in http.calls)


def test_item_image_url_nasa_and_query(episode: Episode, tmp_path: Path,
                                       monkeypatch: pytest.MonkeyPatch, no_sleep: None) -> None:
    http = _routes({"whale": "nasa_search.json"}, {})
    monkeypatch.setattr(assets, "http_get", http)
    ep = _with_image(episode, 4, "https://images.nasa.gov/details/ok1")
    ep = dataclasses.replace(ep, intro_image="whale")  # plain text: a search query
    images = assets.fetch_images(ep, tmp_path)
    assert images["item04"].provider == "nasa"
    assert any(_query(u).get("nasa_id") == "ok1" for u in http.calls)
    # the intro's "whale" search found ok1 first; the explicit URL may still reuse it
    assert images["intro"].source_url == images["item04"].source_url
    assert any(_query(u).get("q") == "whale" for u in http.calls)


def test_item_image_url_not_allowed_falls_back(episode: Episode, tmp_path: Path,
                                               monkeypatch: pytest.MonkeyPatch,
                                               no_sleep: None) -> None:
    monkeypatch.setattr(assets, "http_get", _routes({}, {}))
    ep = _with_image(episode, 5, "https://www.example.com/photo.jpg")
    assets.fetch_images(ep, tmp_path)
    credits = json.loads((tmp_path / "images" / "credits.json").read_text(encoding="utf-8"))
    assert any(r["key"] == "item05" and "not a NASA" in r["reason"]
               for r in credits["rejected"])


def test_image_asset_credit_line(tmp_path: Path) -> None:
    long_author = "A Very Long Photographer Name With Several Institutions Attached To It"
    asset = ImageAsset(tmp_path / "x.jpg", "t", long_author, "CC BY 4.0", "u", "wikimedia")
    assert asset.credit_line.endswith("… / CC BY 4.0")
    assert ImageAsset(tmp_path, "t", "NOAA", "Public Domain", "u", "noaa").credit_line == \
        "Image: NOAA"


@pytest.mark.network
def test_fetch_images_ep002_live(tmp_path: Path) -> None:
    """Real APIs: with author queries (ep002 has ``image`` on every item) at least
    8 of 10 items get a licence-checked image. (ep001 has no queries; its
    guessed searches deliberately leave doubtful items without an image.)"""
    episode = load_episode(EP002_DIR)
    images = assets.fetch_images(episode, tmp_path)
    items = [k for k in images if k.startswith("item")]
    assert len(items) >= 8, sorted(images)
    for asset in images.values():
        assert asset.license in ("Public Domain", "CC0") or asset.license.startswith("CC BY")
        with Image.open(asset.path) as im:
            assert im.width >= assets.MIN_WIDTH


def test_query_plan_thresholds() -> None:
    plan = assets._query_plan("venus surface magellan", ['"blue whale"', "pitch black"])
    assert plan[0] == ("venus surface magellan", "venus surface magellan", assets.MIN_RELEVANCE)
    assert ("blue whale", '"blue whale"', assets.MIN_AUTO_RELEVANCE) in plan
    assert ("pitch black", "pitch black", assets.MIN_AUTO_RELEVANCE) in plan
    # a guessed query needs every keyword in the title or categories
    run = assets._Run("x")
    erawan = assets.Candidate("u", "Erawan Waterfall 2nd floor has underwater trees", "A",
                              "CC0", "s", "wikimedia")
    assert assets.rank_candidates([erawan], "earth waterfall underwater", run,
                                  assets.MIN_AUTO_RELEVANCE) == []
    assert assets.rank_candidates([erawan], "earth waterfall underwater", run) == [erawan]


def test_keywords_close() -> None:
    title = "1012 - Erawan Waterfall 2nd floor has underwater trees"
    assert not assets.keywords_close("waterfall underwater", title)
    assert assets.keywords_close("waterfall underwater", "The underwater waterfall of Mauritius")
    assert assets.keywords_close("waterfall underwater", "x", ["Underwater waterfalls"])
    assert assets.keywords_close("shark", title)  # one keyword: nothing to check


def test_subjects_skip_negated_names() -> None:
    text = ("The longest mountain range on Earth isn't the Andes or the Himalayas. "
            "It's the mid-ocean ridge, which stretches around the globe.")
    names = [p for _, p in subject_scores(text, "The Longest Mountain Range Is Underwater")]
    assert "himalayas" not in names and "andes" not in names


@pytest.mark.parametrize(
    ("title", "skipped"),
    [("Red Giant convective zone hy", True), ("Solar system de", True),
     ("STS-125 crater depth measurements", True), ("Greenland shark map", True),
     ("Blow of a blue whale in the Arctic sea", False), ("Venus surface", False)],
)
def test_not_a_photo_titles(title: str, skipped: bool) -> None:
    assert bool(assets._NOT_A_PHOTO.search(title)) == skipped


WR140 = ("Comparing Sizes: the Sun and WR 140",
         "This illustration compares the size of the Sun with the stars in WR 140.")
SDO = ("NASA's SDO Sees Giant Filament on the Sun",
       "A giant filament stretches across the face of the Sun.")


@pytest.mark.parametrize(
    ("title", "description", "rejected"),
    [(*WR140, True), (*SDO, False),
     ("Infographic: Life Cycle of a Star", "", True),
     ("Earth vs. Mars", "", True),
     ("Pulsar in a supernova remnant", "Labeled image of the nebula's parts.", True),
     ("Exotic Exoplanet Artist Concept", "An artist's concept of a hot Jupiter.", False),
     ("Venus - 3-D Perspective View of Sapas Mons", "Magellan radar data.", False)],
)
def test_diagram_check(title: str, description: str, rejected: bool) -> None:
    reason = assets.diagram_check(title, description)
    assert bool(reason) == rejected
    if rejected:
        assert reason.startswith("diagram/infographic")


def _nasa_item(nasa_id: str, title: str, description: str) -> dict[str, Any]:
    return {"data": [{"media_type": "image", "nasa_id": nasa_id, "title": title,
                      "description": description, "center": "JPL",
                      "photographer": "NASA/JPL-Caltech"}],
            "links": [{"render": "image", "width": 1920, "height": 1080,
                       "href": f"https://images-assets.nasa.gov/image/{nasa_id}/x~large.jpg"}]}


def test_size_comparison_rejected_photo_kept() -> None:
    results = {"collection": {"items": [_nasa_item("PIA25431", *WR140),
                                        _nasa_item("GSFC_sdo", *SDO)]}}
    run = assets._Run("item02")
    cands = list(assets._nasa_candidates(results, run, landscape=True))
    assert [c.title for c in cands] == [SDO[0]]
    [rej] = run.rejected
    assert rej.title == WR140[0] and rej.key == "item02"
    assert rej.source_url == "https://images.nasa.gov/details/PIA25431"
    assert rej.reason == "diagram/infographic (title: 'Comparing')"

    # The relevance ranking applies the same rule (any searcher).
    def cand(title: str, description: str) -> assets.Candidate:
        return assets.Candidate(f"https://x/{title}", title, "NASA", "Public Domain",
                                f"https://p/{title}", "nasa", description=description)

    run = assets._Run("item02")
    ranked = assets.rank_candidates([cand(*WR140), cand(*SDO)], "sun", run)
    assert [c.title for c in ranked] == [SDO[0]]
    assert [(r.title, r.reason[:19]) for r in run.rejected] == [
        (WR140[0], "diagram/infographic")]


def test_cached_diagram_is_not_reused(tmp_path: Path) -> None:
    (tmp_path / "item02-3.jpg").write_bytes(b"x")
    entry = {"file": "item02-3.jpg", "title": WR140[0], "author": "NASA/JPL-Caltech",
             "license": "Public Domain", "source_url": "https://images.nasa.gov/details/PIA25431",
             "provider": "nasa"}
    assert assets._asset_from_cache(entry, tmp_path) is None
    assert assets._asset_from_cache({**entry, "title": SDO[0]}, tmp_path) is not None


# --- fetch_image_sets: several images per segment ------------------------------------------


def _distinct_jpeg(url: str) -> bytes:
    """A different picture per URL (identical pictures would be caught as duplicates)."""
    digest = hashlib.md5(url.encode()).digest()  # noqa: S324 - not security related
    img = Image.new("RGB", (1920, 1280), (digest[0], digest[1], digest[2]))
    x = 100 + digest[3] * 6
    img.paste((255, 255, 255), (x, 200, x + 300, 1000))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=60)
    return buf.getvalue()


def _set_routes(downloads: Callable[[str], bytes] = _distinct_jpeg) -> FakeHTTP:
    http = _routes({"whale": "nasa_search.json"}, {"greenland shark": "commons_search.json"})
    http.routes["images-assets.nasa.gov/image/"] = lambda u: _distinct_jpeg(u + "3000")
    http.routes["upload.wikimedia.org/"] = downloads
    return http


def test_fetch_image_sets_several_per_segment(
    episode: Episode, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_sleep: None
) -> None:
    monkeypatch.setattr(assets, "http_get", _set_routes())
    ep = _with_image(episode, 10, "whale")  # author query: NASA ok1
    sets = assets.fetch_image_sets(ep, tmp_path, per_segment=4)

    # every segment except the outro is reported, in narration order
    assert list(sets) == ["intro", *[f"item{r:02d}" for r in range(10, 0, -1)]]
    assert [a.source_url for a in sets["item10"]][:1] == ["https://images.nasa.gov/details/ok1"]
    # the guessed "greenland shark" query fills item09 with both usable Commons files,
    # best first; later shark items get nothing because no image may repeat
    assert [a.title for a in sets["item09"]] == ["Greenland shark swimming",
                                                 "Greenland shark pd"]
    assert all(sets[f"item{r:02d}"] == [] for r in range(8, 0, -1))
    sources = [a.source_url for v in sets.values() for a in v]
    assert len(sources) == len(set(sources))
    for v in sets.values():
        for a in v:
            assert a.path.parent == tmp_path / "images" / "sets" and a.path.is_file()
            assert a.license in ("Public Domain", "CC0") or a.license.startswith("CC BY")

    credits = json.loads((tmp_path / "images" / "sets" / "credits.json")
                         .read_text(encoding="utf-8"))
    assert [e["title"] for e in credits["images"]["item09"]["images"]] == \
        ["Greenland shark swimming", "Greenland shark pd"]
    reasons = {(r["key"], r["title"]): r["reason"] for r in credits["rejected"]}
    assert reasons[("item09", "Shark nc")] == "license not allowed: CC BY-NC 4.0"
    assert reasons[("item09", "Shark tank visitors")].startswith("shows people")


def test_fetch_image_sets_limit_cache_and_offline(
    episode: Episode, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_sleep: None
) -> None:
    monkeypatch.setattr(assets, "http_get", _set_routes())
    one = assets.fetch_image_sets(episode, tmp_path, per_segment=1)
    assert [len(one[k]) for k in ("item09", "item08")] == [1, 1]  # pd goes to the next item
    assert one["item08"][0].title == "Greenland shark pd"

    def offline_http(url: str, *, max_bytes: int = 0) -> bytes:
        raise AssertionError("no network expected")

    monkeypatch.setattr(assets, "http_get", offline_http)
    again = assets.fetch_image_sets(episode, tmp_path, per_segment=1, offline=True)
    assert again == one
    # a different per_segment is a different request: offline -> nothing cached for it
    assert all(v == [] for v in
               assets.fetch_image_sets(episode, tmp_path, per_segment=3, offline=True).values())


def test_fetch_image_sets_skip_images_drops_cached_picture(
    episode: Episode, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_sleep: None
) -> None:
    monkeypatch.setattr(assets, "http_get", _set_routes())
    before = assets.fetch_image_sets(episode, tmp_path, per_segment=4)
    ep = dataclasses.replace(episode, skip_images=("shark PD",))
    after = assets.fetch_image_sets(ep, tmp_path, per_segment=4, offline=True)
    assert "Greenland shark pd" in [a.title for a in before["item09"]]
    assert [a.title for a in after["item09"]] == ["Greenland shark swimming"]
    assert not before["item09"][1].path.exists()


def test_fetch_image_sets_skips_duplicate_pictures(
    episode: Episode, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_sleep: None
) -> None:
    same = jpeg_bytes(1920, 1280, (40, 120, 200))
    monkeypatch.setattr(assets, "http_get", _set_routes(lambda u: same))
    sets = assets.fetch_image_sets(episode, tmp_path)
    assert [a.title for a in sets["item09"]] == ["Greenland shark swimming"]
    credits = json.loads((tmp_path / "images" / "sets" / "credits.json")
                         .read_text(encoding="utf-8"))
    assert any(r["title"] == "Greenland shark pd" and r["reason"] == "duplicate of another image"
               for r in credits["rejected"])


def test_is_duplicate_needs_same_structure(tmp_path: Path) -> None:
    def sig(img: Image.Image) -> bytes:
        path = tmp_path / "x.png"
        img.save(path)
        return assets.image_signature(path)

    base = Image.radial_gradient("L").resize((640, 360)).convert("RGB")
    near = base.point(lambda v: min(255, v + 4))  # recompressed / slightly brighter copy
    other = Image.linear_gradient("L").resize((640, 360)).convert("RGB")
    dark = Image.new("RGB", (640, 360), (8, 8, 12))
    darker = Image.new("RGB", (640, 360), (3, 3, 5))
    assert assets.is_duplicate(sig(near), [sig(base)])
    assert not assets.is_duplicate(sig(other), [sig(base)])
    # two dark space photos are close in brightness but not the same picture
    noisy = Image.effect_noise((640, 360), 20).convert("RGB")
    assert not assets.is_duplicate(sig(noisy), [sig(dark)])
    assert assets.is_duplicate(sig(darker), [sig(dark)])  # flat frames: brightness decides


# --- pixel checks (synthetic pictures) ------------------------------------------------------


def _star_field(width: int = 1920, height: int = 1080, *, seed: int = 1, stars: int = 500,
                base: float = 6.0) -> Image.Image:
    """Black sky with sensor noise and blurred stars of varied brightness."""
    rng = np.random.default_rng(seed)
    sky = rng.normal(base, 3.0, (height, width))
    yy, xx = np.mgrid[-8:9, -8:9]
    for _ in range(stars):
        x, y = int(rng.integers(8, width - 9)), int(rng.integers(8, height - 9))
        sigma, peak = rng.uniform(0.7, 2.5), rng.uniform(80, 400)
        sky[y - 8:y + 9, x - 8:x + 9] += peak * np.exp(-(xx**2 + yy**2) / (2 * sigma**2))
    grey = np.clip(sky, 0, 255).astype(np.uint8)
    tint = np.stack([grey, grey, np.clip(grey * 1.1, 0, 255).astype(np.uint8)], axis=-1)
    return Image.fromarray(tint, "RGB")


def _cloudy(width: int, height: int, seed: int, level: float) -> np.ndarray:
    """Smooth nebula-like texture (no straight lines)."""
    rng = np.random.default_rng(seed)
    small = Image.fromarray(rng.uniform(0, 255, (height // 40 + 2, width // 40 + 2))
                            .astype(np.uint8))
    big = np.asarray(small.resize((width, height), Image.Resampling.BICUBIC), dtype=np.float64)
    return np.clip(big * level / 128 + rng.normal(0, 2, (height, width)), 0, 255)


def test_near_black_picture_rejected() -> None:
    rng = np.random.default_rng(3)
    grey = np.clip(rng.normal(9, 4, (1080, 1920)), 0, 255)
    grey[500:506, 700:1100] = 25  # a faint streak of debris
    img = Image.fromarray(grey.astype(np.uint8)).convert("RGB")
    assert assets.pixel_check(img).startswith("too dark (mean 9")


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_star_field_on_black_accepted(seed: int) -> None:
    img = _star_field(seed=seed)
    grey = np.asarray(img.convert("L"), dtype=np.float32)
    assert grey.mean() < assets.DARK_MEAN  # dark on average, but bright points
    assert assets.pixel_check(img) == ""


def test_dim_galaxy_accepted() -> None:
    sky = np.asarray(_star_field(seed=4, stars=150, base=14).convert("L"), dtype=np.float64)
    yy, xx = np.mgrid[0:1080, 0:1920]
    sky += 120 * np.exp(-(((xx - 960) / 260) ** 2 + ((yy - 540) / 70) ** 2))
    img = Image.fromarray(np.clip(sky, 0, 255).astype(np.uint8)).convert("RGB")
    assert assets.pixel_check(img) == ""


def test_two_panel_composite_rejected() -> None:
    left, right = _cloudy(958, 1080, 1, 60), _cloudy(958, 1080, 2, 90)
    grey = np.concatenate([left, np.full((1080, 4), 220.0), right], axis=1)
    img = Image.fromarray(grey.astype(np.uint8)).convert("RGB")
    reason = assets.pixel_check(img)
    assert reason.startswith("composite/panels (vertical divider at 49%")
    rotated = img.transpose(Image.Transpose.ROTATE_90).resize((1920, 1080))
    assert assets.pixel_check(rotated).startswith("composite/panels (horizontal")


def test_grid_with_white_gutters_rejected() -> None:
    grey = _cloudy(1920, 1080, 12, 50)
    for x in (636, 1276):
        grey[:, x:x + 9] = 254  # 9 px white gutters between three panels
    img = Image.fromarray(grey.astype(np.uint8)).convert("RGB")
    assert assets.pixel_check(img).startswith("composite/panels (vertical")


def test_horizon_and_frame_are_not_panels() -> None:
    top, bottom = _cloudy(1920, 500, 5, 30), _cloudy(1920, 580, 6, 160)
    grey = np.concatenate([top, bottom], axis=0)  # a sharp step edge, not a drawn line
    grey[:, :12] = 200  # a frame at the border is not a divider
    img = Image.fromarray(grey.astype(np.uint8)).convert("RGB")
    assert assets.panel_check(np.asarray(img.convert("L"), dtype=np.float32)) == ""
    assert assets.pixel_check(img) == ""


def test_red_marker_rings_rejected() -> None:
    img = _star_field(seed=7)
    draw = ImageDraw.Draw(img)
    for i, (x, y) in enumerate([(300, 200), (700, 650), (1100, 300), (1500, 800), (900, 900)]):
        r = 14 + 3 * i
        draw.ellipse((x - r, y - r, x + r, y + r), outline=(230, 20, 20), width=3)
    reason = assets.pixel_check(img)
    assert reason.startswith("marked up (") and "marker rings" in reason
    assert assets.pixel_check(_star_field(seed=7)) == ""  # the same field without rings


def test_box_outline_rejected() -> None:
    img = _star_field(seed=8)
    ImageDraw.Draw(img).rectangle((1400, 700, 1800, 1000), outline=(40, 220, 40), width=3)
    assert assets.marking_check(assets._analysis_image(img)).startswith("marked up (box")


def test_printed_label_rejected() -> None:
    img = _star_field(seed=9)
    font = ImageFont.load_default(size=44)
    ImageDraw.Draw(img).text((80, 960), "Hubble Space Telescope", font=font,
                             fill=(255, 255, 255))
    assert assets.pixel_check(img).startswith("text in picture")


def test_rows_of_identical_dots_are_not_text() -> None:
    img = Image.fromarray(_cloudy(1920, 1080, 11, 70).astype(np.uint8)).convert("RGB")
    draw = ImageDraw.Draw(img)
    for row in range(3):
        for col in range(12):  # a perforated plate: identical holes in rows
            x, y = 200 + col * 40, 300 + row * 60
            draw.ellipse((x, y, x + 18, y + 18), fill=(250, 250, 250))
    assert assets.text_check(np.asarray(img.convert("L"), dtype=np.float32)) == ""


def test_label_blobs() -> None:
    mask = np.zeros((6, 8), dtype=bool)
    mask[0, 0:3] = mask[1, 3] = True  # diagonal neighbour: one blob
    mask[4:6, 6:8] = True
    labels, blobs = assets.label_blobs(mask)
    assert [(b.x0, b.y0, b.w, b.h, b.count) for b in blobs] == [(0, 0, 4, 2, 4),
                                                                 (6, 4, 2, 2, 4)]
    assert set(np.unique(labels)) == {0, 1, 2}


def test_dark_download_rejected_with_reason(tmp_path: Path,
                                            monkeypatch: pytest.MonkeyPatch) -> None:
    dark = Image.fromarray(np.full((1080, 1920), 8, dtype=np.uint8)).convert("RGB")
    buf = io.BytesIO()
    dark.save(buf, "JPEG")
    monkeypatch.setattr(assets, "http_get", lambda url, **kw: buf.getvalue())
    cand = assets.Candidate("https://x/dark.jpg", "Debris at night", "NASA", "Public Domain",
                            "https://p/dark", "nasa")
    run = assets._Run("item10")
    assert assets._download([cand], run, tmp_path / "a.jpg") is None
    assert run.rejected[0].reason.startswith("too dark")
    assert not (tmp_path / "a.jpg").exists()
    assert "https://p/dark" in run.used_sources  # not downloaded again in a second round


# --- off-topic hardware, same titles, second round -------------------------------------------

NICER = ("Neutron star Interior Composition Explorer (NICER)",
         "X-ray concentrator optics for the NICER payload.")
MERGER = ("Neutron Stars Rip Each Other Apart to Form Black Hole",
          "This illustration shows the merger of two neutron stars.")


def test_hardware_title_scores_low_for_celestial_topic() -> None:
    from omnifacts.assets import relevance_score
    assert relevance_score("neutron star", *NICER) < assets.MIN_RELEVANCE
    assert relevance_score("neutron star", *MERGER) >= 1.0
    assert assets.hardware_check("neutron star", *NICER) == \
        "off-topic hardware (title: 'Explorer')"
    assert assets.hardware_check("neutron star", "Pulsar wind nebula",
                                 "Engineers built the Chandra X-ray Observatory.") == \
        "off-topic hardware (description: 'Engineers')"
    # the topic is the hardware itself, or not a celestial object: no penalty
    assert assets.hardware_check('"dart spacecraft"', "DART spacecraft at Vandenberg") == ""
    assert assets.hardware_check("spacesuit test chamber", "Artemis Lunar Spacesuit Testing") == ""
    # the JPL credit is no laboratory photo
    assert assets.hardware_check("venus surface", "Venus - 3D view of Maat Mons",
                                 "Produced at the JPL Multimission Image Processing Laboratory."
                                 ) == ""
    # a science caption naming the instrument is fine
    assert assets.hardware_check("neutron star", "Crab Nebula pulsar",
                                 "Chandra's instrument recorded X-rays.") == ""


def test_rank_candidates_records_hardware_rejection() -> None:
    def cand(title: str, description: str) -> assets.Candidate:
        return assets.Candidate(f"https://x/{title}", title, "NASA", "Public Domain",
                                f"https://p/{title}", "nasa", description=description)

    run = assets._Run("item06")
    ranked = assets.rank_candidates([cand(*NICER), cand(*MERGER)], "neutron star", run)
    assert [c.title for c in ranked] == [MERGER[0]]
    assert [(r.title, r.reason) for r in run.rejected] == [
        (NICER[0], "off-topic hardware (title: 'Explorer')")]


def test_title_key() -> None:
    assert assets.title_key(NICER[0]) == "neutron star interior composition explorer"
    assert assets.title_key("Artemis Lunar Spacesuit Testing") == \
        assets.title_key("Artemis  lunar spacesuit testing ")
    assert assets.title_key("(PIA123)") == "pia123"


def test_fallback_queries() -> None:
    url = "https://images.nasa.gov/details/iss074e0540224"
    first, deeper = assets.fallback_queries(url, "Space Junk Faster Than a Bullet")
    assert [q for q, _, _ in first] == ["space junk", "orbital debris", "space debris",
                                        "satellite collision", "debris impact",
                                        "hypervelocity impact", "micrometeoroid impact",
                                        "iss window impact", "whipple shield impact test",
                                        "debris field earth orbit"]
    assert all(intent == q and t == 1.0 for q, intent, t in first)
    assert deeper == [("space junk", "space junk", 1.0)]
    # a text request: the headline pair must share a word with it ("sugar cube" does not)
    assert assets.fallback_queries("neutron star", "A Sugar Cube That Weighs Like a Mountain") \
        == ([], [("neutron star", "neutron star", 1.0), ("neutron", "neutron star", 1.0)])
    assert assets.fallback_queries("", "Sun") == ([], [])


def _png_router(dark_ids: set[str]) -> Callable[..., bytes]:
    def http(url: str, *, max_bytes: int = 0) -> bytes:
        if "images-api.nasa.gov/search" in url:
            nasa_id = _query(url)["nasa_id"]
            item = _nasa_item(nasa_id, "Space debris seen from the ISS", "")
            return json.dumps({"collection": {"items": [item]}}).encode()
        seed = int(hashlib.md5(url.encode()).hexdigest()[:6], 16)  # noqa: S324
        img = (Image.new("RGB", (1920, 1080), (8, 8, 8))
               if any(d in url for d in dark_ids) else _star_field(seed=seed, stars=300))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=80)
        return buf.getvalue()
    return http


def test_second_round_fills_from_headline_one_per_title(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_sleep: None
) -> None:
    monkeypatch.setattr(assets, "http_get", _png_router({"debris1"}))
    searched: list[tuple[str, str]] = []

    def cand(i: int, title: str) -> assets.Candidate:
        return assets.Candidate(f"https://dl/{i}.jpg", title, "NASA", "Public Domain",
                                f"https://p/{i}", "nasa", 1920, 1080)

    def first(query: str, run: assets._Run) -> Iterator[assets.Candidate]:
        searched.append(("first", query))
        if query == "space junk":
            yield from [cand(1, "Space junk over Earth"), cand(2, "Space junk over Earth"),
                        cand(3, "Space junk cloud (model)")]

    def more(query: str, run: assets._Run) -> Iterator[assets.Candidate]:
        searched.append(("more", query))
        yield cand(4, "Space junk near the ISS")

    run = assets._Run("item10")
    found = assets.find_images(
        "https://images.nasa.gov/details/debris1", ["space junk faster bullet"], run,
        lambda i: tmp_path / f"item10-{i}.jpg", 4,
        anchor="Space Junk Faster Than a Bullet", headline="Space Junk Faster Than a Bullet",
        searchers=(first,), more_searchers=(more,))
    assert [a.title for a in found] == ["Space junk over Earth", "Space junk cloud (model)",
                                        "Space junk near the ISS"]
    related = [("first", q) for q in assets.RELATED_QUERIES["junk"]]
    assert searched == [("first", "space junk faster bullet"), ("first", "space junk"),
                        *related, ("more", "space junk")]
    reasons = {(r.source_url, r.reason[:12]) for r in run.rejected}
    assert ("https://images.nasa.gov/details/debris1", "too dark (me") in reasons
    assert ("https://p/2", "same title a") in reasons


def test_night_sky_over_tree_line_rejected() -> None:
    """item10 of ep002v4: a few faint stars in every cell, but hardly any bright pixels."""
    rng = np.random.default_rng(21)
    grey = np.clip(rng.normal(16, 6, (1080, 1920)), 0, 255)
    grey[800:] = np.clip(rng.normal(4, 2, (280, 1920)), 0, 255)  # tree silhouettes
    for i in range(4):
        for j in range(4):  # one small star (3 px > 100) per cell
            y, x = i * 200 + 60, j * 480 + 200
            grey[y, x:x + 3] = 140
    img = Image.fromarray(grey.astype(np.uint8)).convert("RGB")
    assert assets.dark_check(np.asarray(img.convert("L"), dtype=np.float32)).startswith(
        "too dark")


def _diagonal_composite() -> Image.Image:
    img = Image.fromarray(_cloudy(1920, 1080, 31, 60).astype(np.uint8)).convert("RGB")
    draw = ImageDraw.Draw(img)
    draw.polygon([(0, 1080), (1920, 700), (1920, 1080)], fill=(30, 60, 120))  # second panel
    draw.line([(0, 1080), (1920, 700)], fill=(245, 245, 245), width=5)
    draw.line([(700, 0), (1100, 860)], fill=(245, 245, 245), width=5)
    return img


def test_diagonal_panel_border_rejected() -> None:
    reason = assets.pixel_check(_diagonal_composite())
    assert reason.startswith("composite/panels (straight divider line at")


def test_single_scene_with_soft_diagonals_accepted() -> None:
    sky = np.asarray(_star_field(seed=33, stars=400).convert("L"), dtype=np.float64)
    yy, xx = np.mgrid[0:1080, 0:1920]
    # a tilted galaxy disc and a soft diagonal dust lane: not drawn lines
    sky += 140 * np.exp(-((((xx - 960) * 0.8 + (yy - 540) * 0.6) / 420) ** 2
                          + (((yy - 540) * 0.8 - (xx - 960) * 0.6) / 60) ** 2))
    sky -= 40 * np.exp(-((((yy - 540) * 0.8 - (xx - 960) * 0.6) / 12) ** 2))
    img = Image.fromarray(np.clip(sky, 0, 255).astype(np.uint8)).convert("RGB")
    assert assets.pixel_check(img) == ""
    # a faint shoreline-like tilted edge in a photo is no border either
    grey = _cloudy(1920, 1080, 34, 90)
    grey[(yy - 0.15 * xx) > 500] *= 0.7
    img = Image.fromarray(np.clip(grey, 0, 255).astype(np.uint8)).convert("RGB")
    assert assets.straight_line_check(np.asarray(img.convert("L"), dtype=np.float32)) == ""


@pytest.mark.parametrize(
    ("title", "description", "fragment"),
    [("National Aeronautics and Space Administration (NASA) Day of Remembrance at Arlington "
      "National Cemetery, Arlington, Virginia on January 25, 2024 - 9", "", "Remembrance"),
     ("Wreath laying at the Space Mirror", "", "Wreath"),
     ("Apollo 11 50th anniversary gala", "", "gala"),
     ("NASA Administrator visits Goddard", "", "visits"),
     ("jsc2024e000123", "An honor guard carries the flag.", "honor guard"),
     ("Comic-Con International (19595703131)", "", "Comic-Con")],
)
def test_events_rejected(title: str, description: str, fragment: str) -> None:
    reason = assets.people_check(title, description)
    assert reason.startswith("event/ceremony") and fragment in reason


@pytest.mark.parametrize(
    ("title", "description"),
    [("DART at Vandenberg AFB", "The DART spacecraft in the payload processing facility."),
     ("Binary Asteroid 2017 YE5 (Artist's Concept)", "Radar images of a binary asteroid."),
     ("Venus - 3-D Perspective View of Sapas Mons", "Produced at the JPL image laboratory.")],
)
def test_events_not_triggered(title: str, description: str) -> None:
    assert assets.event_check(title, description) == ""


def test_spacecraft_topic_keeps_spacecraft_images() -> None:
    from omnifacts.assets import relevance_score
    intent = "nasa crashed spacecraft asteroid"  # item03: the spacecraft is the subject
    for title in ("DART and MUBLCOM", "DART at Vandenberg AFB"):
        assert assets.hardware_check(intent, title) == ""
        assert assets.hardware_check('"dart spacecraft"', title) == ""
    assert relevance_score('"dart spacecraft"', "DART spacecraft at Vandenberg AFB") >= 1.0
    # ... while an asteroid topic alone still penalises a factory photo
    assert assets.hardware_check("binary asteroid", "OSIRIS-REx spacecraft assembly") != ""


# --- every stored picture is credited; Wikimedia 429 back-off --------------------------------


def _credited_files(tmp_path: Path) -> tuple[set[str], set[str], dict[str, Any]]:
    sets_dir = tmp_path / "images" / "sets"
    credits = json.loads((sets_dir / "credits.json").read_text(encoding="utf-8"))
    credited = {e["file"] for v in credits["images"].values() for e in v["images"]}
    on_disk = {p.name for p in sets_dir.glob("*.jpg")}
    return credited, on_disk, credits


def test_images_credited_after_network_error_and_retried(
    episode: Episode, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_sleep: None
) -> None:
    stray = tmp_path / "images" / "sets" / "item05-3.jpg"  # left over, no credit
    stray.parent.mkdir(parents=True)
    stray.write_bytes(jpeg_bytes())
    commons_downloads: list[str] = []

    def flaky(url: str) -> bytes:  # the second Commons download hits HTTP 429
        commons_downloads.append(url)
        if len(commons_downloads) == 2:
            raise assets.NetworkError(f"HTTP 429 for {url}: Retry-After 600 s")
        return _distinct_jpeg(url)

    monkeypatch.setattr(assets, "http_get", _set_routes(flaky))
    sets = assets.fetch_image_sets(episode, tmp_path, per_segment=4)
    credited, on_disk, credits = _credited_files(tmp_path)
    assert on_disk == credited and "item05-3.jpg" not in on_disk
    item09 = credits["images"]["item09"]
    assert item09["retry"] is True
    assert [e["title"] for e in item09["images"]] == [a.title for a in sets["item09"]]
    assert all(e["license"] and e["source_url"] and e["author"] for e in item09["images"])
    assert "429" in " ".join(credits["errors"])

    # offline: the credited pictures are used; online: the segment is fetched again
    monkeypatch.setattr(assets, "http_get", FakeHTTP({}))
    assert assets.fetch_image_sets(episode, tmp_path, per_segment=4,
                                   offline=True)["item09"] == sets["item09"]
    monkeypatch.setattr(assets, "http_get", _set_routes())
    again = assets.fetch_image_sets(episode, tmp_path, per_segment=4)
    credited, on_disk, credits = _credited_files(tmp_path)
    assert on_disk == credited
    assert "retry" not in credits["images"]["item09"]
    assert [a.title for a in again["item09"]] == ["Greenland shark swimming",
                                                  "Greenland shark pd"]


class _Headers(dict[str, str]):
    pass


def _http_error(code: int, retry_after: str = "") -> Any:
    import urllib.error
    headers = _Headers({"Retry-After": retry_after} if retry_after else {})
    return urllib.error.HTTPError("https://upload.wikimedia.org/x.jpg", code, "Too Many",
                                  headers, None)  # type: ignore[arg-type]


class _Resp(io.BytesIO):
    def __enter__(self) -> _Resp:
        return self

    def __exit__(self, *args: object) -> None:
        pass


def test_http_get_backs_off_2_4_8(monkeypatch: pytest.MonkeyPatch) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(assets.time, "sleep", sleeps.append)
    monkeypatch.setattr(assets, "_throttle", lambda url: None)
    outcomes: list[Any] = [_http_error(429), _http_error(503), _Resp(b"ok")]

    def urlopen(req: Any, timeout: float = 0) -> Any:
        out = outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out

    monkeypatch.setattr(assets.urllib.request, "urlopen", urlopen)
    assert assets.http_get("https://upload.wikimedia.org/x.jpg") == b"ok"
    assert sleeps == [2.0, 4.0]

    sleeps.clear()
    outcomes[:] = [_http_error(429)] * 4
    with pytest.raises(assets.NetworkError, match="HTTP 429"):
        assets.http_get("https://upload.wikimedia.org/x.jpg")
    assert sleeps == [2.0, 4.0, 8.0]


def test_http_get_long_retry_after_fails_fast(monkeypatch: pytest.MonkeyPatch) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(assets.time, "sleep", sleeps.append)
    monkeypatch.setattr(assets, "_throttle", lambda url: None)
    monkeypatch.delenv("OMNIFACTS_CONTACT", raising=False)
    monkeypatch.setattr(assets, "DEFAULT_CONTACT", "")  # no contact: the hint is shown

    def urlopen(req: Any, timeout: float = 0) -> Any:
        assert req.get_header("User-agent") == assets.USER_AGENT
        raise _http_error(429, "600")

    monkeypatch.setattr(assets.urllib.request, "urlopen", urlopen)
    with pytest.raises(assets.NetworkError, match="Retry-After 600 s.*OMNIFACTS_CONTACT"):
        assets.http_get("https://upload.wikimedia.org/x.jpg")
    assert sleeps == []  # ten minutes are not waited for


def test_user_agent_contact(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OMNIFACTS_CONTACT", raising=False)
    assert assets.user_agent() == \
        "OmniFacts-pipeline/0.1 (+https://alpayaydemir-ui.github.io/)"  # the default contact
    assert "@" not in assets.user_agent()
    monkeypatch.setenv("OMNIFACTS_CONTACT", "https://example.org/bot")
    assert assets.user_agent() == f"{assets.USER_AGENT} (+https://example.org/bot)"
    monkeypatch.setenv("OMNIFACTS_CONTACT", "someone@example.org")  # never an e-mail
    assert "@" not in assets.user_agent()


def test_sideways_label_rejected() -> None:
    """A micrograph with its scale data printed sideways ("TILT 82 ROT 976")."""
    img = Image.fromarray(_cloudy(1920, 1080, 41, 140).astype(np.uint8)).convert("RGB")
    label = Image.new("RGB", (700, 90), (0, 0, 0))
    ImageDraw.Draw(label).text((10, 10), "TILT 82 ROT 976", font=ImageFont.load_default(size=56),
                               fill=(255, 255, 255))
    img.paste(label.rotate(90, expand=True), (1800, 200))
    assert assets.pixel_check(img).endswith("characters, vertical)")
    # upright slats (an anechoic chamber's foam wedges) turned sideways are no text
    slats = Image.fromarray(_cloudy(1920, 1080, 42, 80).astype(np.uint8)).convert("RGB")
    draw = ImageDraw.Draw(slats)
    for i in range(10):
        draw.rectangle((400, 300 + i * 9, 410 + i % 3, 303 + i * 9), fill=(250, 250, 250))
    assert assets.text_check(np.asarray(slats.convert("L"), dtype=np.float32)) == ""


# --- off-topic pictures, organisms, Wikimedia rate limits (ep003) ----------------------------


def _cand(title: str, description: str = "", categories: tuple[str, ...] = (),
          provider: str = "wikimedia") -> assets.Candidate:
    return assets.Candidate(f"https://dl/{title}", title, "A", "CC BY 4.0", f"https://p/{title}",
                            provider, 1920, 1080, description, categories)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("title", "categories", "fragment"),
    [("Tartare and monkfish (15800456)", (), "Tartare"),
     ("Noodles soup with fish eggs and fish dumplings with egg noodle soup", (), "Noodles"),
     ("Octopus Balls and Fish Dumplings with egg noodle soup", (), "Octopus Balls"),
     ("Endeavor Deep Sea — Gameplay 3 out of 4", (), "Gameplay"),
     ("Edvard Munch - Vampire (1893), Munchmuseet", ("Paintings by Edvard Munch",), "Paintings"),
     ("Vampire ride at Chessington", (), "ride"),
     ("Squid at the fish market", (), "market")],
)
def test_food_games_and_art_rejected(title: str, categories: tuple[str, ...],
                                     fragment: str) -> None:
    assert fragment in assets.off_topic_check(title, categories)
    run = assets._Run("intro")
    assert assets.rank_candidates([_cand(title, categories=categories)], "anglerfish squid",
                                  run, 0.0) == []
    assert run.rejected[0].reason.startswith(("off-topic (food/game/art", "organism"))


@pytest.mark.parametrize("title", ["Giant Pacific Octopus (Octopus dofleini)",
                                   "Artist's painting of a hot Jupiter",
                                   "International Space Station over the Pacific"])
def test_real_subjects_not_off_topic(title: str) -> None:
    assert assets.off_topic_check(title) == ""


def test_organism_names() -> None:
    assert assets.organism_names("vampire squid") == (["vampire squid"], [])
    assert assets.organism_names("giant isopod Bathynomus") == (["isopod"], ["bathynomus"])
    assert assets.organism_names("bioluminescent jellyfish") == (["jellyfish"], [])
    assert assets.organism_names("Graneledone octopus eggs") == (["graneledone octopus"],
                                                                 ["graneledone"])
    assert assets.organism_names("Okeanos Explorer ROV deep sea") == ([], [])
    assert assets.organism_names("Hubble deep field galaxies") == ([], [])


def test_organism_must_be_named(monkeypatch: pytest.MonkeyPatch) -> None:
    taxa = {"vampire squid": ("Vampyroteuthis infernalis",)}
    monkeypatch.setattr(assets, "taxon_names", lambda name: taxa.get(name, ()))
    for title in ("Vampire Chessington", "Vampire WB", "Vampire Station"):
        assert assets.organism_check("vampire squid", title).startswith("organism not named")
    assert assets.organism_check("vampire squid", "Vampire squid at 900 m") == ""
    assert assets.organism_check("vampire squid", "Vampyroteuthis infernalis 2") == ""
    assert assets.organism_check("vampire squid", "Deep-sea cephalopod",
                                 categories=("Vampyroteuthis infernalis",)) == ""
    assert assets.organism_check("giant isopod Bathynomus", "Bathynomus doederleini") == ""
    assert assets.organism_check("Hubble deep field galaxies", "Anything") == ""  # no organism
    run = assets._Run("item09")
    ranked = assets.rank_candidates(
        [_cand("Vampire Chessington"), _cand("Vampyroteuthis infernalis"),
         _cand("Vampire squid at 900 m")], "vampire squid", run, assets.MIN_AUTO_RELEVANCE)
    # the scientific name counts as the full name (also for relevance)
    assert sorted(c.title for c in ranked) == ["Vampire squid at 900 m",
                                               "Vampyroteuthis infernalis"]
    assert [(r.title, r.reason[:18]) for r in run.rejected] == [
        ("Vampire Chessington", "organism not named")]


def test_taxon_names_from_wikidata(monkeypatch: pytest.MonkeyPatch) -> None:
    search = {"search": [
        {"id": "Q2509902", "label": "Vampire squid", "description": "species of mollusc"},
        {"id": "Q1", "label": "Vampire Squid Media", "description": ""},
        {"id": "Q2", "label": "Sabertooth blenny", "description": "species of fish",
         "match": {"text": "tube worm blenny"}}]}
    claims = {"entities": {"Q2509902": {"claims": {"P225": [
        {"mainsnak": {"datavalue": {"value": "Vampyroteuthis infernalis"}}}]}}}}
    http = FakeHTTP({"wbsearchentities": json.dumps(search).encode(),
                     "wbgetentities": json.dumps(claims).encode()})
    monkeypatch.setattr(assets, "http_get", http)
    assert REAL_TAXON_NAMES("vampire squid") == ("Vampyroteuthis infernalis",)
    assert "ids=Q2509902&" in http.calls[1]  # only the exact name, not Q1/Q2
    REAL_TAXON_NAMES("vampire squid")
    assert len(http.calls) == 2  # cached
    monkeypatch.setattr(assets, "http_get", FakeHTTP({}))  # offline: no names, no error
    assert REAL_TAXON_NAMES("tube worms") == ()


def test_http_get_waits_for_retry_after_then_pauses_host(monkeypatch: pytest.MonkeyPatch) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(assets.time, "sleep", sleeps.append)
    monkeypatch.setattr(assets, "_throttle", lambda url: None)
    calls: list[str] = []
    outcomes: list[Any] = [_http_error(429, "120"), _Resp(b"ok")]

    def urlopen(req: Any, timeout: float = 0) -> Any:
        calls.append(req.full_url)
        out = outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out

    monkeypatch.setattr(assets.urllib.request, "urlopen", urlopen)
    url = "https://upload.wikimedia.org/a.jpg"
    assert assets.http_get(url) == b"ok"
    assert sleeps == [120.0]  # Retry-After honoured (mocked: no real wait)

    sleeps.clear()
    outcomes[:] = [_http_error(429, "120"), _http_error(429, "120")]
    with pytest.raises(assets.NetworkError, match="upload.wikimedia.org paused"):
        assets.http_get(url)
    assert sleeps == [120.0]  # waited once, then the host is paused
    assert assets.host_blocked("upload.wikimedia.org")
    n = len(calls)
    with pytest.raises(assets.NetworkError, match="not asked again"):
        assets.http_get("https://upload.wikimedia.org/b.jpg")
    assert len(calls) == n  # no request sent
    assert not assets.host_blocked("commons.wikimedia.org")  # the search API still works
    assert assets.http_get.__name__ == "http_get"


def test_user_agent_has_contact_url_never_email(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(assets, "DEFAULT_CONTACT", "https://example.github.io/")
    ua = assets.user_agent()
    assert ua == f"{assets.USER_AGENT} (+https://example.github.io/)" and "@" not in ua
    monkeypatch.setenv("OMNIFACTS_CONTACT", "https://example.org/bot")
    assert assets.user_agent().endswith("(+https://example.org/bot)")
    monkeypatch.setenv("OMNIFACTS_CONTACT", "me@example.org")
    assert assets.user_agent() == f"{assets.USER_AGENT} (+https://example.github.io/)"


def test_commons_download_url_prefers_standard_thumbnails() -> None:
    base = "https://upload.wikimedia.org/wikipedia/commons/e/e9/Debris.jpg"
    thumb = "https://upload.wikimedia.org/wikipedia/commons/thumb/e/e9/Debris.jpg/1920px-Debris.jpg"
    assert assets.commons_download_url({"url": base, "thumburl": thumb, "width": 4000,
                                        "mime": "image/jpeg"}) == thumb
    assert assets.commons_download_url({"url": base, "thumburl": base, "width": 1534,
                                        "mime": "image/jpeg"}) == \
        "https://upload.wikimedia.org/wikipedia/commons/thumb/e/e9/Debris.jpg/1280px-Debris.jpg"
    assert assets.commons_download_url({  # the API adds tracking parameters
        "url": base + "?utm_source=commons.wikimedia.org", "width": 1600,
        "mime": "image/jpeg"}).endswith("/thumb/e/e9/Debris.jpg/1280px-Debris.jpg")
    assert assets.commons_download_url({"url": base, "thumburl": base, "width": 1280,
                                        "mime": "image/jpeg"}) == base  # already 1280
    tiff = base.replace(".jpg", ".tiff")
    assert assets.commons_download_url({"url": tiff, "width": 1600,
                                        "mime": "image/tiff"}) == tiff


def test_more_nasa_when_commons_is_paused(
    episode: Episode, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_sleep: None
) -> None:
    http = _set_routes()
    monkeypatch.setattr(assets, "http_get", http)
    monkeypatch.setitem(assets._blocked_until, "upload.wikimedia.org",
                        assets.time.monotonic() + 600)
    assets.fetch_image_sets(_with_image(episode, 10, "whale"), tmp_path, per_segment=4)
    nasa = [c for c in http.calls if "images-api.nasa.gov/search" in c]
    assert any("page=2" in c for c in nasa)


def test_guessed_query_extras_must_name_the_segments_organism() -> None:
    """'"her eggs"' (a guessed query for a brooding octopus) found hens."""
    hens = _cand("A hen acting as a natural brooder of her eggs 14")
    octopus = _cand("Graneledone boreopacifica brooding her eggs")
    run = assets._Run("item04")
    ranked = assets.rank_candidates([hens, octopus], '"her eggs"', run, 1.0,
                                    subject="Graneledone boreopacifica octopus")
    assert [c.title for c in ranked] == [octopus.title]
    assert run.rejected[0].reason.startswith("organism not named")


# --- attribution: no "null" authors; CC without attribution is rejected -----------------------

IFREMER_META = {  # File:Vers géants (Riftia Pachyptila) dans leur habitat (Ifremer 00569-68102)
    "Artist": {"value": "null"},
    "Credit": {"value": '<a rel="nofollow" class="external text" '
                        'href="https://image.ifremer.fr/data/00569/68102">'
                        "Vers géants (Riftia Pachyptila) dans leur habitat</a>"},
    "AttributionRequired": {"value": "true"},
    "LicenseShortName": {"value": "CC BY 4.0"},
    "ImageDescription": {"value": "Giant worms <em>Riftia Pachyptila</em> photographed by the "
                                  "ROV Victor 6000 in their habitat."},
}
IFREMER_TITLE = "Vers géants (Riftia Pachyptila) dans leur habitat (Ifremer 00569-68102)"


@pytest.mark.parametrize("value", [None, "", "null", "None", "Unknown",
                                   "Unknown author Unknown author", "<span>Unknown author</span>",
                                   "Own work", "n/a", " - "])
def test_clean_author_names_nobody(value: Any) -> None:
    assert assets.clean_author(value) == ""


def test_clean_author_keeps_real_names() -> None:
    assert assets.clean_author('<a href="//x">Ernst Haeckel</a>') == "Ernst Haeckel"
    assert assets.clean_author("Photographer: NASA/JPL-Caltech") == "NASA/JPL-Caltech"


def test_commons_author_fallbacks() -> None:
    # "null" artist, credit only links the title: the institution it links to
    assert assets.commons_author(IFREMER_META, IFREMER_TITLE) == "Ifremer"
    # Credit names someone
    assert assets.commons_author({"Artist": {"value": "null"},
                                  "Credit": {"value": "<b>MBARI / Bruce Robison</b>"}},
                                 "Vampire squid") == "MBARI / Bruce Robison"
    # Attribution field
    assert assets.commons_author({"Attribution": {"value": "Jane Doe, CC BY 4.0"}},
                                 "X") == "Jane Doe, CC BY 4.0"
    # an "Author:" line of the description
    assert assets.commons_author({"ImageDescription": {"value": "Squid. Author: Kim Lee."}},
                                 "Y") == "Kim Lee"
    # nothing at all; a link to Flickr is no author
    assert assets.commons_author({"Artist": {"value": "Unknown author"},
                                  "Credit": {"value": '<a href="https://www.flickr.com/p/1">'
                                                      "Flickr</a>"}}, "Z") == ""


def _commons_one(title: str, meta: dict[str, Any]) -> dict[str, Any]:
    return {"query": {"pages": [{"index": 1, "title": f"File:{title}.jpg", "imageinfo": [{
        "descriptionurl": f"https://commons.wikimedia.org/wiki/File:{title}.jpg",
        "url": f"https://upload.wikimedia.org/wikipedia/commons/a/ab/{title}.jpg",
        "mime": "image/jpeg", "width": 2400, "height": 1600, "extmetadata": meta}]}]}}


def test_cc_by_without_attribution_rejected_and_ifremer_credited() -> None:
    run = assets._Run("item05")
    [cand] = assets._commons_candidates(_commons_one(IFREMER_TITLE, IFREMER_META), run,
                                        landscape=True)
    assert cand.author == "Ifremer" and cand.license == "CC BY 4.0"

    nobody = {**IFREMER_META, "Credit": {"value": "null"}, "ImageDescription": {"value": ""}}
    assert list(assets._commons_candidates(_commons_one("Riftia tubes", nobody), run,
                                           landscape=True)) == []
    assert run.rejected[-1].reason.startswith("atıf bilgisi yok")


def test_public_domain_without_author_credits_the_provider(tmp_path: Path) -> None:
    run = assets._Run("item07")
    meta = {"Artist": {"value": "Unknown author Unknown author"},
            "LicenseShortName": {"value": "Public domain"}}
    [cand] = assets._commons_candidates(_commons_one("Barreleye-fish GoK", meta), run,
                                        landscape=True)
    assert cand.author == "Wikimedia Commons"
    asset = ImageAsset(tmp_path / "a.jpg", cand.title, cand.author, cand.license,
                       cand.source_url, "wikimedia")
    assert asset.credit_line == "Image: Wikimedia Commons / Public Domain"
    old = ImageAsset(tmp_path / "a.jpg", "t", "null", "CC0", "u", "wikimedia")
    assert old.credit_line == "Image: Wikimedia Commons / CC0"


def test_cached_cc_image_without_author_is_fetched_again(tmp_path: Path) -> None:
    (tmp_path / "item05-0.jpg").write_bytes(b"x")
    entry = {"file": "item05-0.jpg", "title": IFREMER_TITLE, "author": "null",
             "license": "CC BY 4.0", "source_url": "https://c/x", "provider": "wikimedia"}
    assert assets._asset_from_cache(entry, tmp_path) is None
    pd = assets._asset_from_cache({**entry, "license": "Public Domain",
                                   "author": "Unknown author Unknown author"}, tmp_path)
    assert pd is not None and pd.author == "Wikimedia Commons"
