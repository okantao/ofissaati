from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.dependencies import AcademicUser, DbId, DbSession, Now
from app.models import User
from app.schemas.appointment import AppointmentStatusChange, ApprovalSettings
from app.schemas.schedule import TemplateCreate, TimeOffCreate
from app.services import appointments, schedule, stats
from app.services.clock import local_day
from app.templating import templates

router = APIRouter(prefix="/academic", tags=["academic"])


@router.get("", response_class=HTMLResponse)
def academic_page(request: Request, user: AcademicUser, db: DbSession, now: Now) -> HTMLResponse:
    schedule.refresh_slots(db, user.id, now)
    context = (
        _schedule_context(db, user, now)
        | _appointment_context(db, user, now)
        | {"user": user, "today": local_day(now)}
    )
    return templates.TemplateResponse(request, "academic.html", context)


@router.get("/panel", response_class=HTMLResponse)
def panel_page(request: Request, user: AcademicUser, db: DbSession, now: Now) -> HTMLResponse:
    schedule.refresh_slots(db, user.id, now)
    context = {"user": user, "stats": stats.academic_stats(db, user.id, now)}
    return templates.TemplateResponse(request, "panel.html", context)


@router.post("/templates", response_class=HTMLResponse, status_code=201)
def create_template(
    request: Request,
    user: AcademicUser,
    db: DbSession,
    now: Now,
    form: Annotated[TemplateCreate, Form()],
) -> HTMLResponse:
    schedule.add_template(db, user.id, **form.model_dump(), now=now)
    return _schedule_partial(request, db, user, now, status_code=201)


@router.delete("/templates/{template_id}", response_class=HTMLResponse)
def remove_template(
    request: Request, user: AcademicUser, db: DbSession, now: Now, template_id: DbId
) -> HTMLResponse:
    schedule.delete_template(db, user.id, template_id, now)
    return _schedule_partial(request, db, user, now)


@router.post("/time-offs", response_class=HTMLResponse, status_code=201)
def create_time_off(
    request: Request,
    user: AcademicUser,
    db: DbSession,
    now: Now,
    form: Annotated[TimeOffCreate, Form()],
) -> HTMLResponse:
    schedule.add_time_off(db, user.id, form.day, now)
    return _schedule_partial(request, db, user, now, status_code=201)


@router.delete("/time-offs/{time_off_id}", response_class=HTMLResponse)
def remove_time_off(
    request: Request, user: AcademicUser, db: DbSession, now: Now, time_off_id: DbId
) -> HTMLResponse:
    schedule.delete_time_off(db, user.id, time_off_id, now)
    return _schedule_partial(request, db, user, now)


@router.post("/appointments/{appointment_id}/status", response_class=HTMLResponse)
def change_appointment_status(
    request: Request,
    user: AcademicUser,
    db: DbSession,
    now: Now,
    appointment_id: DbId,
    form: Annotated[AppointmentStatusChange, Form()],
) -> HTMLResponse:
    appointments.change_by_academic(db, user.id, appointment_id, form.status, now)
    return _appointment_partial(request, db, user, now)


@router.post("/settings", response_class=HTMLResponse)
def change_settings(
    request: Request,
    user: AcademicUser,
    db: DbSession,
    now: Now,
    form: Annotated[ApprovalSettings, Form()],
) -> HTMLResponse:
    appointments.set_auto_confirm(db, user.id, form.auto_confirm)
    return _appointment_partial(request, db, user, now)


def _appointment_context(db: Session, user: User, now: datetime) -> dict[str, Any]:
    return {
        "appointments": appointments.list_active_for_academic(db, user.id, now),
        "auto_confirm": appointments.is_auto_confirm(db, user.id),
    }


def _appointment_partial(request: Request, db: Session, user: User, now: datetime) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "partials/academic_appointments.html", _appointment_context(db, user, now)
    )


def _schedule_context(db: Session, user: User, now: datetime) -> dict[str, Any]:
    return {
        "availability": schedule.list_templates(db, user.id),
        "time_offs": schedule.list_time_offs(db, user.id, now),
        "slot_days": schedule.upcoming_slots_by_day(db, user.id, now),
    }


def _schedule_partial(
    request: Request, db: Session, user: User, now: datetime, status_code: int = 200
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "partials/schedule.html",
        _schedule_context(db, user, now),
        status_code=status_code,
    )
