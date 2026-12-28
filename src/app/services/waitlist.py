from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.models import ACTIVE_STATUSES, Appointment, Slot, User, WaitlistEntry
from app.services import errors
from app.services.appointments import check_can_book
from app.services.schedule import is_slot_open

WAITLIST_UNIQUE_CONSTRAINT = "uq_waitlist_entries_slot_id_student_id"


@dataclass(frozen=True)
class WaitlistItem:
    id: int
    starts_at: datetime
    ends_at: datetime
    academic: str
    position: int


def join(session: Session, student_id: int, slot_id: int, now: datetime) -> WaitlistEntry:
    student = session.get_one(User, student_id)
    # Aktif sınırı burada aranmaz: öğrenci sırası gelene kadar yer açabilir, atamada denetlenir.
    check_can_book(student.banned_until, 0, now)

    # Aynı kilidi iptal de alır; "dolu mu?" kontrolü devam eden iptalin sonucunu görür.
    slot = session.scalar(select(Slot).where(Slot.id == slot_id).with_for_update(key_share=True))
    if slot is None or not is_slot_open(session, slot, now):
        raise errors.AppError(errors.NOT_FOUND, "Bu görüşme saati artık açık değil.", 404)
    holder_id = session.scalar(
        select(Appointment.student_id).where(
            Appointment.slot_id == slot_id, Appointment.status.in_(ACTIVE_STATUSES)
        )
    )
    if holder_id is None:
        raise errors.AppError(
            errors.VALIDATION_ERROR, "Bu saat boş, doğrudan randevu alabilirsiniz.", 422
        )
    if holder_id == student_id:
        raise errors.AppError(errors.DUPLICATE, "Bu saatte zaten randevunuz var.", 409)

    entry = WaitlistEntry(slot_id=slot_id, student_id=student_id)
    session.add(entry)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        if exc.orig.diag.constraint_name == WAITLIST_UNIQUE_CONSTRAINT:
            raise errors.AppError(errors.DUPLICATE, "Bu saatin sırasındasınız.", 409) from exc
        raise
    session.commit()
    return entry


def leave(session: Session, student_id: int, entry_id: int) -> None:
    # Satır kilidi: kayıt o sırada atamayla siliniyorsa beklenir ve 404 döner.
    entry = session.scalar(
        select(WaitlistEntry)
        .where(WaitlistEntry.id == entry_id, WaitlistEntry.student_id == student_id)
        .with_for_update()
    )
    if entry is None:
        raise errors.AppError(errors.NOT_FOUND, "Bekleme kaydı bulunamadı.", 404)
    session.delete(entry)
    session.commit()


def list_for_student(session: Session, student_id: int, now: datetime) -> list[WaitlistItem]:
    ahead = aliased(WaitlistEntry)
    position = (
        select(func.count(ahead.id))
        .where(ahead.slot_id == WaitlistEntry.slot_id, ahead.id <= WaitlistEntry.id)
        .scalar_subquery()
    )
    query = (
        select(WaitlistEntry.id, Slot.starts_at, Slot.ends_at, User.full_name, position)
        .join(Slot, Slot.id == WaitlistEntry.slot_id)
        .join(User, User.id == Slot.academic_id)
        .where(WaitlistEntry.student_id == student_id, Slot.starts_at > now)
        .order_by(Slot.starts_at)
    )
    return [WaitlistItem(*row) for row in session.execute(query)]
