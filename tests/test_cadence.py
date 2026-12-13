"""Long-form cadence: Wed/Sun 15:00 New York, uploaded at most 2 days ahead;
``#Shorts`` items never take a long-form day."""

from __future__ import annotations

from datetime import UTC, datetime

from omnifacts import schedule
from omnifacts.schedule import Item, Queue, next_slot, too_early, uploads_today


def _iso(when: datetime) -> str:
    return schedule._iso(when)


def test_slots_are_wed_sun() -> None:
    sun = datetime(2026, 11, 29, 21, 0, tzinfo=UTC)  # Sunday 16:00 NY
    assert _iso(next_slot(Queue(), "omnifacts", sun)) == "2026-12-02T20:00:00Z"  # Wednesday
    mon = datetime(2026, 11, 30, 21, 0, tzinfo=UTC)
    assert _iso(next_slot(Queue(), "omnifacts", mon)) == "2026-12-02T20:00:00Z"  # Wednesday
    thu = datetime(2026, 12, 3, 21, 0, tzinfo=UTC)
    assert _iso(next_slot(Queue(), "omnifacts", thu)) == "2026-12-06T20:00:00Z"  # Sunday


def test_taken_long_day_moves_to_next_wed_sun() -> None:
    q = Queue([Item("omnifacts", "ep014", "scheduled", "2026-12-02T20:00:00Z", "v1")])
    mon = datetime(2026, 11, 30, 21, 0, tzinfo=UTC)
    assert _iso(next_slot(q, "omnifacts", mon)) == "2026-12-06T20:00:00Z"


def test_short_at_other_hour_does_not_take_the_day() -> None:
    # an idiom Short on Wednesday (upload-file --at, title ends with #Shorts)
    q = Queue([Item("omnifacts", "ep022", "scheduled", "2026-12-02T17:00:00Z", "s1",
                    title="Why We Say Break a Leg #Shorts", uploaded_at="2026-11-30T14:00:00Z")])
    mon = datetime(2026, 11, 30, 21, 0, tzinfo=UTC)
    assert _iso(next_slot(q, "omnifacts", mon)) == "2026-12-02T20:00:00Z"
    assert uploads_today(q, "omnifacts", mon) == 0


def test_upload_window_two_days() -> None:
    sat = datetime(2026, 12, 5, 21, 0, tzinfo=UTC)
    tue = datetime(2026, 12, 1, 21, 0, tzinfo=UTC)
    assert not too_early(next_slot(Queue(), "omnifacts", sat), sat)  # Sat → Sun
    q = Queue([Item("omnifacts", "ep014", "scheduled", "2026-12-02T20:00:00Z", "v1")])
    assert too_early(next_slot(q, "omnifacts", tue), tue)  # Tue → Sun: wait


def test_fixed_publish_at_on_queued_item(tmp_path) -> None:
    """A queued item with a hand-set ``publish_at`` (here a Sunday) is uploaded once it is
    ≤ MAX_LEAD_DAYS away, ahead of the queue; its day is taken; the others keep Wed/Sun."""
    from test_schedule import World

    w = World(tmp_path, now=datetime(2026, 12, 10, 13, 0, tzinfo=UTC))  # Thursday
    schedule.save_queue(w.queue_path, Queue([
        Item("omnifacts", "ep018", "scheduled", "2026-12-11T20:00:00Z", "v18"),  # Friday
        Item("omnifacts", "ep019"),
        Item("omnifacts", "ep066", publish_at="2026-12-13T20:00:00Z"),  # Sunday
    ]))
    assert w.run("run") == 0  # Sun is 3 days away, Mon 4: nothing today
    assert w.fetched == []
    w.clock = datetime(2026, 12, 11, 13, 0, tzinfo=UTC)
    assert w.run("run") == 0
    assert w.fetched == [("omnifacts", "ep066")]
    q = w.queue()
    assert q.find("ep066").status == "scheduled"
    assert q.find("ep066").publish_at == "2026-12-13T20:00:00Z"
    assert q.find("ep019").status == "queued"
    w.clock = datetime(2026, 12, 12, 13, 0, tzinfo=UTC)  # Saturday: Wed is 4 days away
    assert w.run("run") == 0
    assert w.queue().find("ep019").publish_at is None
    w.clock = datetime(2026, 12, 14, 13, 0, tzinfo=UTC)  # Monday
    assert w.run("run") == 0
    assert w.queue().find("ep019").publish_at == "2026-12-16T20:00:00Z"  # Wednesday


def test_fixed_day_is_taken_and_projected() -> None:
    q = Queue([Item("omnifacts", "ep067", publish_at="2026-12-16T20:00:00Z")])  # a Wednesday
    tue = datetime(2026, 12, 15, 0, 0, tzinfo=UTC)
    assert _iso(next_slot(q, "omnifacts", tue)) == "2026-12-20T20:00:00Z"  # Sunday
    assert schedule._projected(q, "omnifacts", tue) == {
        "ep067": datetime(2026, 12, 16, 20, 0, tzinfo=UTC)}


def test_missed_fixed_date_goes_back_to_normal_order(tmp_path) -> None:
    from test_schedule import World

    w = World(tmp_path, now=datetime(2026, 12, 14, 13, 0, tzinfo=UTC))  # Monday
    schedule.save_queue(w.queue_path, Queue([
        Item("omnifacts", "ep066", publish_at="2026-12-13T20:00:00Z")]))
    assert w.run("run") == 0
    item = w.queue().find("ep066")
    assert item.status == "scheduled" and item.publish_at == "2026-12-16T20:00:00Z"
    assert "sabit tarih kaçtı" in item.notes
