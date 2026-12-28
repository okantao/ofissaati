from datetime import date, datetime
from pathlib import Path

from fastapi.templating import Jinja2Templates

from app.config import (
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    SLOT_HORIZON_DAYS,
    SLOT_MINUTES_MAX,
    SLOT_MINUTES_MIN,
    STATS_PAST_DAYS,
)
from app.models import ACTIVE_STATUSES, AppointmentStatus, UserRole
from app.services.clock import LOCAL_ZONE

APP_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = APP_DIR / "templates"
STATIC_DIR = APP_DIR / "static"

ROLE_LABELS = {
    UserRole.STUDENT: "Öğrenci",
    UserRole.ACADEMIC: "Akademisyen",
    UserRole.ADMIN: "Bölüm sekreteri",
}

STATUS_LABELS = {
    AppointmentStatus.PENDING: "Onay bekliyor",
    AppointmentStatus.CONFIRMED: "Onaylandı",
    AppointmentStatus.COMPLETED: "Tamamlandı",
    AppointmentStatus.NO_SHOW: "Gelmedi",
    AppointmentStatus.CANCELLED: "İptal edildi",
}

# Akademisyenin randevuyu bu duruma geçiren düğmesinin metni.
ACTION_LABELS = {
    AppointmentStatus.CONFIRMED: "Onayla",
    AppointmentStatus.COMPLETED: "Geldi",
    AppointmentStatus.NO_SHOW: "Gelmedi",
    AppointmentStatus.CANCELLED: "İptal et",
}

# date.weekday() sırası; strftime("%A") sunucunun diline bağlı olduğu için kullanılmaz.
WEEKDAY_LABELS = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")


def local_time(value: datetime, fmt: str = "%d.%m.%Y %H:%M") -> str:
    """DB'deki UTC zamanı arayüzde İstanbul saatiyle gösterir."""
    if value.tzinfo is None:
        raise ValueError("Naive datetime gösterilemez; DB'den gelen zaman UTC olmalı.")
    return value.astimezone(LOCAL_ZONE).strftime(fmt)


def day_label(day: date) -> str:
    return f"{day:%d.%m.%Y} {WEEKDAY_LABELS[day.weekday()]}"


def percent(value: float | None) -> str:
    return "—" if value is None else f"%{value * 100:.0f}"


templates = Jinja2Templates(directory=TEMPLATES_DIR)
templates.env.filters["local_time"] = local_time
templates.env.filters["day_label"] = day_label
templates.env.filters["percent"] = percent
templates.env.filters["weekday_label"] = WEEKDAY_LABELS.__getitem__
templates.env.filters["role_label"] = ROLE_LABELS.__getitem__
templates.env.filters["status_label"] = STATUS_LABELS.__getitem__
templates.env.filters["action_label"] = ACTION_LABELS.__getitem__
templates.env.globals["active_statuses"] = ACTIVE_STATUSES
templates.env.globals["password_min_length"] = PASSWORD_MIN_LENGTH
templates.env.globals["password_max_length"] = PASSWORD_MAX_LENGTH
templates.env.globals["weekday_labels"] = WEEKDAY_LABELS
templates.env.globals["slot_horizon_days"] = SLOT_HORIZON_DAYS
templates.env.globals["stats_past_days"] = STATS_PAST_DAYS
templates.env.globals["slot_minutes_min"] = SLOT_MINUTES_MIN
templates.env.globals["slot_minutes_max"] = SLOT_MINUTES_MAX
