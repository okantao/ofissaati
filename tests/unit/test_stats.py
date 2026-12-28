from datetime import UTC, datetime

from app.models import AppointmentStatus
from app.services.stats import SlotUse, summarize


def _use(day: int, utc_hour: int, status: AppointmentStatus | None = None) -> SlotUse:
    return SlotUse(datetime(2026, 12, day, utc_hour, 0, tzinfo=UTC), status)


def test_no_data_has_no_rates() -> None:
    stats = summarize([])

    assert stats.occupancy_rate is None
    assert stats.no_show_rate is None
    assert stats.occupancy_by_weekday == {}
    assert stats.bookings_by_hour == {}


def test_rates_days_and_hours() -> None:
    stats = summarize(
        [
            _use(28, 9, AppointmentStatus.COMPLETED),
            _use(28, 9, AppointmentStatus.NO_SHOW),
            _use(28, 11, AppointmentStatus.CONFIRMED),
            _use(28, 12),
            _use(29, 9),
        ]
    )

    assert stats.occupancy_rate == 3 / 5
    # Sonuçlanmamış randevu gelmeme oranına girmez.
    assert stats.no_show_rate == 1 / 2
    assert stats.occupancy_by_weekday == {0: 3 / 4, 1: 0}
    # İstanbul saatiyle; aradaki boş saat de yer alır.
    assert stats.bookings_by_hour == {12: 2, 13: 0, 14: 1}


def test_day_is_istanbul_day() -> None:
    assert list(summarize([_use(28, 22)]).occupancy_by_weekday) == [1]
