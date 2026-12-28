from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app
from app.models import (
    Appointment,
    AppointmentStatus,
    Notification,
    Slot,
    User,
    UserRole,
    WaitlistEntry,
)
from app.services.appointments import set_auto_confirm
from app.services.clock import utc_now
from app.services.schedule import add_template, add_time_off
from tests.integration.conftest import PASSWORD

pytestmark = pytest.mark.integration

MakeUser = Callable[..., User]

# Pazartesi, İstanbul saatiyle 09:00; ilk slot 12:00'de başlar.
NOW = datetime(2026, 12, 28, 6, 0, tzinfo=UTC)

CONFIRMED = AppointmentStatus.CONFIRMED
PENDING = AppointmentStatus.PENDING


def _set_now(moment: datetime) -> None:
    app.dependency_overrides[utc_now] = lambda: moment


@pytest.fixture(autouse=True)
def fixed_now(client: TestClient) -> None:
    _set_now(NOW)


@pytest.fixture
def academic(make_user: MakeUser, db_session: Session) -> User:
    user = make_user(UserRole.ACADEMIC)
    add_template(
        db_session,
        user.id,
        weekday=0,
        start_time=time(12),
        end_time=time(13),
        slot_minutes=20,
        now=NOW,
    )
    return user


@pytest.fixture
def slots(academic: User, db_session: Session) -> list[Slot]:
    return list(db_session.scalars(select(Slot).order_by(Slot.starts_at)))


@pytest.fixture
def holder(make_user: MakeUser) -> User:
    return make_user(UserRole.STUDENT, "tutan@example.edu")


@pytest.fixture
def held(db_session: Session, slots: list[Slot], holder: User) -> Appointment:
    return _add(db_session, slots[0], holder)


def _add(session: Session, slot: Slot, student: User) -> Appointment:
    appointment = Appointment(slot_id=slot.id, student_id=student.id, status=CONFIRMED)
    session.add(appointment)
    session.commit()
    return appointment


def _wait(session: Session, slot: Slot, *students: User) -> None:
    for student in students:
        session.add(WaitlistEntry(slot_id=slot.id, student_id=student.id))
        session.flush()
    session.commit()


def _login(client: TestClient, user: User) -> None:
    response = client.post("/auth/login", data={"email": user.email, "password": PASSWORD})
    assert response.status_code == 204


def _cancel(client: TestClient, holder: User, appointment: Appointment) -> None:
    _login(client, holder)
    assert client.post(f"/student/appointments/{appointment.id}/cancel").status_code == 200


def _active_owner(session: Session, slot: Slot) -> tuple[int, AppointmentStatus] | None:
    query = select(Appointment.student_id, Appointment.status).where(
        Appointment.slot_id == slot.id, Appointment.status.in_((PENDING, CONFIRMED))
    )
    row = session.execute(query).one_or_none()
    return tuple(row) if row else None


def _waiting_ids(session: Session) -> list[int]:
    return list(session.scalars(select(WaitlistEntry.student_id).order_by(WaitlistEntry.id)))


def _error(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def test_join_shows_position_then_leave(
    client: TestClient,
    academic: User,
    slots: list[Slot],
    held: Appointment,
    make_user: MakeUser,
    db_session: Session,
) -> None:
    _wait(db_session, slots[0], make_user(UserRole.STUDENT, "ilk@example.edu"))
    _login(client, make_user(UserRole.STUDENT))
    url = f"/student/slots/{slots[0].id}/waitlist"
    slot_page = ("/student/slots", {"academic_id": academic.id})
    assert url in client.get(slot_page[0], params=slot_page[1]).text

    joined = client.post(url)

    assert joined.status_code == 201
    assert joined.headers["HX-Trigger"] == "appointments-changed"
    assert "2. sıra" in joined.text
    assert "Sıradasınız" in client.get(slot_page[0], params=slot_page[1]).text
    assert _error(client.post(url)) == (409, "DUPLICATE")

    entry_id = db_session.scalar(select(WaitlistEntry.id).order_by(WaitlistEntry.id.desc()))
    left = client.delete(f"/student/waitlist/{entry_id}")
    assert left.status_code == 200
    assert "Bekleme listem" not in left.text
    assert _error(client.delete(f"/student/waitlist/{entry_id}")) == (404, "NOT_FOUND")


def test_only_taken_open_slots_of_others_can_be_waited(
    client: TestClient,
    academic: User,
    slots: list[Slot],
    held: Appointment,
    holder: User,
    db_session: Session,
) -> None:
    _login(client, holder)

    assert _error(client.post(f"/student/slots/{slots[0].id}/waitlist")) == (409, "DUPLICATE")
    assert _error(client.post(f"/student/slots/{slots[1].id}/waitlist")) == (
        422,
        "VALIDATION_ERROR",
    )
    assert _error(client.post("/student/slots/999999/waitlist")) == (404, "NOT_FOUND")
    add_time_off(db_session, academic.id, date(2026, 12, 28), NOW)
    assert _error(client.post(f"/student/slots/{slots[0].id}/waitlist")) == (404, "NOT_FOUND")


def test_banned_student_cannot_join(
    client: TestClient,
    slots: list[Slot],
    held: Appointment,
    make_user: MakeUser,
    db_session: Session,
) -> None:
    student = make_user(UserRole.STUDENT)
    student.banned_until = NOW + timedelta(days=1)
    db_session.commit()
    _login(client, student)

    response = client.post(f"/student/slots/{slots[0].id}/waitlist")

    assert _error(response) == (422, "STUDENT_BANNED")


@pytest.mark.parametrize(("auto", "status"), [(True, CONFIRMED), (False, PENDING)])
def test_cancel_assigns_first_waiting_student_and_notifies(
    client: TestClient,
    academic: User,
    slots: list[Slot],
    held: Appointment,
    holder: User,
    make_user: MakeUser,
    db_session: Session,
    auto: bool,
    status: AppointmentStatus,
) -> None:
    set_auto_confirm(db_session, academic.id, auto)
    first = make_user(UserRole.STUDENT, "ilk@example.edu")
    second = make_user(UserRole.STUDENT, "ikinci@example.edu")
    _wait(db_session, slots[0], first, second)

    _cancel(client, holder, held)

    assert _active_owner(db_session, slots[0]) == (first.id, status)
    assert _waiting_ids(db_session) == [second.id]
    _login(client, first)
    page = client.get("/student").text
    assert "28.12.2026 12:00 görüşmesi" in page
    assert ("onayı bekleniyor" in page) is (status is PENDING)


def test_ineligible_students_are_skipped_but_keep_their_place(
    client: TestClient,
    slots: list[Slot],
    held: Appointment,
    holder: User,
    make_user: MakeUser,
    db_session: Session,
) -> None:
    banned = make_user(UserRole.STUDENT, "cezali@example.edu")
    banned.banned_until = NOW + timedelta(days=1)
    full = make_user(UserRole.STUDENT, "dolu@example.edu")
    for slot in slots[1:3]:
        _add(db_session, slot, full)
    eligible = make_user(UserRole.STUDENT, "uygun@example.edu")
    _wait(db_session, slots[0], banned, full, eligible)

    _cancel(client, holder, held)

    assert _active_owner(db_session, slots[0]) == (eligible.id, PENDING)
    assert _waiting_ids(db_session) == [banned.id, full.id]


@pytest.mark.parametrize(
    ("time_left", "assigned"),
    [(timedelta(hours=2), True), (timedelta(hours=2, seconds=-1), False)],
)
def test_academic_cancel_assigns_until_cancel_deadline(
    client: TestClient,
    academic: User,
    slots: list[Slot],
    held: Appointment,
    make_user: MakeUser,
    db_session: Session,
    time_left: timedelta,
    assigned: bool,
) -> None:
    waiting = make_user(UserRole.STUDENT)
    _wait(db_session, slots[0], waiting)
    _login(client, academic)
    _set_now(slots[0].starts_at - time_left)

    response = client.post(f"/academic/appointments/{held.id}/status", data={"status": "CANCELLED"})

    assert response.status_code == 200
    expected = (waiting.id, PENDING) if assigned else None
    assert _active_owner(db_session, slots[0]) == expected
    assert _waiting_ids(db_session) == ([] if assigned else [waiting.id])


def test_closed_slot_is_not_assigned(
    client: TestClient,
    academic: User,
    slots: list[Slot],
    held: Appointment,
    holder: User,
    make_user: MakeUser,
    db_session: Session,
) -> None:
    _wait(db_session, slots[0], make_user(UserRole.STUDENT))
    add_time_off(db_session, academic.id, date(2026, 12, 28), NOW)

    _cancel(client, holder, held)

    assert _active_owner(db_session, slots[0]) is None
    assert db_session.scalar(select(Notification.id)) is None


def test_booking_freed_slot_removes_own_waitlist_entry(
    client: TestClient, slots: list[Slot], make_user: MakeUser, db_session: Session
) -> None:
    student = make_user(UserRole.STUDENT)
    _wait(db_session, slots[0], student)
    _login(client, student)

    response = client.post("/student/appointments", data={"slot_id": slots[0].id})

    assert response.status_code == 201
    assert _waiting_ids(db_session) == []


def test_notification_is_read_only_by_owner(
    client: TestClient, make_user: MakeUser, db_session: Session
) -> None:
    owner = make_user(UserRole.STUDENT)
    notification = Notification(user_id=owner.id, message="Deneme bildirimi")
    db_session.add(notification)
    db_session.commit()
    url = f"/student/notifications/{notification.id}/read"

    _login(client, make_user(UserRole.STUDENT, "baska@example.edu"))
    assert _error(client.post(url)) == (404, "NOT_FOUND")

    _login(client, owner)
    assert "Deneme bildirimi" in client.get("/student").text
    response = client.post(url)
    assert response.status_code == 200
    assert "Deneme bildirimi" not in response.text
    assert notification.read_at == NOW


def test_calendar_download(
    client: TestClient,
    held: Appointment,
    holder: User,
    make_user: MakeUser,
) -> None:
    url = f"/student/appointments/{held.id}/calendar.ics"
    _login(client, holder)
    assert url in client.get("/student").text

    response = client.get(url)

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/calendar; charset=utf-8"
    assert f'filename="randevu-{held.id}.ics"' in response.headers["content-disposition"]
    assert "DTSTART:20261228T090000Z" in response.text

    assert client.post(f"/student/appointments/{held.id}/cancel").status_code == 200
    assert _error(client.get(url)) == (422, "VALIDATION_ERROR")
    _login(client, make_user(UserRole.STUDENT, "baska@example.edu"))
    assert _error(client.get(url)) == (404, "NOT_FOUND")


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/student/slots/1/waitlist"),
        ("DELETE", "/student/waitlist/1"),
        ("POST", "/student/notifications/1/read"),
        ("GET", "/student/appointments/1/calendar.ics"),
    ],
)
def test_endpoints_require_student(
    client: TestClient, make_user: MakeUser, method: str, path: str
) -> None:
    assert client.request(method, path).status_code == 401
    _login(client, make_user(UserRole.ACADEMIC))
    assert client.request(method, path).status_code == 403
