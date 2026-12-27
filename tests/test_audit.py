"""Channel audit: findings from plain data (no network)."""

from omnifacts.audit import channel_videos, compare
from omnifacts.schedule import Item
from omnifacts.upload import Console

AT = "2027-01-05T23:00:00Z"


def video(vid: str, title: str = "Pig War", at: str | None = AT, status: str = "private") -> dict:
    return {"id": vid, "title": title, "status": status, "at": at, "length": "PT45S",
            "views": 0, "uploaded": ""}


def test_findings() -> None:
    records = {"KEEP": Item("omnifacts", "ep217", "scheduled", publish_at=AT, video_id="KEEP"),
               "SAME": Item("omnifacts", "ep218", "scheduled", publish_at=AT, video_id="SAME"),
               "GONE": Item("omnifacts", "ep219", "published", video_id="GONE"),
               "LATE": Item("omnifacts", "ep220", "scheduled", publish_at=AT, video_id="LATE")}
    videos = [video("KEEP"), video("TWIN"), video("SAME", "B"), video("NEW", "C", None, "public"),
              video("LATE", "D", "2027-01-09T23:00:00Z")]
    lists = {"History": ["KEEP", "SAME", "SAME"], "Idioms": ["LATE", "TWIN", "DEAD"]}
    found = compare(videos, lists, records,
                    {"KEEP": "History", "SAME": "History", "LATE": "History"})
    assert [(d["id"], d["kalan"], d["bolum"]) for d in found["tekrar"]] == [("TWIN", "KEEP", "ep217")]
    assert [d["id"] for d in found["kayitsiz"]] == ["NEW"]
    assert [d["bolum"] for d in found["kanalda_yok"]] == ["ep219"]
    assert [(d["bolum"], d["kanal"], d["kayit"]) for d in found["plan"]] == [
        ("ep220", "2027-01-09T23:00:00Z", AT)]
    assert found["ayni_saat"] == [{"yayin": AT, "bolumler": ["ep217", "ep218"]}]
    assert found["liste"] == [{"bolum": "ep220", "id": "LATE", "olmali": "History",
                               "nerede": ["Idioms"]}]
    assert found["listede_cift"] == [{"liste": "History", "id": "SAME", "kez": 2}]
    assert [(d["id"], d["kanalda"]) for d in found["listede_yabanci"]] == [("TWIN", True),
                                                                          ("DEAD", False)]


class _Request:
    def __init__(self, value: dict) -> None:
        self.value = value

    def execute(self, **_: object) -> dict:
        return self.value


class _YouTube:
    """Uploads playlist with a repeat and a gap, as seen on a real channel."""

    def channels(self) -> "_YouTube":
        self.list = lambda **k: _Request({"items": [{"contentDetails": {
            "relatedPlaylists": {"uploads": "UU"}}}]})
        return self

    def playlistItems(self) -> "_YouTube":  # noqa: N802 - API name
        self.list = lambda **k: _Request({"items": [{"contentDetails": {"videoId": v}}
                                                    for v in ("A", "A")]})
        return self

    def videos(self) -> "_YouTube":
        self.list = lambda id, **k: _Request({"items": [
            {"id": v, "snippet": {"title": v, "publishedAt": ""},
             "status": {"privacyStatus": "private"}} for v in id.split(",")]})
        return self


def test_gaps_in_the_uploads_list_are_filled_from_records() -> None:
    assert [v["id"] for v in channel_videos(_YouTube(), ["B"], Console())] == ["A", "B"]
