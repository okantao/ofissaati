from collections.abc import Collection, Iterable
from datetime import UTC, date, datetime, time, timedelta
from typing import NamedTuple, Protocol

from app.services.clock import LOCAL_ZONE


class WeeklyRule(Protocol):
    weekday: int
    start_time: time
    end_time: time
    slot_minutes: int


class SlotTime(NamedTuple):
    starts_at: datetime
    ends_at: datetime


def generate_slots(
    rules: Iterable[WeeklyRule], first_day: date, day_count: int, skipped_days: Collection[date]
) -> list[SlotTime]:
    """Haftalık şablondan UTC slot listesi üretir; veritabanına ve saate dokunmaz."""
    rules = list(rules)
    days = (first_day + timedelta(days=offset) for offset in range(day_count))
    return sorted(
        slot
        for day in days
        if day not in skipped_days
        for rule in rules
        if rule.weekday == day.weekday()
        for slot in _split_day(rule, day)
    )


def _split_day(rule: WeeklyRule, day: date) -> Iterable[SlotTime]:
    starts_at = datetime.combine(day, rule.start_time, LOCAL_ZONE).astimezone(UTC)
    closes_at = datetime.combine(day, rule.end_time, LOCAL_ZONE).astimezone(UTC)
    length = timedelta(minutes=rule.slot_minutes)
    # Aralığın sonunda tam slot sığmıyorsa kalan süre açılmaz.
    while starts_at + length <= closes_at:
        yield SlotTime(starts_at, starts_at + length)
        starts_at += length
