from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from itertools import groupby
from typing import TypeVar

from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import SLOT_HORIZON_DAYS
from app.models import (
    ACTIVE_STATUSES,
    Appointment,
    AvailabilityTemplate,
    Holiday,
    Slot,
    TimeOff,
    User,
    UserRole,
    WaitlistEntry,
)
from app.services import errors
from app.services.clock import local_day
from app.services.slots import SlotTime, generate_slots

TIME_OFF_UNIQUE_CONSTRAINT = "uq_time_offs_academic_id_day"
HOLIDAY_UNIQUE_CONSTRAINT = "uq_holidays_day"


@dataclass(frozen=True)
class SlotOption:
    """Öğrenciye gösterilen slot: boşsa randevu alınır, doluysa sırasına girilir."""

    id: int
    starts_at: datetime
    ends_at: datetime
    is_taken: bool
    is_waiting: bool


SlotT = TypeVar("SlotT", Slot, SlotOption)


def list_templates(session: Session, academic_id: int) -> list[AvailabilityTemplate]:
    query = (
        select(AvailabilityTemplate)
        .where(AvailabilityTemplate.academic_id == academic_id)
        .order_by(AvailabilityTemplate.weekday, AvailabilityTemplate.start_time)
    )
    return list(session.scalars(query))


def add_template(
    session: Session,
    academic_id: int,
    *,
    weekday: int,
    start_time: time,
    end_time: time,
    slot_minutes: int,
    now: datetime,
) -> AvailabilityTemplate:
    if _minutes(start_time) + slot_minutes > _minutes(end_time):
        raise errors.AppError(
            errors.VALIDATION_ERROR, "Saat aralığına en az bir görüşme sığmalıdır.", 422
        )
    _lock_academics(session, academic_id)
    for other in list_templates(session, academic_id):
        if other.weekday == weekday and other.start_time < end_time and start_time < other.end_time:
            raise errors.AppError(
                errors.TEMPLATE_OVERLAP,
                "Bu saatler aynı gündeki başka bir aralıkla çakışıyor.",
                409,
            )
    template = AvailabilityTemplate(
        academic_id=academic_id,
        weekday=weekday,
        start_time=start_time,
        end_time=end_time,
        slot_minutes=slot_minutes,
    )
    session.add(template)
    session.flush()
    _sync_slots(session, academic_id, now)
    session.commit()
    return template


def delete_template(session: Session, academic_id: int, template_id: int, now: datetime) -> None:
    _lock_academics(session, academic_id)
    template = session.get(AvailabilityTemplate, template_id)
    if template is None or template.academic_id != academic_id:
        raise _not_found()
    session.delete(template)
    session.flush()
    _sync_slots(session, academic_id, now)
    session.commit()


def list_time_offs(session: Session, academic_id: int, now: datetime) -> list[TimeOff]:
    query = (
        select(TimeOff)
        .where(TimeOff.academic_id == academic_id, TimeOff.day >= local_day(now))
        .order_by(TimeOff.day)
    )
    return list(session.scalars(query))


def add_time_off(session: Session, academic_id: int, day: date, now: datetime) -> TimeOff:
    _require_not_past(day, now)
    _lock_academics(session, academic_id)
    time_off = TimeOff(academic_id=academic_id, day=day)
    _insert_unique(session, time_off, TIME_OFF_UNIQUE_CONSTRAINT, "Bu gün zaten izinli.")
    _sync_slots(session, academic_id, now)
    session.commit()
    return time_off


def delete_time_off(session: Session, academic_id: int, time_off_id: int, now: datetime) -> None:
    _lock_academics(session, academic_id)
    time_off = session.get(TimeOff, time_off_id)
    if time_off is None or time_off.academic_id != academic_id:
        raise _not_found()
    session.delete(time_off)
    session.flush()
    _sync_slots(session, academic_id, now)
    session.commit()


def list_holidays(session: Session, now: datetime) -> list[Holiday]:
    query = select(Holiday).where(Holiday.day >= local_day(now)).order_by(Holiday.day)
    return list(session.scalars(query))


def add_holiday(session: Session, *, day: date, name: str, now: datetime) -> Holiday:
    _require_not_past(day, now)
    academic_ids = _lock_academics(session)
    holiday = Holiday(day=day, name=name)
    _insert_unique(session, holiday, HOLIDAY_UNIQUE_CONSTRAINT, "Bu gün için tatil tanımlı.")
    for academic_id in academic_ids:
        _sync_slots(session, academic_id, now)
    session.commit()
    return holiday


def delete_holiday(session: Session, holiday_id: int, now: datetime) -> None:
    academic_ids = _lock_academics(session)
    holiday = session.get(Holiday, holiday_id)
    if holiday is None:
        raise _not_found()
    session.delete(holiday)
    session.flush()
    for academic_id in academic_ids:
        _sync_slots(session, academic_id, now)
    session.commit()


def refresh_slots(session: Session, academic_id: int, now: datetime) -> None:
    """Gün ilerledikçe ufka giren günlerin slotlarını açar (zamanlanmış iş yoktur, ADR-04)."""
    _lock_academics(session, academic_id)
    _sync_slots(session, academic_id, now)
    session.commit()


def upcoming_slots_by_day(
    session: Session, academic_id: int, now: datetime
) -> list[tuple[date, list[Slot]]]:
    slots = _future_slots(session, academic_id, now)
    wanted = _open_times(session, academic_id, now)
    booked = _booked_slot_ids(session, slots)
    return _group_by_day(
        slot for slot in slots if slot.id in booked or (slot.starts_at, slot.ends_at) in wanted
    )


def slot_options_by_day(
    session: Session, academic_id: int, student_id: int, now: datetime
) -> list[tuple[date, list[SlotOption]]]:
    """Takvimde açık slotlar; öğrencinin zaten randevulu olduğu slotlar hariç."""
    wanted = _open_times(session, academic_id, now)
    slots = [
        slot
        for slot in _future_slots(session, academic_id, now)
        if (slot.starts_at, slot.ends_at) in wanted
    ]
    booked = _booked_slot_ids(session, slots)
    own = _booked_slot_ids(session, slots, student_id)
    waiting = set(
        session.scalars(select(WaitlistEntry.slot_id).where(WaitlistEntry.student_id == student_id))
    )
    return _group_by_day(
        SlotOption(slot.id, slot.starts_at, slot.ends_at, slot.id in booked, slot.id in waiting)
        for slot in slots
        if slot.id not in own
    )


def is_slot_open(session: Session, slot: Slot, now: datetime) -> bool:
    """Slot gelecekte ve takvimde mi? Dolu olup olmadığına bakmaz, onu unique index zorlar.

    İptal edilmiş randevusu olan slot, sonradan izin veya tatil eklense de silinemez; tabloda
    durması randevuya açık olduğu anlamına gelmez.
    """
    return (slot.starts_at, slot.ends_at) in _open_times(session, slot.academic_id, now)


def _future_slots(session: Session, academic_id: int, now: datetime) -> list[Slot]:
    query = (
        select(Slot)
        .where(Slot.academic_id == academic_id, Slot.starts_at > now)
        .order_by(Slot.starts_at)
    )
    return list(session.scalars(query))


def _booked_slot_ids(
    session: Session, slots: list[Slot], student_id: int | None = None
) -> set[int]:
    query = select(Appointment.slot_id).where(
        Appointment.slot_id.in_([slot.id for slot in slots]),
        Appointment.status.in_(ACTIVE_STATUSES),
    )
    if student_id is not None:
        query = query.where(Appointment.student_id == student_id)
    return set(session.scalars(query))


def _group_by_day(slots: Iterable[SlotT]) -> list[tuple[date, list[SlotT]]]:
    grouped = groupby(slots, key=lambda slot: local_day(slot.starts_at))
    return [(day, list(day_slots)) for day, day_slots in grouped]


def _sync_slots(session: Session, academic_id: int, now: datetime) -> None:
    existing = _future_slots(session, academic_id, now)
    wanted = _open_times(session, academic_id, now)
    stale = [slot for slot in existing if (slot.starts_at, slot.ends_at) not in wanted]
    locked_ids = _lock_free_slots(session, stale)
    if stale:
        # Randevu kilitten hemen önce yazılmış olabilir; kullanım kilitten sonra yeniden okunur.
        busy = {SlotTime(s.starts_at, s.ends_at) for s in stale if s.id not in locked_ids}
        wanted = _open_times(session, academic_id, now, busy)
    removable_ids = locked_ids - _used_slot_ids(session, locked_ids)
    if removable_ids:
        session.execute(delete(Slot).where(Slot.id.in_(removable_ids)))

    kept = {slot.starts_at: slot for slot in existing if slot.id not in removable_ids}
    for starts_at, ends_at in sorted(wanted):
        if starts_at in kept:
            # Yalnızca iptal edilmiş randevusu olan eski slot yeni süreyle yeniden kullanılır;
            # aynı başlangıçla ikinci satırı unique kısıt engeller.
            kept[starts_at].ends_at = ends_at
        else:
            session.add(Slot(academic_id=academic_id, starts_at=starts_at, ends_at=ends_at))
    session.flush()


def _lock_free_slots(session: Session, slots: list[Slot]) -> set[int]:
    """Aktif randevusu olmayan slotları kilitler; o an işlemde olanları beklemez, atlar.

    Takvim her sayfa açılışında eşitlenir; beklemek süren randevu ve iptallerle deadlock'a yol
    açar. Atlanan slot kullanımda sayılıp korunur, gerekiyorsa sonraki eşitlemede kaldırılır.
    """
    free_ids = {slot.id for slot in slots} - _booked_slot_ids(session, slots)
    if not free_ids:
        return set()
    query = select(Slot.id).where(Slot.id.in_(free_ids)).with_for_update(skip_locked=True)
    return set(session.scalars(query))


def _open_times(
    session: Session, academic_id: int, now: datetime, busy: Iterable[SlotTime] = ()
) -> set[SlotTime]:
    """Şablonun istediği slotlar; şablon değişse de korunan kullanımdaki slotla çakışanlar hariç."""
    wanted = _wanted_slots(session, academic_id, now)
    in_use = session.execute(
        select(Slot.starts_at, Slot.ends_at).where(
            Slot.academic_id == academic_id,
            Slot.ends_at > now,
            or_(
                Slot.id.in_(
                    select(Appointment.slot_id).where(Appointment.status.in_(ACTIVE_STATUSES))
                ),
                Slot.id.in_(select(WaitlistEntry.slot_id)),
            ),
        )
    )
    preserved = ({SlotTime(*row) for row in in_use} | set(busy)) - wanted
    return {
        slot
        for slot in wanted
        if not any(slot.starts_at < p.ends_at and p.starts_at < slot.ends_at for p in preserved)
    }


def _wanted_slots(session: Session, academic_id: int, now: datetime) -> set[SlotTime]:
    skipped_days = {row.day for row in list_time_offs(session, academic_id, now)}
    skipped_days |= {row.day for row in list_holidays(session, now)}
    generated = generate_slots(
        list_templates(session, academic_id), local_day(now), SLOT_HORIZON_DAYS, skipped_days
    )
    return {slot for slot in generated if slot.starts_at > now}


def _used_slot_ids(session: Session, slot_ids: set[int]) -> set[int]:
    if not slot_ids:
        return set()
    booked = session.scalars(select(Appointment.slot_id).where(Appointment.slot_id.in_(slot_ids)))
    waited = session.scalars(
        select(WaitlistEntry.slot_id).where(WaitlistEntry.slot_id.in_(slot_ids))
    )
    return set(booked) | set(waited)


def _lock_academics(session: Session, academic_id: int | None = None) -> list[int]:
    # Aynı takvimi değiştiren istekler sıraya girer; yoksa iki paralel istek çakışan aralık
    # ekleyebilir. Sabit sıra, kilitleri birlikte alan tatil işlemlerinde deadlock'u önler.
    query = select(User.id).where(User.role == UserRole.ACADEMIC).order_by(User.id)
    if academic_id is not None:
        query = query.where(User.id == academic_id)
    return list(session.scalars(query.with_for_update(key_share=True)))


def _insert_unique(session: Session, row: TimeOff | Holiday, constraint: str, message: str) -> None:
    session.add(row)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        if exc.orig.diag.constraint_name == constraint:
            raise errors.AppError(errors.DUPLICATE, message, 409) from exc
        raise


def _require_not_past(day: date, now: datetime) -> None:
    if day < local_day(now):
        raise errors.AppError(errors.VALIDATION_ERROR, "Geçmiş bir gün seçilemez.", 422)


def _minutes(value: time) -> float:
    return timedelta(hours=value.hour, minutes=value.minute, seconds=value.second) / timedelta(
        minutes=1
    )


def _not_found() -> errors.AppError:
    return errors.AppError(errors.NOT_FOUND, "Kayıt bulunamadı.", 404)
