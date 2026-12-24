from datetime import date, datetime, time

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class AvailabilityTemplate(Base):
    __tablename__ = "availability_templates"
    __table_args__ = (
        UniqueConstraint("academic_id", "weekday", "start_time"),
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday_range"),
        CheckConstraint("start_time < end_time", name="time_order"),
        CheckConstraint("slot_minutes > 0", name="slot_minutes_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    academic_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    # date.weekday() ile aynı: 0 = Pazartesi.
    weekday: Mapped[int]
    # Haftalık tekrar eden duvar saati (Europe/Istanbul); UTC'ye slot üretilirken çevrilir.
    start_time: Mapped[time]
    end_time: Mapped[time]
    slot_minutes: Mapped[int]


class TimeOff(Base):
    __tablename__ = "time_offs"
    __table_args__ = (UniqueConstraint("academic_id", "day"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    academic_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    day: Mapped[date]


class Holiday(Base):
    __tablename__ = "holidays"

    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[date] = mapped_column(unique=True)
    name: Mapped[str] = mapped_column(String(120))


class Slot(Base):
    __tablename__ = "slots"
    __table_args__ = (
        # Şablondan tekrar üretim aynı slotu ikinci kez eklemesin.
        UniqueConstraint("academic_id", "starts_at"),
        CheckConstraint("starts_at < ends_at", name="time_order"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    academic_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
