from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.models import Appointment, AppointmentStatus, Slot, User, UserRole
from app.services.clock import utc_now
from app.services.stats import academic_stats

pytestmark = pytest.mark.integration

NOW = datetime(2026, 12, 28, 6, 0, tzinfo=UTC)


def _slot(
    session: Session, academic: User, starts_at: datetime, *uses: tuple[User, AppointmentStatus]
) -> None:
    slot = Slot(
        academic_id=academic.id, starts_at=starts_at, ends_at=starts_at + timedelta(minutes=20)
    )
    session.add(slot)
    session.flush()
    session.add_all(
        Appointment(slot_id=slot.id, student_id=student.id, status=status)
        for student, status in uses
    )
    session.commit()


def test_panel_without_data(client: TestClient, login_as: Callable[[UserRole], User]) -> None:
    login_as(UserRole.ACADEMIC)

    response = client.get("/academic/panel")

    assert response.status_code == 200
    assert "Bu dönemde slot yok." in response.text
    assert "—" in response.text


def test_panel_counts_own_slots_in_period(
    client: TestClient,
    login_as: Callable[[UserRole], User],
    make_user: Callable[..., User],
    db_session: Session,
) -> None:
    app.dependency_overrides[utc_now] = lambda: NOW
    academic = login_as(UserRole.ACADEMIC)
    student = make_user(UserRole.STUDENT)
    other = make_user(UserRole.ACADEMIC, "diger@example.edu")
    cancelled = (student, AppointmentStatus.CANCELLED)
    last_week = NOW - timedelta(days=7)
    # İptal edilip yeniden alınan slot bir kez sayılır.
    _slot(db_session, academic, last_week, cancelled, (student, AppointmentStatus.NO_SHOW))
    _slot(db_session, academic, last_week + timedelta(hours=1), cancelled)
    # Dönem dışı, takvimde olmayan gelecek slot ve başka akademisyenin slotu sayılmaz.
    completed = (student, AppointmentStatus.COMPLETED)
    _slot(db_session, academic, NOW - timedelta(days=31), completed)
    _slot(db_session, academic, NOW + timedelta(days=1), cancelled)
    _slot(db_session, other, last_week, completed)

    stats = academic_stats(db_session, academic.id, NOW)
    page = client.get("/academic/panel")

    assert (stats.slot_count, stats.booked_count) == (2, 1)
    assert (stats.finished_count, stats.no_show_count) == (1, 1)
    assert page.status_code == 200
    assert "%50" in page.text
    assert '<td>09:00</td><td data-value="1">1</td>' in page.text


def test_panel_requires_academic(client: TestClient, login_as: Callable[[UserRole], User]) -> None:
    assert client.get("/academic/panel").status_code == 401
    login_as(UserRole.STUDENT)
    assert client.get("/academic/panel").status_code == 403
