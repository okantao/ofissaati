from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.enums import ACTIVE_STATUSES, AppointmentStatus, enum_column_type

_active_values = ", ".join(f"'{status.value}'" for status in ACTIVE_STATUSES)


class Appointment(Base):
    __tablename__ = "appointments"
    __table_args__ = (
        # Çakışma engeli burada: iki paralel istek uygulama kontrolünü geçse bile ikincisi
        # IntegrityError alır (→ 409 SLOT_TAKEN). İptal edilenler slotu yeniden açar.
        Index(
            "uq_appointments_active_slot",
            "slot_id",
            unique=True,
            postgresql_where=text(f"status IN ({_active_values})"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    slot_id: Mapped[int] = mapped_column(ForeignKey("slots.id"))
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[AppointmentStatus] = mapped_column(enum_column_type(AppointmentStatus, "status"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WaitlistEntry(Base):
    __tablename__ = "waitlist_entries"
    __table_args__ = (UniqueConstraint("slot_id", "student_id"),)

    # Sıra id'ye göredir; atanan veya vazgeçen öğrencinin kaydı silinir.
    id: Mapped[int] = mapped_column(primary_key=True)
    slot_id: Mapped[int] = mapped_column(ForeignKey("slots.id"))
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
