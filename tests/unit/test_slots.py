from datetime import UTC, date, datetime, time

from app.models import AvailabilityTemplate
from app.services.clock import local_day
from app.services.slots import generate_slots

MONDAY = date(2026, 12, 28)


def _rule(**overrides: object) -> AvailabilityTemplate:
    values = {
        "weekday": 0,
        "start_time": time(10, 0),
        "end_time": time(11, 0),
        "slot_minutes": 20,
    } | overrides
    return AvailabilityTemplate(**values)


def test_splits_range_and_converts_istanbul_to_utc() -> None:
    slots = generate_slots([_rule()], MONDAY, 1, set())

    assert [slot.starts_at for slot in slots] == [
        datetime(2026, 12, 28, 7, minute, tzinfo=UTC) for minute in (0, 20, 40)
    ]
    assert slots[-1].ends_at == datetime(2026, 12, 28, 8, 0, tzinfo=UTC)


def test_leftover_time_does_not_become_a_slot() -> None:
    assert len(generate_slots([_rule(slot_minutes=25)], MONDAY, 1, set())) == 2


def test_repeats_weekly_only_on_the_given_weekday() -> None:
    slots = generate_slots([_rule()], MONDAY, 14, set())

    assert {local_day(slot.starts_at) for slot in slots} == {MONDAY, date(2027, 1, 4)}


def test_skips_holidays_and_time_offs() -> None:
    slots = generate_slots([_rule()], MONDAY, 14, {MONDAY})

    assert {local_day(slot.starts_at) for slot in slots} == {date(2027, 1, 4)}


def test_result_is_ordered_across_rules() -> None:
    late, early = _rule(start_time=time(14, 0), end_time=time(15, 0)), _rule()

    slots = generate_slots([late, early], MONDAY, 1, set())

    assert len(slots) == 6
    assert slots == sorted(slots)


def test_no_rules_no_slots() -> None:
    assert generate_slots([], MONDAY, 14, set()) == []


def test_slot_just_after_istanbul_midnight_belongs_to_the_local_day() -> None:
    [slot] = generate_slots([_rule(start_time=time(0, 0), end_time=time(0, 20))], MONDAY, 1, set())

    assert slot.starts_at == datetime(2026, 12, 27, 21, 0, tzinfo=UTC)
    assert local_day(slot.starts_at) == MONDAY
