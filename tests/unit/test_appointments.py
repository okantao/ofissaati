from datetime import UTC, datetime, timedelta
from itertools import product

import pytest

from app.models import Appointment, AppointmentStatus
from app.services import errors
from app.services.appointments import (
    InvalidTransition,
    check_academic_change,
    check_can_book,
    check_student_cancel,
    transition,
    triggers_ban,
)

NOW = datetime(2026, 12, 28, 6, 0, tzinfo=UTC)
PAST = NOW - timedelta(hours=1)
FUTURE = NOW + timedelta(hours=1)

PENDING = AppointmentStatus.PENDING
CONFIRMED = AppointmentStatus.CONFIRMED
COMPLETED = AppointmentStatus.COMPLETED
NO_SHOW = AppointmentStatus.NO_SHOW
CANCELLED = AppointmentStatus.CANCELLED

VALID = {
    (PENDING, CONFIRMED),
    (PENDING, CANCELLED),
    (CONFIRMED, COMPLETED),
    (CONFIRMED, NO_SHOW),
    (CONFIRMED, CANCELLED),
}


@pytest.mark.parametrize(("source", "target"), list(product(AppointmentStatus, repeat=2)))
def test_every_transition_pair(source: AppointmentStatus, target: AppointmentStatus) -> None:
    appointment = Appointment(status=source)

    if (source, target) in VALID:
        transition(appointment, target)
        assert appointment.status is target
    else:
        with pytest.raises(InvalidTransition) as caught:
            transition(appointment, target)
        assert (caught.value.code, caught.value.status_code) == (errors.INVALID_TRANSITION, 422)
        assert appointment.status is source


def test_active_limit() -> None:
    check_can_book(None, 1, NOW)

    with pytest.raises(errors.AppError) as caught:
        check_can_book(None, 2, NOW)
    assert caught.value.code == errors.ACTIVE_LIMIT_REACHED


def test_ban_blocks_until_it_ends() -> None:
    with pytest.raises(errors.AppError) as caught:
        check_can_book(NOW + timedelta(seconds=1), 0, NOW)
    assert caught.value.code == errors.STUDENT_BANNED

    check_can_book(NOW, 0, NOW)


def test_cancel_deadline_boundary() -> None:
    check_student_cancel(NOW + timedelta(hours=2), NOW)

    with pytest.raises(errors.AppError) as caught:
        check_student_cancel(NOW + timedelta(hours=2, seconds=-1), NOW)
    assert caught.value.code == errors.CANCEL_DEADLINE_PASSED


@pytest.mark.parametrize(
    ("status", "target", "starts_at", "allowed"),
    [
        (PENDING, CONFIRMED, FUTURE, True),
        (PENDING, CONFIRMED, PAST, False),
        (PENDING, CANCELLED, FUTURE, True),
        (PENDING, CANCELLED, PAST, True),
        (CONFIRMED, CANCELLED, FUTURE, True),
        (CONFIRMED, CANCELLED, PAST, False),
        (CONFIRMED, COMPLETED, FUTURE, False),
        (CONFIRMED, COMPLETED, NOW, True),
        (CONFIRMED, NO_SHOW, FUTURE, False),
        (CONFIRMED, NO_SHOW, PAST, True),
    ],
)
def test_academic_change_depends_on_time(
    status: AppointmentStatus, target: AppointmentStatus, starts_at: datetime, allowed: bool
) -> None:
    if allowed:
        check_academic_change(status, target, starts_at, NOW)
    else:
        with pytest.raises(errors.AppError) as caught:
            check_academic_change(status, target, starts_at, NOW)
        assert caught.value.code == errors.VALIDATION_ERROR


@pytest.mark.parametrize(
    ("count", "banned"), [(0, False), (1, False), (2, False), (3, True), (4, False), (6, True)]
)
def test_every_third_no_show_triggers_ban(count: int, banned: bool) -> None:
    assert triggers_ban(count) is banned
