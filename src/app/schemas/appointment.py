from typing import Annotated

from pydantic import BaseModel, Field

from app.models import AppointmentStatus


class AppointmentCreate(BaseModel):
    # Üst sınır PostgreSQL INTEGER'dır (bkz. dependencies.DbId).
    slot_id: Annotated[int, Field(ge=1, le=2**31 - 1)]


class AppointmentStatusChange(BaseModel):
    status: AppointmentStatus


class ApprovalSettings(BaseModel):
    auto_confirm: bool
