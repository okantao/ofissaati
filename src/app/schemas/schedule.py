from datetime import date, time
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from app.config import SLOT_MINUTES_MAX, SLOT_MINUTES_MIN
from app.schemas.text import NoNul


def _require_wall_clock(value: time) -> time:
    if value.tzinfo is not None:
        raise ValueError("Saat dilimi verilemez; saatler İstanbul saatidir.")
    return value


WallClockTime = Annotated[time, AfterValidator(_require_wall_clock)]


class TemplateCreate(BaseModel):
    weekday: Annotated[int, Field(ge=0, le=6)]
    start_time: WallClockTime
    end_time: WallClockTime
    slot_minutes: Annotated[int, Field(ge=SLOT_MINUTES_MIN, le=SLOT_MINUTES_MAX)]


class TimeOffCreate(BaseModel):
    day: date


class HolidayCreate(BaseModel):
    day: date
    name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120), NoNul
    ]
