from datetime import UTC, datetime, timedelta

import pytest

from app.models import AppointmentStatus
from app.services import errors
from app.services.appointments import AppointmentItem
from app.services.ics import build_ics

NOW = datetime(2026, 12, 28, 6, 0, tzinfo=UTC)


def _item(
    status: AppointmentStatus = AppointmentStatus.CONFIRMED, person: str = "Ayşe Öğretmen"
) -> AppointmentItem:
    starts_at = NOW + timedelta(hours=3)
    return AppointmentItem(7, starts_at, starts_at + timedelta(minutes=20), person, status, ())


def test_event_uses_utc_times_and_crlf() -> None:
    assert build_ics(_item(), NOW) == (
        "BEGIN:VCALENDAR\r\n"
        "VERSION:2.0\r\n"
        "PRODID:-//OfisSaati//Randevu//TR\r\n"
        "BEGIN:VEVENT\r\n"
        "UID:appointment-7@ofissaati\r\n"
        "DTSTAMP:20261228T060000Z\r\n"
        "DTSTART:20261228T090000Z\r\n"
        "DTEND:20261228T092000Z\r\n"
        "SUMMARY:Görüşme: Ayşe Öğretmen\r\n"
        "STATUS:CONFIRMED\r\n"
        "END:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )


def test_pending_is_tentative() -> None:
    assert "STATUS:TENTATIVE\r\n" in build_ics(_item(AppointmentStatus.PENDING), NOW)


@pytest.mark.parametrize(
    "status",
    [AppointmentStatus.COMPLETED, AppointmentStatus.NO_SHOW, AppointmentStatus.CANCELLED],
)
def test_inactive_appointment_is_rejected(status: AppointmentStatus) -> None:
    with pytest.raises(errors.AppError) as caught:
        build_ics(_item(status), NOW)
    assert (caught.value.code, caught.value.status_code) == (errors.VALIDATION_ERROR, 422)


def test_special_characters_cannot_add_fields() -> None:
    text = build_ics(_item(person="A, B; C\\D\r\nX-EVIL:1"), NOW)

    assert "SUMMARY:Görüşme: A\\, B\\; C\\\\D\\nX-EVIL:1\r\n" in text


def test_long_lines_are_folded_by_bytes() -> None:
    name = "Ğ" * 120
    text = build_ics(_item(person=name), NOW)

    assert all(len(line.encode()) <= 75 for line in text.split("\r\n"))
    assert name in text.replace("\r\n ", "")
