from datetime import UTC, datetime
from typing import Final

from app.models import AppointmentStatus
from app.services import errors
from app.services.appointments import AppointmentItem

# RFC 5545: bir satır, satır sonu hariç en fazla 75 bayttır.
MAX_LINE_BYTES: Final = 75

ICS_STATUS: Final = {
    AppointmentStatus.PENDING: "TENTATIVE",
    AppointmentStatus.CONFIRMED: "CONFIRMED",
}


def build_ics(item: AppointmentItem, now: datetime) -> str:
    if item.status not in ICS_STATUS:
        raise errors.AppError(
            errors.VALIDATION_ERROR, "Yalnızca aktif randevu takvime eklenebilir.", 422
        )
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//OfisSaati//Randevu//TR",
        "BEGIN:VEVENT",
        # Sabit UID: aynı randevu yeniden indirilince takvimde ikinci kayıt oluşmaz.
        f"UID:appointment-{item.id}@ofissaati",
        f"DTSTAMP:{_utc(now)}",
        f"DTSTART:{_utc(item.starts_at)}",
        f"DTEND:{_utc(item.ends_at)}",
        f"SUMMARY:{_escape(f'Görüşme: {item.person}')}",
        f"STATUS:{ICS_STATUS[item.status]}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "".join(f"{_fold(line)}\r\n" for line in lines)


def _utc(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def _escape(text: str) -> str:
    # splitlines, adın içindeki satır sonunun dosyaya yeni alan eklemesini engeller.
    text = text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return "\\n".join(text.splitlines())


def _fold(line: str) -> str:
    parts = [""]
    for char in line:
        if len((parts[-1] + char).encode()) > MAX_LINE_BYTES:
            # Devam satırı boşlukla başlar ve bu boşluk da sınıra dahildir.
            parts.append(" ")
        parts[-1] += char
    return "\r\n".join(parts)
