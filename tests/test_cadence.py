"""Long-form cadence: Mon/Wed/Fri 15:00 New York, uploaded at most 2 days ahead;
``#Shorts`` items never take a long-form day."""

from __future__ import annotations

from datetime import UTC, datetime

from omnifacts import schedule
from omnifacts.schedule import Item, Queue, next_slot, too_early, uploads_today


def _iso(when: datetime) -> str:
    return schedule._iso(when)


def test_slots_are_mon_wed_fri() -> None:
    sun = datetime(2026, 11, 29, 21, 0, tzinfo=UTC)  # Sunday 16:00 NY
    assert _iso(next_slot(Queue(), "omnifacts", sun)) == "2026-11-30T20:00:00Z"  # Monday
    mon = datetime(2026, 11, 30, 21, 0, tzinfo=UTC)
    assert _iso(next_slot(Queue(), "omnifacts", mon)) == "2026-12-02T20:00:00Z"  # Wednesday
    thu = datetime(2026, 12, 3, 21, 0, tzinfo=UTC)
    assert _iso(next_slot(Queue(), "omnifacts", thu)) == "2026-12-04T20:00:00Z"  # Friday


def test_taken_long_day_moves_to_next_mon_wed_fri() -> None:
    q = Queue([Item("omnifacts", "ep014", "scheduled", "2026-12-02T20:00:00Z", "v1")])
    mon = datetime(2026, 11, 30, 21, 0, tzinfo=UTC)
    assert _iso(next_slot(q, "omnifacts", mon)) == "2026-12-04T20:00:00Z"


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
    assert not too_early(next_slot(Queue(), "omnifacts", sat), sat)  # Sat → Mon
    q = Queue([Item("omnifacts", "ep014", "scheduled", "2026-12-02T20:00:00Z", "v1")])
    assert too_early(next_slot(q, "omnifacts", tue), tue)  # Tue → Fri: wait a day
