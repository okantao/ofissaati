from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import (
    BAN_DAYS,
    CANCEL_DEADLINE_HOURS,
    MAX_ACTIVE_APPOINTMENTS,
    NO_SHOW_LIMIT,
)
from app.models import (
    ACTIVE_STATUSES,
    AcademicProfile,
    Appointment,
    AppointmentStatus,
    Slot,
    User,
    WaitlistEntry,
)
from app.services import errors, notifications
from app.services.schedule import is_slot_open

ACTIVE_SLOT_INDEX: Final = "uq_appointments_active_slot"

ALLOWED_TRANSITIONS: Final[Mapping[AppointmentStatus, frozenset[AppointmentStatus]]] = {
    AppointmentStatus.PENDING: frozenset(
        {AppointmentStatus.CONFIRMED, AppointmentStatus.CANCELLED}
    ),
    AppointmentStatus.CONFIRMED: frozenset(
        {AppointmentStatus.COMPLETED, AppointmentStatus.NO_SHOW, AppointmentStatus.CANCELLED}
    ),
    AppointmentStatus.COMPLETED: frozenset(),
    AppointmentStatus.NO_SHOW: frozenset(),
    AppointmentStatus.CANCELLED: frozenset(),
}


class InvalidTransition(errors.AppError):
    def __init__(self) -> None:
        super().__init__(errors.INVALID_TRANSITION, "Randevunun durumu bu işleme uygun değil.", 422)


@dataclass(frozen=True)
class AppointmentItem:
    """Ekranda gösterilen randevu; `actions` kullanıcının şu an yapabileceği geçişlerdir."""

    id: int
    starts_at: datetime
    ends_at: datetime
    person: str
    status: AppointmentStatus
    actions: tuple[AppointmentStatus, ...]


def transition(appointment: Appointment, target: AppointmentStatus) -> None:
    """Durum alanını değiştiren tek yer."""
    if target not in ALLOWED_TRANSITIONS[appointment.status]:
        raise InvalidTransition
    appointment.status = target


def check_can_book(banned_until: datetime | None, active_count: int, now: datetime) -> None:
    if banned_until is not None and banned_until > now:
        raise errors.AppError(
            errors.STUDENT_BANNED,
            f"{NO_SHOW_LIMIT} randevuya gelmediğiniz için geçici olarak randevu alamazsınız.",
            422,
        )
    if active_count >= MAX_ACTIVE_APPOINTMENTS:
        raise errors.AppError(
            errors.ACTIVE_LIMIT_REACHED,
            f"Aynı anda en fazla {MAX_ACTIVE_APPOINTMENTS} aktif randevunuz olabilir.",
            422,
        )


def is_cancel_deadline_passed(starts_at: datetime, now: datetime) -> bool:
    return starts_at - now < timedelta(hours=CANCEL_DEADLINE_HOURS)


def check_student_cancel(starts_at: datetime, now: datetime) -> None:
    if is_cancel_deadline_passed(starts_at, now):
        raise errors.AppError(
            errors.CANCEL_DEADLINE_PASSED,
            f"Randevuya {CANCEL_DEADLINE_HOURS} saatten az kaldığı için iptal edilemez.",
            422,
        )


def check_academic_change(
    status: AppointmentStatus, target: AppointmentStatus, starts_at: datetime, now: datetime
) -> None:
    started = starts_at <= now
    if target in (AppointmentStatus.COMPLETED, AppointmentStatus.NO_SHOW) and not started:
        raise errors.AppError(
            errors.VALIDATION_ERROR, "Görüşme saati gelmeden sonuç işaretlenemez.", 422
        )
    if target is AppointmentStatus.CONFIRMED and started:
        raise errors.AppError(errors.VALIDATION_ERROR, "Saati geçmiş randevu onaylanamaz.", 422)
    # Onaysız kalıp saati geçen istek iptal edilebilmeli; yoksa öğrencinin limitini hep doldurur.
    # Onaylı görüşme ise başladıktan sonra yalnızca "geldi/gelmedi" ile kapanır.
    if target is AppointmentStatus.CANCELLED and status is AppointmentStatus.CONFIRMED and started:
        raise errors.AppError(
            errors.VALIDATION_ERROR, "Başlamış görüşme iptal edilemez, sonucu işaretleyin.", 422
        )


def triggers_ban(no_show_count: int) -> bool:
    """Her NO_SHOW_LIMIT gelmemede bir ceza verilir; ceza sonrası sayım baştan başlamış olur."""
    return no_show_count > 0 and no_show_count % NO_SHOW_LIMIT == 0


def book_slot(session: Session, student_id: int, slot_id: int, now: datetime) -> Appointment:
    # Öğrenci satırı kilitlenir: aynı öğrencinin paralel istekleri aktif limitini aşamaz.
    student = _lock_user(session, student_id)
    check_can_book(student.banned_until, _count(session, student_id, *ACTIVE_STATUSES), now)

    # KEY SHARE, takvim eşitlemesinin slotu bu sırada silmesini engeller.
    slot = session.scalar(
        select(Slot).where(Slot.id == slot_id).with_for_update(read=True, key_share=True)
    )
    if slot is None or not is_slot_open(session, slot, now):
        raise errors.AppError(errors.NOT_FOUND, "Bu görüşme saati artık açık değil.", 404)

    appointment = _new_appointment(session, slot, student_id)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        if exc.orig.diag.constraint_name == ACTIVE_SLOT_INDEX:
            raise errors.AppError(
                errors.SLOT_TAKEN, "Bu saat az önce başkası tarafından alındı.", 409
            ) from exc
        raise
    # Sırada beklerken slotu kendisi alan öğrencinin kaydı artık gereksizdir.
    session.execute(
        delete(WaitlistEntry).where(
            WaitlistEntry.slot_id == slot.id, WaitlistEntry.student_id == student_id
        )
    )
    session.commit()
    return appointment


def cancel_by_student(
    session: Session, student_id: int, appointment_id: int, now: datetime
) -> None:
    appointment, slot = _lock_appointment(session, appointment_id)
    if appointment.student_id != student_id:
        raise _not_found()
    check_student_cancel(slot.starts_at, now)
    _cancel_and_reassign(session, appointment, slot, now)
    session.commit()


def change_by_academic(
    session: Session,
    academic_id: int,
    appointment_id: int,
    target: AppointmentStatus,
    now: datetime,
) -> None:
    appointment, slot = _lock_appointment(session, appointment_id)
    if slot.academic_id != academic_id:
        raise _not_found()
    check_academic_change(appointment.status, target, slot.starts_at, now)
    if target is AppointmentStatus.CANCELLED:
        _cancel_and_reassign(session, appointment, slot, now)
    else:
        transition(appointment, target)
    if target is AppointmentStatus.NO_SHOW:
        # Kilit, iki akademisyenin aynı anda işaretlemesinde sayımın eksik kalmasını önler.
        student = _lock_user(session, appointment.student_id)
        session.flush()
        if triggers_ban(_count(session, student.id, AppointmentStatus.NO_SHOW)):
            student.banned_until = now + timedelta(days=BAN_DAYS)
    session.commit()


def list_for_student(session: Session, student_id: int, now: datetime) -> list[AppointmentItem]:
    query = (
        select(Appointment, Slot, User.full_name)
        .join(Slot, Slot.id == Appointment.slot_id)
        .join(User, User.id == Slot.academic_id)
        .where(Appointment.student_id == student_id)
        .order_by(Slot.starts_at.desc(), Appointment.id.desc())
    )
    return [
        _item(appointment, slot, name, _student_actions(appointment, slot, now))
        for appointment, slot, name in session.execute(query)
    ]


def list_active_for_academic(
    session: Session, academic_id: int, now: datetime
) -> list[AppointmentItem]:
    query = (
        select(Appointment, Slot, User.full_name)
        .join(Slot, Slot.id == Appointment.slot_id)
        .join(User, User.id == Appointment.student_id)
        .where(Slot.academic_id == academic_id, Appointment.status.in_(ACTIVE_STATUSES))
        .order_by(Slot.starts_at)
    )
    return [
        _item(appointment, slot, name, _academic_actions(appointment, slot, now))
        for appointment, slot, name in session.execute(query)
    ]


def is_auto_confirm(session: Session, academic_id: int) -> bool:
    query = select(AcademicProfile.auto_confirm).where(AcademicProfile.user_id == academic_id)
    return bool(session.scalar(query))


def set_auto_confirm(session: Session, academic_id: int, enabled: bool) -> None:
    session.merge(AcademicProfile(user_id=academic_id, auto_confirm=enabled))
    session.commit()


def get_own_appointment(session: Session, student_id: int, appointment_id: int) -> AppointmentItem:
    query = (
        select(Appointment, Slot, User.full_name)
        .join(Slot, Slot.id == Appointment.slot_id)
        .join(User, User.id == Slot.academic_id)
        .where(Appointment.id == appointment_id, Appointment.student_id == student_id)
    )
    row = session.execute(query).one_or_none()
    if row is None:
        raise _not_found()
    appointment, slot, name = row
    return _item(appointment, slot, name, ())


def _new_appointment(session: Session, slot: Slot, student_id: int) -> Appointment:
    appointment = Appointment(
        slot_id=slot.id,
        student_id=student_id,
        status=AppointmentStatus.CONFIRMED
        if is_auto_confirm(session, slot.academic_id)
        else AppointmentStatus.PENDING,
    )
    session.add(appointment)
    return appointment


def _cancel_and_reassign(
    session: Session, appointment: Appointment, slot: Slot, now: datetime
) -> None:
    """İptal ve sıradaki öğrenciye atama tek transaction'dadır; commit çağırana aittir."""
    # Slot kilidi, sıraya girme ile iptali sıraya koyar; yoksa öğrenci boşalmış slotu bekleyebilir.
    session.execute(select(Slot.id).where(Slot.id == slot.id).with_for_update(key_share=True))
    # Öğrenciler iptal yazılmadan ve id sırasıyla kilitlenir. Aksi hâlde aynı slotu almaya çalışan
    # sıradaki öğrenciyle veya başka bir iptalle karşılıklı bekleme (deadlock) oluşabilir.
    waiting = _lock_waiting_students(session, slot.id)
    transition(appointment, AppointmentStatus.CANCELLED)
    session.flush()
    # Öğrenci, artık iptal edemeyeceği bir randevuyu habersizce almamalı.
    if is_cancel_deadline_passed(slot.starts_at, now):
        return
    if not waiting or not is_slot_open(session, slot, now):
        return

    # Satır kilidi: tam bu sırada sıradan çıkan öğrenciye randevu atanmaz.
    entries = session.scalars(
        select(WaitlistEntry)
        .where(WaitlistEntry.slot_id == slot.id, WaitlistEntry.student_id.in_(waiting))
        .order_by(WaitlistEntry.id)
        .with_for_update()
    ).all()
    for entry in entries:
        student = waiting[entry.student_id]
        try:
            check_can_book(student.banned_until, _count(session, student.id, *ACTIVE_STATUSES), now)
        except errors.AppError:
            continue
        assigned = _new_appointment(session, slot, student.id)
        session.delete(entry)
        session.flush()
        notifications.notify_waitlist_assigned(session, assigned, slot)
        return


def _lock_waiting_students(session: Session, slot_id: int) -> dict[int, User]:
    waiting_ids = select(WaitlistEntry.student_id).where(WaitlistEntry.slot_id == slot_id)
    query = (
        select(User)
        .where(User.id.in_(waiting_ids))
        .order_by(User.id)
        .with_for_update(key_share=True)
    )
    students = session.scalars(query, execution_options={"populate_existing": True})
    return {student.id: student for student in students}


def _student_actions(
    appointment: Appointment, slot: Slot, now: datetime
) -> tuple[AppointmentStatus, ...]:
    if appointment.status not in ACTIVE_STATUSES:
        return ()
    try:
        check_student_cancel(slot.starts_at, now)
    except errors.AppError:
        return ()
    return (AppointmentStatus.CANCELLED,)


def _academic_actions(
    appointment: Appointment, slot: Slot, now: datetime
) -> tuple[AppointmentStatus, ...]:
    actions = []
    for target in AppointmentStatus:
        if target not in ALLOWED_TRANSITIONS[appointment.status]:
            continue
        try:
            check_academic_change(appointment.status, target, slot.starts_at, now)
        except errors.AppError:
            continue
        actions.append(target)
    return tuple(actions)


def _item(
    appointment: Appointment, slot: Slot, person: str, actions: tuple[AppointmentStatus, ...]
) -> AppointmentItem:
    return AppointmentItem(
        id=appointment.id,
        starts_at=slot.starts_at,
        ends_at=slot.ends_at,
        person=person,
        status=appointment.status,
        actions=actions,
    )


def _count(session: Session, student_id: int, *statuses: AppointmentStatus) -> int:
    query = select(func.count(Appointment.id)).where(
        Appointment.student_id == student_id, Appointment.status.in_(statuses)
    )
    return session.scalar(query) or 0


def _lock_user(session: Session, user_id: int) -> User:
    # populate_existing: kullanıcı oturum kontrolünde yüklenmişti, kilitten sonraki hâli gerekir.
    query = select(User).where(User.id == user_id).with_for_update(key_share=True)
    return session.scalars(query, execution_options={"populate_existing": True}).one()


def _lock_appointment(session: Session, appointment_id: int) -> tuple[Appointment, Slot]:
    query = (
        select(Appointment, Slot)
        .join(Slot, Slot.id == Appointment.slot_id)
        .where(Appointment.id == appointment_id)
        .with_for_update(of=Appointment)
    )
    row = session.execute(query, execution_options={"populate_existing": True}).one_or_none()
    if row is None:
        raise _not_found()
    return row[0], row[1]


def _not_found() -> errors.AppError:
    return errors.AppError(errors.NOT_FOUND, "Randevu bulunamadı.", 404)
