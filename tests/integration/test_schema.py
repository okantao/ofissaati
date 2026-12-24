from datetime import UTC, date, datetime, time, timedelta

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import Base
from app.models import (
    Appointment,
    AppointmentStatus,
    AvailabilityTemplate,
    Slot,
    TimeOff,
    User,
    UserRole,
    WaitlistEntry,
)

pytestmark = pytest.mark.integration

STARTS_AT = datetime(2026, 12, 28, 7, 0, tzinfo=UTC)


def _add_user(session: Session, email: str, role: UserRole) -> User:
    user = User(email=email, password_hash="hash", full_name="Test Kullanıcı", role=role)
    session.add(user)
    session.flush()
    return user


@pytest.fixture
def student(db_session: Session) -> User:
    return _add_user(db_session, "ogrenci@example.edu", UserRole.STUDENT)


@pytest.fixture
def academic(db_session: Session) -> User:
    return _add_user(db_session, "hoca@example.edu", UserRole.ACADEMIC)


@pytest.fixture
def slot(db_session: Session, academic: User) -> Slot:
    slot = Slot(
        academic_id=academic.id, starts_at=STARTS_AT, ends_at=STARTS_AT + timedelta(minutes=20)
    )
    db_session.add(slot)
    db_session.flush()
    return slot


def _assert_violates(session: Session, constraint: str, row: Base) -> None:
    session.add(row)
    with pytest.raises(IntegrityError) as caught:
        session.flush()
    assert caught.value.orig.diag.constraint_name == constraint


def test_migrations_match_models(migrated_db: Config) -> None:
    command.check(migrated_db)


@pytest.mark.parametrize("first", [AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED])
@pytest.mark.parametrize("second", [AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED])
def test_slot_rejects_second_active_appointment(
    db_session: Session,
    slot: Slot,
    student: User,
    first: AppointmentStatus,
    second: AppointmentStatus,
) -> None:
    other = _add_user(db_session, "diger@example.edu", UserRole.STUDENT)
    db_session.add(Appointment(slot_id=slot.id, student_id=student.id, status=first))
    db_session.flush()

    _assert_violates(
        db_session,
        "uq_appointments_active_slot",
        Appointment(slot_id=slot.id, student_id=other.id, status=second),
    )


def test_cancelled_appointment_frees_the_slot(
    db_session: Session, slot: Slot, student: User
) -> None:
    for status in (
        AppointmentStatus.CANCELLED,
        AppointmentStatus.CANCELLED,
        AppointmentStatus.PENDING,
    ):
        db_session.add(Appointment(slot_id=slot.id, student_id=student.id, status=status))

    db_session.flush()


def test_same_slot_cannot_be_generated_twice(db_session: Session, slot: Slot) -> None:
    duplicate = Slot(academic_id=slot.academic_id, starts_at=slot.starts_at, ends_at=slot.ends_at)

    _assert_violates(db_session, "uq_slots_academic_id_starts_at", duplicate)


def test_student_joins_a_waitlist_once(db_session: Session, slot: Slot, student: User) -> None:
    db_session.add(WaitlistEntry(slot_id=slot.id, student_id=student.id))
    db_session.flush()

    _assert_violates(
        db_session,
        "uq_waitlist_entries_slot_id_student_id",
        WaitlistEntry(slot_id=slot.id, student_id=student.id),
    )


def test_time_off_is_unique_per_day(db_session: Session, academic: User) -> None:
    day = date(2026, 12, 31)
    db_session.add(TimeOff(academic_id=academic.id, day=day))
    db_session.flush()

    _assert_violates(
        db_session, "uq_time_offs_academic_id_day", TimeOff(academic_id=academic.id, day=day)
    )


def test_email_must_be_lowercase(db_session: Session) -> None:
    user = User(
        email="Hoca@example.edu", password_hash="hash", full_name="Hoca", role=UserRole.ACADEMIC
    )

    _assert_violates(db_session, "ck_users_email_lowercase", user)


@pytest.mark.parametrize(
    ("overrides", "constraint"),
    [
        ({"weekday": 7}, "ck_availability_templates_weekday_range"),
        ({"end_time": time(9, 0)}, "ck_availability_templates_time_order"),
        ({"slot_minutes": 0}, "ck_availability_templates_slot_minutes_positive"),
    ],
)
def test_template_rejects_invalid_ranges(
    db_session: Session, academic: User, overrides: dict[str, object], constraint: str
) -> None:
    values = {
        "weekday": 0,
        "start_time": time(10, 0),
        "end_time": time(12, 0),
        "slot_minutes": 20,
    } | overrides

    _assert_violates(
        db_session, constraint, AvailabilityTemplate(academic_id=academic.id, **values)
    )


def test_timestamps_keep_their_instant(db_session: Session, slot: Slot) -> None:
    db_session.expire(slot)

    assert slot.starts_at == STARTS_AT
    assert slot.starts_at.tzinfo is not None
