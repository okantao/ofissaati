from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from app.config import DISPLAY_TIMEZONE

LOCAL_ZONE = ZoneInfo(DISPLAY_TIMEZONE)


def utc_now() -> datetime:
    """Uygulamadaki tek saat kaynağı; testler bunun yerine sabit bir `now` verir."""
    return datetime.now(UTC)


def local_day(moment: datetime) -> date:
    """UTC gece yarısı ile İstanbul gece yarısı farklıdır; takvim günü İstanbul'a göre bulunur."""
    return moment.astimezone(LOCAL_ZONE).date()
