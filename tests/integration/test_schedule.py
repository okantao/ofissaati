from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app
from app.models import (
    Appointment,
    AppointmentStatus,
    AvailabilityTemplate,
    Holiday,
    Slot,
    TimeOff,
    User,
    UserRole,
    WaitlistEntry,
)
from app.services.clock import local_day, utc_now
from app.services.schedule import (
    add_holiday,
    add_template,
    add_time_off,
    is_slot_open,
    refresh_slots,
    slot_options_by_day,
)
from app.templating import local_time

pytestmark = pytest.mark.integration

LoginAs = Callable[[UserRole], User]
MakeUser = Callable[..., User]

# Pazartesi, İstanbul saatiyle 09:00.
NOW = datetime(2026, 12, 28, 6, 0, tzinfo=UTC)
MONDAY = date(2026, 12, 28)
NEXT_MONDAY = date(2027, 1, 4)
TEMPLATE = {"weekday": "0", "start_time": "10:00", "end_time": "11:00", "slot_minutes": "20"}


@pytest.fixture(autouse=True)
def fixed_now(client: TestClient) -> None:
    # client fixture'ı bittiğinde tüm override'ları temizler.
    app.dependency_overrides[utc_now] = lambda: NOW


@pytest.fixture
def academic(login_as: LoginAs) -> User:
    return login_as(UserRole.ACADEMIC)


def _slots(session: Session, academic: User) -> list[Slot]:
    query = select(Slot).where(Slot.academic_id == academic.id).order_by(Slot.starts_at)
    return list(session.scalars(query))


def _slot_days(session: Session, academic: User) -> set[date]:
    return {local_day(slot.starts_at) for slot in _slots(session, academic)}


def _add_template(client: TestClient, **overrides: str) -> None:
    assert client.post("/academic/templates", data=TEMPLATE | overrides).status_code == 201


def test_template_opens_slots_for_two_weeks(
    client: TestClient, academic: User, db_session: Session
) -> None:
    response = client.post("/academic/templates", data=TEMPLATE)

    assert response.status_code == 201
    assert "10:00–10:20" in response.text
    assert "28.12.2026 Pazartesi" in response.text
    assert len(_slots(db_session, academic)) == 6
    assert _slot_days(db_session, academic) == {MONDAY, NEXT_MONDAY}


def test_past_hours_of_today_are_not_opened(
    client: TestClient, academic: User, db_session: Session
) -> None:
    _add_template(client, start_time="08:00", end_time="10:00", slot_minutes="60")

    todays = [s for s in _slots(db_session, academic) if local_day(s.starts_at) == MONDAY]

    # 08:00 geçti, 09:00 tam şu an başlıyor; ikisi de açılmaz.
    assert todays == []


def test_overlapping_template_is_conflict(client: TestClient, academic: User) -> None:
    _add_template(client)

    response = client.post(
        "/academic/templates", data=TEMPLATE | {"start_time": "10:30", "end_time": "12:00"}
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "TEMPLATE_OVERLAP"


def test_adjacent_and_other_day_templates_are_allowed(client: TestClient, academic: User) -> None:
    _add_template(client)
    _add_template(client, start_time="11:00", end_time="12:00")
    _add_template(client, weekday="1")


@pytest.mark.parametrize(
    "overrides",
    [
        {"weekday": "7"},
        {"slot_minutes": "0"},
        {"slot_minutes": "121"},
        {"start_time": "11:00", "end_time": "10:00"},
        {"end_time": "10:10"},
        {"start_time": "10:00Z"},
    ],
)
def test_invalid_template_is_rejected(
    client: TestClient, academic: User, overrides: dict[str, str]
) -> None:
    response = client.post("/academic/templates", data=TEMPLATE | overrides)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_deleting_template_removes_its_slots(
    client: TestClient, academic: User, db_session: Session
) -> None:
    _add_template(client)
    template_id = db_session.scalar(select(AvailabilityTemplate.id))

    assert client.delete(f"/academic/templates/{template_id}").status_code == 200
    assert _slots(db_session, academic) == []


def test_time_off_closes_the_day_and_deleting_reopens_it(
    client: TestClient, academic: User, db_session: Session
) -> None:
    _add_template(client)

    response = client.post("/academic/time-offs", data={"day": "2026-12-28"})
    assert response.status_code == 201
    assert _slot_days(db_session, academic) == {NEXT_MONDAY}

    time_off_id = db_session.scalar(select(TimeOff.id))
    assert client.delete(f"/academic/time-offs/{time_off_id}").status_code == 200
    assert _slot_days(db_session, academic) == {MONDAY, NEXT_MONDAY}


def test_time_off_rejects_duplicate_and_past_day(client: TestClient, academic: User) -> None:
    client.post("/academic/time-offs", data={"day": "2026-12-31"})

    duplicate = client.post("/academic/time-offs", data={"day": "2026-12-31"})
    past = client.post("/academic/time-offs", data={"day": "2026-12-27"})

    assert (duplicate.status_code, duplicate.json()["error"]["code"]) == (409, "DUPLICATE")
    assert (past.status_code, past.json()["error"]["code"]) == (422, "VALIDATION_ERROR")


def test_academic_cannot_delete_records_of_another(
    client: TestClient, academic: User, make_user: MakeUser, db_session: Session
) -> None:
    other = make_user(UserRole.ACADEMIC, "diger@example.edu")
    template = add_template(
        db_session,
        other.id,
        weekday=0,
        start_time=datetime(2026, 1, 1, 10).time(),
        end_time=datetime(2026, 1, 1, 11).time(),
        slot_minutes=20,
        now=NOW,
    )
    time_off = add_time_off(db_session, other.id, date(2026, 12, 31), NOW)

    assert client.delete(f"/academic/templates/{template.id}").status_code == 404
    assert client.delete(f"/academic/time-offs/{time_off.id}").status_code == 404
    assert len(_slots(db_session, other)) == 6


@pytest.mark.parametrize("role", [UserRole.STUDENT, UserRole.ADMIN])
def test_only_academics_edit_schedules(
    client: TestClient, login_as: LoginAs, role: UserRole
) -> None:
    login_as(role)

    assert client.post("/academic/templates", data=TEMPLATE).status_code == 403
    assert client.delete("/academic/templates/1").status_code == 403
    assert client.post("/academic/time-offs", data={"day": "2026-12-31"}).status_code == 403
    assert client.delete("/academic/time-offs/1").status_code == 403


def test_page_view_extends_the_horizon(
    client: TestClient, academic: User, db_session: Session
) -> None:
    _add_template(client)
    app.dependency_overrides[utc_now] = lambda: NOW + timedelta(days=7)

    page = client.get("/academic")

    assert page.status_code == 200
    assert "11.01.2027 Pazartesi" in page.text
    assert _slot_days(db_session, academic) == {MONDAY, NEXT_MONDAY, date(2027, 1, 11)}


def test_refresh_is_idempotent(client: TestClient, academic: User, db_session: Session) -> None:
    _add_template(client)
    before = [slot.id for slot in _slots(db_session, academic)]

    refresh_slots(db_session, academic.id, NOW)

    assert [slot.id for slot in _slots(db_session, academic)] == before


@pytest.mark.parametrize("usage", ["appointment", "waitlist"])
def test_used_slot_survives_schedule_change(
    client: TestClient, academic: User, make_user: MakeUser, db_session: Session, usage: str
) -> None:
    _add_template(client)
    student = make_user(UserRole.STUDENT)
    used = _slots(db_session, academic)[0]
    if usage == "appointment":
        row = Appointment(
            slot_id=used.id, student_id=student.id, status=AppointmentStatus.CONFIRMED
        )
    else:
        row = WaitlistEntry(slot_id=used.id, student_id=student.id)
    db_session.add(row)
    db_session.flush()
    template_id = db_session.scalar(select(AvailabilityTemplate.id))

    client.delete(f"/academic/templates/{template_id}")
    assert [slot.id for slot in _slots(db_session, academic)] == [used.id]

    # Yeni süreyle 10:00 ve 10:15 slotları korunan 10:00–10:20 ile çakışır, açılmaz.
    _add_template(client, slot_minutes="15")
    todays = [s for s in _slots(db_session, academic) if local_day(s.starts_at) == MONDAY]
    assert [(s.starts_at.minute, s.ends_at.minute) for s in todays] == [(0, 20), (30, 45), (45, 0)]


def _use_first_slot(
    session: Session, academic: User, student: User, status: AppointmentStatus
) -> Slot:
    slot = _slots(session, academic)[0]
    session.add(Appointment(slot_id=slot.id, student_id=student.id, status=status))
    session.flush()
    return slot


def _replace_template(client: TestClient, session: Session, **overrides: str) -> None:
    template_id = session.scalar(select(AvailabilityTemplate.id))
    assert client.delete(f"/academic/templates/{template_id}").status_code == 200
    _add_template(client, **overrides)


def _open_times(session: Session, academic: User) -> list[str]:
    """Öğrencinin ilk pazartesi için gördüğü slotlar."""
    days = slot_options_by_day(session, academic.id, student_id=0, now=NOW)
    return [
        f"{local_time(slot.starts_at, '%H:%M')}-{local_time(slot.ends_at, '%H:%M')}"
        for day, slots in days
        if day == MONDAY
        for slot in slots
    ]


def test_cancelled_slot_does_not_block_new_slots(
    client: TestClient, academic: User, make_user: MakeUser, db_session: Session
) -> None:
    _add_template(client)
    student = make_user(UserRole.STUDENT)
    _use_first_slot(db_session, academic, student, AppointmentStatus.CANCELLED)

    _replace_template(client, db_session, slot_minutes="30")

    assert _open_times(db_session, academic) == ["10:00-10:30", "10:30-11:00"]


def test_reopened_slot_stays_closed_while_it_overlaps_a_booking(
    client: TestClient, academic: User, make_user: MakeUser, db_session: Session
) -> None:
    _add_template(client, start_time="10:10")
    student = make_user(UserRole.STUDENT)
    old = _use_first_slot(db_session, academic, student, AppointmentStatus.CANCELLED)
    _replace_template(client, db_session, slot_minutes="30")
    booked = _use_first_slot(db_session, academic, student, AppointmentStatus.CONFIRMED)

    # İlk şablona dönülür: 10:10–10:30 yeniden istenir ama 10:00–10:30 randevusuyla çakışır.
    _replace_template(client, db_session, start_time="10:10")

    assert booked.starts_at < old.ends_at
    assert not is_slot_open(db_session, old, NOW)
    assert _open_times(db_session, academic) == ["10:30-10:50"]


def test_holiday_closes_the_day_for_every_academic(
    client: TestClient, login_as: LoginAs, make_user: MakeUser, db_session: Session
) -> None:
    login_as(UserRole.ACADEMIC)
    _add_template(client)
    login_as(UserRole.ADMIN)

    response = client.post(
        "/admin/holidays", data={"day": "2026-12-28", "name": "<b>Deneme</b> tatili"}
    )

    assert response.status_code == 201
    assert "&lt;b&gt;Deneme" in response.text
    assert {local_day(s.starts_at) for s in db_session.scalars(select(Slot))} == {NEXT_MONDAY}

    holiday_id = db_session.scalar(select(Holiday.id))
    assert client.delete(f"/admin/holidays/{holiday_id}").status_code == 200
    assert {local_day(s.starts_at) for s in db_session.scalars(select(Slot))} == {
        MONDAY,
        NEXT_MONDAY,
    }


def test_holiday_errors(client: TestClient, login_as: LoginAs, db_session: Session) -> None:
    login_as(UserRole.ADMIN)
    add_holiday(db_session, day=date(2027, 1, 1), name="Yılbaşı", now=NOW)

    assert "01.01.2027 Cuma · Yılbaşı" in client.get("/admin").text
    duplicate = client.post("/admin/holidays", data={"day": "2027-01-01", "name": "Tekrar"})
    past = client.post("/admin/holidays", data={"day": "2026-12-27", "name": "Dün"})
    assert (duplicate.status_code, duplicate.json()["error"]["code"]) == (409, "DUPLICATE")
    assert past.status_code == 422
    assert client.delete("/admin/holidays/999999").status_code == 404
    assert client.delete("/admin/holidays/99999999999").status_code == 422


@pytest.mark.parametrize("role", [UserRole.STUDENT, UserRole.ACADEMIC])
def test_only_admin_manages_holidays(client: TestClient, login_as: LoginAs, role: UserRole) -> None:
    login_as(role)

    data = {"day": "2027-01-01", "name": "Yılbaşı"}
    assert client.post("/admin/holidays", data=data).status_code == 403
    assert client.delete("/admin/holidays/1").status_code == 403
