from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app
from app.models import Appointment, AppointmentStatus, Slot, User, UserRole
from app.services.appointments import set_auto_confirm
from app.services.clock import utc_now
from app.services.schedule import add_template, add_time_off
from tests.integration.conftest import PASSWORD

pytestmark = pytest.mark.integration

LoginAs = Callable[[UserRole], User]
MakeUser = Callable[..., User]

# Pazartesi, İstanbul saatiyle 09:00; ilk slot 12:00'de başlar.
NOW = datetime(2026, 12, 28, 6, 0, tzinfo=UTC)
AFTER_FIRST_SLOT = NOW + timedelta(hours=3, minutes=10)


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


def _login(client: TestClient, user: User) -> None:
    response = client.post("/auth/login", data={"email": user.email, "password": PASSWORD})
    assert response.status_code == 204


def _add(
    session: Session,
    slot: Slot,
    student: User,
    status: AppointmentStatus = AppointmentStatus.CONFIRMED,
) -> Appointment:
    appointment = Appointment(slot_id=slot.id, student_id=student.id, status=status)
    session.add(appointment)
    session.commit()
    return appointment


def _error(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


@pytest.mark.parametrize(
    ("auto", "status"),
    [(False, AppointmentStatus.PENDING), (True, AppointmentStatus.CONFIRMED)],
)
def test_booking_status_follows_approval_mode(
    client: TestClient,
    academic: User,
    slots: list[Slot],
    login_as: LoginAs,
    db_session: Session,
    auto: bool,
    status: AppointmentStatus,
) -> None:
    set_auto_confirm(db_session, academic.id, auto)
    login_as(UserRole.STUDENT)

    response = client.post("/student/appointments", data={"slot_id": slots[0].id})

    assert response.status_code == 201
    assert response.headers["HX-Trigger"] == "appointments-changed"
    assert "28.12.2026 12:00–12:20" in response.text
    assert db_session.scalar(select(Appointment.status)) is status


def test_student_page_lists_academics_and_free_slots(
    client: TestClient,
    academic: User,
    slots: list[Slot],
    login_as: LoginAs,
    make_user: MakeUser,
    db_session: Session,
) -> None:
    _add(db_session, slots[0], make_user(UserRole.STUDENT, "baska@example.edu"))
    login_as(UserRole.STUDENT)

    assert academic.full_name in client.get("/student").text
    page = client.get("/student/slots", params={"academic_id": academic.id})

    assert page.status_code == 200
    assert f'value="{slots[0].id}"' not in page.text
    assert f'value="{slots[1].id}"' in page.text


def test_slots_of_unknown_academic_is_not_found(client: TestClient, login_as: LoginAs) -> None:
    student = login_as(UserRole.STUDENT)

    assert client.get("/student/slots", params={"academic_id": student.id}).status_code == 404
    assert client.get("/student/slots").status_code == 422


def test_taken_slot_is_conflict_and_reopens_after_cancel(
    client: TestClient,
    slots: list[Slot],
    login_as: LoginAs,
    make_user: MakeUser,
    db_session: Session,
) -> None:
    other = make_user(UserRole.STUDENT, "baska@example.edu")
    taken = _add(db_session, slots[0], other)
    student = login_as(UserRole.STUDENT)

    response = client.post("/student/appointments", data={"slot_id": slots[0].id})
    assert _error(response) == (409, "SLOT_TAKEN")

    _login(client, other)
    assert client.post(f"/student/appointments/{taken.id}/cancel").status_code == 200
    _login(client, student)
    response = client.post("/student/appointments", data={"slot_id": slots[0].id})
    assert response.status_code == 201


def test_past_and_unknown_slots_cannot_be_booked(
    client: TestClient, slots: list[Slot], login_as: LoginAs
) -> None:
    login_as(UserRole.STUDENT)
    _set_now(AFTER_FIRST_SLOT)

    past = client.post("/student/appointments", data={"slot_id": slots[0].id})
    unknown = client.post("/student/appointments", data={"slot_id": 999999})

    assert _error(past) == (404, "NOT_FOUND")
    assert _error(unknown) == (404, "NOT_FOUND")
    assert client.post("/student/appointments", data={"slot_id": "x"}).status_code == 422


def test_cancelled_slot_on_time_off_day_stays_closed(
    client: TestClient,
    academic: User,
    slots: list[Slot],
    login_as: LoginAs,
    db_session: Session,
) -> None:
    student = login_as(UserRole.STUDENT)
    _add(db_session, slots[0], student, AppointmentStatus.CANCELLED)
    add_time_off(db_session, academic.id, date(2026, 12, 28), NOW)
    assert db_session.scalar(select(Slot.id).where(Slot.id == slots[0].id)) is not None

    page = client.get("/student/slots", params={"academic_id": academic.id})
    response = client.post("/student/appointments", data={"slot_id": slots[0].id})

    assert "28.12.2026" not in page.text
    assert response.status_code == 404


def test_third_active_appointment_is_rejected(
    client: TestClient, slots: list[Slot], login_as: LoginAs
) -> None:
    login_as(UserRole.STUDENT)
    for slot in slots[:2]:
        response = client.post("/student/appointments", data={"slot_id": slot.id})
        assert response.status_code == 201

    response = client.post("/student/appointments", data={"slot_id": slots[2].id})

    assert _error(response) == (422, "ACTIVE_LIMIT_REACHED")


def test_cancel_after_deadline_is_rejected(
    client: TestClient, slots: list[Slot], login_as: LoginAs, db_session: Session
) -> None:
    appointment = _add(db_session, slots[0], login_as(UserRole.STUDENT))
    url = f"/student/appointments/{appointment.id}/cancel"
    assert url in client.get("/student").text
    _set_now(NOW + timedelta(hours=1, minutes=1))

    assert _error(client.post(url)) == (422, "CANCEL_DEADLINE_PASSED")
    assert url not in client.get("/student").text
    db_session.refresh(appointment)
    assert appointment.status is AppointmentStatus.CONFIRMED


def test_cancelling_twice_is_invalid_transition(
    client: TestClient, slots: list[Slot], login_as: LoginAs, db_session: Session
) -> None:
    appointment = _add(db_session, slots[0], login_as(UserRole.STUDENT))
    url = f"/student/appointments/{appointment.id}/cancel"

    assert client.post(url).status_code == 200
    assert _error(client.post(url)) == (422, "INVALID_TRANSITION")


def test_student_sees_and_cancels_only_own_appointments(
    client: TestClient,
    slots: list[Slot],
    login_as: LoginAs,
    make_user: MakeUser,
    db_session: Session,
) -> None:
    appointment = _add(db_session, slots[0], make_user(UserRole.STUDENT, "baska@example.edu"))
    login_as(UserRole.STUDENT)

    assert "Henüz randevunuz yok." in client.get("/student").text
    assert client.post(f"/student/appointments/{appointment.id}/cancel").status_code == 404


def test_academic_confirms_then_completes(
    client: TestClient,
    academic: User,
    slots: list[Slot],
    make_user: MakeUser,
    db_session: Session,
) -> None:
    student = make_user(UserRole.STUDENT)
    appointment = _add(db_session, slots[0], student, AppointmentStatus.PENDING)
    _login(client, academic)
    url = f"/academic/appointments/{appointment.id}/status"

    assert "Onay bekliyor" in client.get("/academic").text
    confirmed = client.post(url, data={"status": "CONFIRMED"})
    assert confirmed.status_code == 200
    assert "Onaylandı" in confirmed.text
    assert _error(client.post(url, data={"status": "COMPLETED"})) == (422, "VALIDATION_ERROR")

    _set_now(AFTER_FIRST_SLOT)
    assert client.post(url, data={"status": "COMPLETED"}).status_code == 200
    assert _error(client.post(url, data={"status": "NO_SHOW"})) == (422, "INVALID_TRANSITION")


def test_academic_cannot_change_appointment_of_another(
    client: TestClient,
    slots: list[Slot],
    make_user: MakeUser,
    db_session: Session,
) -> None:
    appointment = _add(db_session, slots[0], make_user(UserRole.STUDENT))
    _login(client, make_user(UserRole.ACADEMIC, "diger@example.edu"))

    url = f"/academic/appointments/{appointment.id}/status"
    assert client.post(url, data={"status": "CANCELLED"}).status_code == 404


def test_third_no_show_bans_student_for_a_week(
    client: TestClient,
    academic: User,
    slots: list[Slot],
    make_user: MakeUser,
    db_session: Session,
) -> None:
    student = make_user(UserRole.STUDENT)
    todays = [_add(db_session, slot, student) for slot in slots[:3]]
    after_all = NOW + timedelta(hours=5)
    _set_now(after_all)
    _login(client, academic)

    for index, appointment in enumerate(todays, start=1):
        url = f"/academic/appointments/{appointment.id}/status"
        assert client.post(url, data={"status": "NO_SHOW"}).status_code == 200
        db_session.refresh(student)
        assert (student.banned_until is not None) is (index == 3)
    assert student.banned_until == after_all + timedelta(days=7)

    _login(client, student)
    response = client.post("/student/appointments", data={"slot_id": slots[3].id})
    assert _error(response) == (422, "STUDENT_BANNED")


def test_academic_switches_approval_mode(client: TestClient, academic: User) -> None:
    _login(client, academic)

    assert "Otomatik onaya geç" in client.get("/academic").text
    response = client.post("/academic/settings", data={"auto_confirm": "true"})
    assert response.status_code == 200
    assert "Manuel onaya geç" in response.text
    assert client.post("/academic/settings", data={"auto_confirm": "belki"}).status_code == 422


@pytest.mark.parametrize(
    ("role", "method", "path"),
    [
        (UserRole.ACADEMIC, "GET", "/student/slots?academic_id=1"),
        (UserRole.ACADEMIC, "POST", "/student/appointments"),
        (UserRole.ADMIN, "POST", "/student/appointments/1/cancel"),
        (UserRole.STUDENT, "POST", "/academic/appointments/1/status"),
        (UserRole.STUDENT, "POST", "/academic/settings"),
    ],
)
def test_endpoints_check_role(
    client: TestClient, login_as: LoginAs, role: UserRole, method: str, path: str
) -> None:
    assert client.request(method, path).status_code == 401
    login_as(role)
    assert client.request(method, path).status_code == 403
