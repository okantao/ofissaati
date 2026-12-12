from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi.templating import Jinja2Templates

from app.config import DISPLAY_TIMEZONE

APP_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = APP_DIR / "templates"
STATIC_DIR = APP_DIR / "static"

_display_zone = ZoneInfo(DISPLAY_TIMEZONE)


def local_time(value: datetime, fmt: str = "%d.%m.%Y %H:%M") -> str:
    """DB'deki UTC zamanı arayüzde İstanbul saatiyle gösterir."""
    if value.tzinfo is None:
        raise ValueError("Naive datetime gösterilemez; DB'den gelen zaman UTC olmalı.")
    return value.astimezone(_display_zone).strftime(fmt)


templates = Jinja2Templates(directory=TEMPLATES_DIR)
templates.env.filters["local_time"] = local_time
