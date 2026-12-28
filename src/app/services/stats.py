from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.config import STATS_PAST_DAYS
from app.models import Appointment, AppointmentStatus, Slot
from app.services.clock import LOCAL_ZONE
from app.services.schedule import upcoming_slots_by_day


@dataclass(frozen=True)
class SlotUse:
    """Bir slot ve varsa iptal edilmemiş randevusunun durumu."""

    starts_at: datetime
    status: AppointmentStatus | None


@dataclass(frozen=True)
class AcademicStats:
    slot_count: int
    booked_count: int
    no_show_count: int
    finished_count: int
    occupancy_by_weekday: dict[int, float]
    bookings_by_hour: dict[int, int]

    @property
    def occupancy_rate(self) -> float | None:
        return self.booked_count / self.slot_count if self.slot_count else None

    @property
    def no_show_rate(self) -> float | None:
        return self.no_show_count / self.finished_count if self.finished_count else None


def academic_stats(session: Session, academic_id: int, now: datetime) -> AcademicStats:
    # Gelecekte yalnızca takvimde açık slotlar sayılır; izin gününde kalan eski slot sayılmaz.
    upcoming_ids = [
        slot.id for _, slots in upcoming_slots_by_day(session, academic_id, now) for slot in slots
    ]
    past = and_(Slot.starts_at <= now, Slot.starts_at >= now - timedelta(days=STATS_PAST_DAYS))
    query = (
        select(Slot.starts_at, Appointment.status)
        .outerjoin(
            Appointment,
            and_(
                Appointment.slot_id == Slot.id,
                Appointment.status != AppointmentStatus.CANCELLED,
            ),
        )
        .where(Slot.academic_id == academic_id, past | Slot.id.in_(upcoming_ids))
    )
    return summarize(SlotUse(*row) for row in session.execute(query))


def summarize(uses: Iterable[SlotUse]) -> AcademicStats:
    total_by_weekday: Counter[int] = Counter()
    booked_by_weekday: Counter[int] = Counter()
    by_hour: Counter[int] = Counter()
    by_status: Counter[AppointmentStatus] = Counter()
    for use in uses:
        local = use.starts_at.astimezone(LOCAL_ZONE)
        total_by_weekday[local.weekday()] += 1
        if use.status is not None:
            booked_by_weekday[local.weekday()] += 1
            by_hour[local.hour] += 1
            by_status[use.status] += 1

    no_shows = by_status[AppointmentStatus.NO_SHOW]
    return AcademicStats(
        slot_count=total_by_weekday.total(),
        booked_count=by_hour.total(),
        no_show_count=no_shows,
        finished_count=no_shows + by_status[AppointmentStatus.COMPLETED],
        occupancy_by_weekday={
            day: booked_by_weekday[day] / total for day, total in sorted(total_by_weekday.items())
        },
        # Aradaki boş saatler de yazılır ki grafikte eksen atlamasın.
        bookings_by_hour={hour: by_hour[hour] for hour in range(min(by_hour), max(by_hour) + 1)}
        if by_hour
        else {},
    )
