"""Paralel istekler gerçek ve ayrı veritabanı bağlantılarıyla denenir."""

from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from functools import partial
from threading import Barrier

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import func, select, text

from app.db import SessionLocal, engine
from app.main import app
from app.models import (
    ACTIVE_STATUSES,
    Appointment,
    AvailabilityTemplate,
    Notification,
    Slot,
    User,
    UserRole,
    WaitlistEntry,
)
from app.services.clock import utc_now
from app.services.schedule import add_template, delete_template, refresh_slots
from app.services.users import create_user
from tests.integration.conftest import PASSWORD

pytestmark = pytest.mark.integration

NOW = datetime(2026, 12, 28, 6, 0, tzinfo=UTC)


@pytest.fixture
def slot_ids(migrated_db: Config) -> Iterator[list[int]]:
    # Veriler commit edilir ki iki bağlantı da görsün; bu yüzden test sonunda elle temizlenir.
    try:
        with SessionLocal() as session:
            academic = create_user(
                session,
                email="hoca@example.edu",
                full_name="Hoca",
                role=UserRole.ACADEMIC,
                password=PASSWORD,
            )
            for name in ("bir", "iki"):
                create_user(
                    session,
                    email=f"{name}@example.edu",
                    full_name=name,
                    role=UserRole.STUDENT,
                    password=PASSWORD,
                )
            add_template(
                session,
                academic.id,
                weekday=0,
                start_time=datetime(2026, 1, 1, 12).time(),
                end_time=datetime(2026, 1, 1, 13).time(),
                slot_minutes=20,
                now=NOW,
            )
            ids = list(session.scalars(text("SELECT id FROM slots ORDER BY starts_at")))
        yield ids
    finally:
        app.dependency_overrides.clear()
        with engine.begin() as connection:
            connection.execute(text("TRUNCATE users CASCADE"))


def _login(email: str) -> TestClient:
    client = TestClient(app)
    login = client.post("/auth/login", data={"email": email, "password": PASSWORD})
    assert login.status_code == 204
    return client


def _run_in_parallel(requests: list[Callable[[], Response]]) -> list[Response]:
    # Tüm istekler sunucuya ulaşmadan hiçbiri kurala geçmez.
    barrier = Barrier(len(requests), timeout=10)

    def now_after_everyone_arrived() -> datetime:
        barrier.wait()
        return NOW

    app.dependency_overrides[utc_now] = now_after_everyone_arrived

    with ThreadPoolExecutor(len(requests)) as pool:
        futures = [pool.submit(request) for request in requests]
        return [future.result() for future in futures]


def _book(client: TestClient, slot_id: int) -> Response:
    return client.post("/student/appointments", data={"slot_id": slot_id})


def _book_in_parallel(requests: list[tuple[str, int]]) -> list[tuple[int, str | None]]:
    responses = _run_in_parallel(
        [partial(_book, _login(email), slot_id) for email, slot_id in requests]
    )
    results = [
        (r.status_code, r.json()["error"]["code"] if r.status_code >= 400 else None)
        for r in responses
    ]
    return sorted(results, key=lambda result: result[0])


def _active_count() -> int:
    with SessionLocal() as session:
        query = select(func.count(Appointment.id)).where(Appointment.status.in_(ACTIVE_STATUSES))
        return session.scalar(query)


def test_two_students_same_slot_one_wins(slot_ids: list[int]) -> None:
    results = _book_in_parallel(
        [("bir@example.edu", slot_ids[0]), ("iki@example.edu", slot_ids[0])]
    )

    assert results == [(201, None), (409, "SLOT_TAKEN")]
    assert _active_count() == 1


def test_parallel_requests_cannot_exceed_active_limit(slot_ids: list[int]) -> None:
    results = _book_in_parallel([("bir@example.edu", slot_id) for slot_id in slot_ids[:3]])

    assert results == [(201, None), (201, None), (422, "ACTIVE_LIMIT_REACHED")]
    assert _active_count() == 2


@pytest.fixture
def held_slot(slot_ids: list[int]) -> tuple[TestClient, TestClient, int, str]:
    """ "bir" slotu tutar; "iki" henüz sırada değildir."""
    app.dependency_overrides[utc_now] = lambda: NOW
    holder, other = _login("bir@example.edu"), _login("iki@example.edu")
    assert _book(holder, slot_ids[0]).status_code == 201
    with SessionLocal() as session:
        appointment_id = session.scalar(select(Appointment.id))
    return holder, other, slot_ids[0], f"/student/appointments/{appointment_id}/cancel"


def _active_owners() -> list[str]:
    with SessionLocal() as session:
        query = (
            select(User.email)
            .join(Appointment, Appointment.student_id == User.id)
            .where(Appointment.status.in_(ACTIVE_STATUSES))
        )
        return list(session.scalars(query))


def _row_count(model: type[WaitlistEntry] | type[Notification]) -> int:
    with SessionLocal() as session:
        return session.scalar(select(func.count(model.id)))


def test_cancel_while_waiting_student_books_same_slot(
    held_slot: tuple[TestClient, TestClient, int, str],
) -> None:
    holder, waiting, slot_id, cancel_url = held_slot
    assert waiting.post(f"/student/slots/{slot_id}/waitlist").status_code == 201

    cancelled, booked = _run_in_parallel(
        [partial(holder.post, cancel_url), partial(_book, waiting, slot_id)]
    )

    # Hangisi önce işlenirse işlensin slot sıradaki öğrenciye bir kez geçer.
    assert cancelled.status_code == 200
    assert booked.status_code == 409
    assert _active_owners() == ["iki@example.edu"]
    assert _row_count(WaitlistEntry) == 0
    assert _row_count(Notification) == 1


def test_joining_during_cancel_never_waits_for_a_free_slot(
    held_slot: tuple[TestClient, TestClient, int, str],
) -> None:
    holder, joining, slot_id, cancel_url = held_slot

    cancelled, joined = _run_in_parallel(
        [
            partial(holder.post, cancel_url),
            partial(joining.post, f"/student/slots/{slot_id}/waitlist"),
        ]
    )

    assert cancelled.status_code == 200
    assert joined.status_code in (201, 422)
    assert _active_owners() == (["iki@example.edu"] if joined.status_code == 201 else [])
    assert _row_count(WaitlistEntry) == 0


def test_viewing_schedule_does_not_wait_for_a_running_cancellation(slot_ids: list[int]) -> None:
    # Eşitleme kullanımdaki slotu kilitlerse iptal ve randevu istekleriyle deadlock oluşabilir.
    assert _book_in_parallel([("bir@example.edu", slot_ids[0])]) == [(201, None)]
    with SessionLocal() as cancelling, SessionLocal() as viewing:
        cancelling.execute(
            text("SELECT id FROM slots WHERE id = :id FOR NO KEY UPDATE"), {"id": slot_ids[0]}
        )
        academic_id = viewing.scalar(select(User.id).where(User.role == UserRole.ACADEMIC))
        viewing.execute(text("SET LOCAL lock_timeout = '2s'"))

        refresh_slots(viewing, academic_id, NOW)


def test_slot_being_booked_survives_template_deletion(slot_ids: list[int]) -> None:
    with SessionLocal() as booking, SessionLocal() as editing:
        # Randevu isteği slotu kilitledi ama henüz commit etmedi.
        booking.execute(
            text("SELECT id FROM slots WHERE id = :id FOR KEY SHARE"), {"id": slot_ids[0]}
        )
        template = editing.scalars(select(AvailabilityTemplate)).one()
        editing.execute(text("SET LOCAL lock_timeout = '2s'"))

        delete_template(editing, template.academic_id, template.id, NOW)
        assert list(editing.scalars(select(Slot.id))) == [slot_ids[0]]

        booking.rollback()
        refresh_slots(editing, template.academic_id, NOW)
        assert list(editing.scalars(select(Slot.id))) == []
