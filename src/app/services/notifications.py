from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Appointment, AppointmentStatus, Notification, Slot, User
from app.services import errors
from app.services.clock import LOCAL_ZONE


def notify_waitlist_assigned(session: Session, appointment: Appointment, slot: Slot) -> None:
    """Commit etmez: bildirim, atamayla aynı transaction'da yazılır."""
    academic = session.get_one(User, slot.academic_id)
    starts_at = f"{slot.starts_at.astimezone(LOCAL_ZONE):%d.%m.%Y %H:%M}"
    message = f"Sırada beklediğiniz {starts_at} görüşmesi ({academic.full_name}) size atandı."
    if appointment.status is AppointmentStatus.PENDING:
        message += " Akademisyenin onayı bekleniyor."
    session.add(
        Notification(user_id=appointment.student_id, appointment_id=appointment.id, message=message)
    )


def list_unread(session: Session, user_id: int) -> list[Notification]:
    query = (
        select(Notification)
        .where(Notification.user_id == user_id, Notification.read_at.is_(None))
        .order_by(Notification.id.desc())
    )
    return list(session.scalars(query))


def mark_read(session: Session, user_id: int, notification_id: int, now: datetime) -> None:
    notification = session.get(Notification, notification_id)
    if notification is None or notification.user_id != user_id:
        raise errors.AppError(errors.NOT_FOUND, "Bildirim bulunamadı.", 404)
    if notification.read_at is None:
        notification.read_at = now
    session.commit()
