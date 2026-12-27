"""Paralel istekler gerçek ve ayrı veritabanı bağlantılarıyla denenir."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from app.db import SessionLocal, engine
from app.main import app
from app.models import ACTIVE_STATUSES, Appointment, UserRole
from app.services.clock import utc_now
from app.services.schedule import add_template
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


def _book_in_parallel(requests: list[tuple[str, int]]) -> list[tuple[int, str | None]]:
    clients = []
    for email, _ in requests:
        client = TestClient(app)
        login = client.post("/auth/login", data={"email": email, "password": PASSWORD})
        assert login.status_code == 204
        clients.append(client)

    # Tüm istekler sunucuya ulaşmadan hiçbiri kurala geçmez.
    barrier = Barrier(len(requests), timeout=10)

    def now_after_everyone_arrived() -> datetime:
        barrier.wait()
        return NOW

    app.dependency_overrides[utc_now] = now_after_everyone_arrived

    def book(client: TestClient, slot_id: int) -> tuple[int, str | None]:
        response = client.post("/student/appointments", data={"slot_id": slot_id})
        code = response.json()["error"]["code"] if response.status_code >= 400 else None
        return response.status_code, code

    with ThreadPoolExecutor(len(requests)) as pool:
        futures = [
            pool.submit(book, client, slot_id)
            for client, (_, slot_id) in zip(clients, requests, strict=True)
        ]
        return sorted((future.result() for future in futures), key=lambda result: result[0])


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
