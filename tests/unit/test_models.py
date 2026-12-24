from app.models import ACTIVE_STATUSES, Appointment, AppointmentStatus


def test_only_pending_and_confirmed_are_active() -> None:
    assert set(ACTIVE_STATUSES) == {AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED}


def test_active_slot_index_is_partial_and_unique() -> None:
    index = next(
        i for i in Appointment.__table__.indexes if i.name == "uq_appointments_active_slot"
    )

    assert index.unique
    condition = str(index.dialect_options["postgresql"]["where"])
    assert condition == "status IN ('PENDING', 'CONFIRMED')"
