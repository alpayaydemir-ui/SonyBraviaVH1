"""Read-only channel audit (docs/PUBLISH.md): the real channel against our records.

``python -m omnifacts.audit`` (daily-publish.yml mode=audit, ~20 quota units) reports
duplicate uploads, unrecorded or missing videos, wrong publish times, two videos in the same
slot and playlist mistakes. Changes nothing.
"""

from __future__ import annotations

import json
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

from omnifacts import playlist, schedule
from omnifacts.upload import Console, execute

Video = dict[str, Any]


def _pages(resource: Any, what: str, console: Console, **kwargs: Any) -> Iterable[dict[str, Any]]:
    while True:
        resp = execute(resource.list(maxResults=50, **kwargs), what, console, time.sleep)
        yield from resp.get("items") or []
        if not resp.get("nextPageToken"):
            return
        kwargs["pageToken"] = resp["nextPageToken"]


def channel_videos(youtube: Any, known: Iterable[str], console: Console) -> list[Video]:
    """Every video of the channel, private ones too. ``known`` ids are asked for directly as
    well: the uploads playlist sometimes comes back with gaps and repeats."""
    me = execute(youtube.channels().list(part="contentDetails", mine=True), "channels.list",
                 console, time.sleep)["items"][0]
    uploads = me["contentDetails"]["relatedPlaylists"]["uploads"]
    ids = list(dict.fromkeys([*(i["contentDetails"]["videoId"] for _ in range(2) for i in _pages(
        youtube.playlistItems(), "playlistItems.list", console, part="contentDetails",
        playlistId=uploads)), *known]))
    out: list[Video] = []
    for n in range(0, len(ids), 50):
        resp = execute(youtube.videos().list(part="snippet,status,contentDetails,statistics",
                                             id=",".join(ids[n:n + 50])),
                       "videos.list", console, time.sleep)
        out += [{"id": v["id"], "title": v["snippet"]["title"],
                 "status": v["status"]["privacyStatus"], "at": v["status"].get("publishAt"),
                 "length": (v.get("contentDetails") or {}).get("duration"),
                 "views": int((v.get("statistics") or {}).get("viewCount", 0)),
                 "uploaded": v["snippet"]["publishedAt"]} for v in resp.get("items") or []]
    return out


def compare(videos: list[Video], lists: Mapping[str, list[str]], records: Mapping[str, Any],
            wanted: Mapping[str, str | None]) -> dict[str, list[dict[str, Any]]]:
    """Findings. ``records``: video id -> queue item; ``wanted``: video id -> playlist title."""
    there = {v["id"]: v for v in videos}
    ours = {there[i]["title"]: i for i in records if i in there}
    out: dict[str, list[dict[str, Any]]] = {k: [] for k in (
        "tekrar", "kayitsiz", "kanalda_yok", "plan", "ayni_saat", "liste", "listede_cift",
        "listede_yabanci")}
    for v in videos:
        if v["id"] not in records:
            twin = ours.get(v["title"])
            out["tekrar" if twin else "kayitsiz"].append(
                {**v, "kalan": twin, "bolum": records[twin].episode} if twin else v)
    slots: dict[str, list[str]] = defaultdict(list)
    for vid, item in records.items():
        if vid not in there:
            out["kanalda_yok"].append({"bolum": item.episode, "id": vid, "durum": item.status})
            continue
        v = there[vid]
        if v["at"]:
            slots[v["at"]].append(item.episode)
        planned = item.publish_at if item.status == "scheduled" else None
        if v["status"] != "public" and v["at"] != planned:
            out["plan"].append({"bolum": item.episode, "id": vid, "kanal": v["at"] or v["status"],
                                "kayit": planned or item.status})
        where = [t for t, ids in lists.items() if vid in ids]
        if where != ([wanted[vid]] if wanted.get(vid) else []):
            out["liste"].append({"bolum": item.episode, "id": vid, "olmali": wanted.get(vid),
                                 "nerede": where})
    out["ayni_saat"] = [{"yayin": z, "bolumler": e} for z, e in sorted(slots.items()) if len(e) > 1]
    out["listede_cift"] = [{"liste": t, "id": i, "kez": n} for t, ids in lists.items()
                           for i, n in Counter(ids).items() if n > 1]
    out["listede_yabanci"] = [{"liste": t, "id": i, "kanalda": i in there}
                              for t, ids in lists.items() for i in ids if i not in records]
    return out


def main(channel: str = schedule.DEFAULT_CHANNEL) -> int:
    ctx = schedule.Context(queue_path=schedule.QUEUE_PATH, console=Console())
    try:
        youtube = ctx.connect(channel, ctx.console)
        records = {i.video_id: i for i in schedule._uploaded(ctx, channel)}
        old = [v for i in records.values() for v in schedule.old_versions(i)]  # replaced cuts
        videos = channel_videos(youtube, [*records, *old], ctx.console)
        found = list(_pages(youtube.playlists(), "playlists.list", ctx.console,
                            part="snippet,status", mine=True))
        lists = {p["snippet"]["title"]: playlist.list_videos(youtube, p["id"], ctx.console, ctx.sleep)
                 for p in found}
    except Exception as exc:  # noqa: BLE001 - never a traceback (could hold secrets)
        ctx.console.error(f"denetim yapılamadı: {type(exc).__name__}")
        return 1
    map_path = ctx.queue_path.parent / playlist.MAP_NAME
    wanted = {v: playlist.episode_playlist(ctx.episodes_dir, i.episode, map_path)
              for v, i in records.items()}
    print(f"kanalda {len(videos)} video, kayıtta {len(records)}; listeler: "
          + ", ".join(f"{t} ({len(v)})" for t, v in lists.items()))
    print("herkese açık olmayan listeler: " + (", ".join(
        f"{p['snippet']['title']} ({p['status']['privacyStatus']})" for p in found
        if p["status"]["privacyStatus"] != "public") or "yok"))
    for name, rows in compare(videos, lists, records, wanted).items():
        print(f"\n## {name}: {len(rows)}")
        for f in rows:
            print("- " + json.dumps(f, ensure_ascii=False))
    coming = sorted((v for v in videos if v["at"]), key=lambda v: v["at"])
    print(f"\n## planlı: {len(coming)}")
    for v in coming:
        print(f"- {v['at']} {v['id']} {v['title']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
