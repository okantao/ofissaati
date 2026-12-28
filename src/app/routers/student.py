from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Form, Query, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session

from app.dependencies import DbId, DbSession, Now, StudentUser
from app.models import User
from app.schemas.appointment import AppointmentCreate
from app.services import appointments, notifications, schedule, waitlist
from app.services.ics import build_ics
from app.services.users import get_academic, list_academics
from app.templating import templates

router = APIRouter(prefix="/student", tags=["student"])

# Slot listesi bu olayı dinler ve randevu alınınca/iptal edilince kendini yeniler.
APPOINTMENTS_CHANGED = {"HX-Trigger": "appointments-changed"}


@router.get("", response_class=HTMLResponse)
def student_page(request: Request, user: StudentUser, db: DbSession, now: Now) -> HTMLResponse:
    context = _appointment_context(db, user, now) | {
        "user": user,
        "academics": list_academics(db),
        "notifications": notifications.list_unread(db, user.id),
    }
    return templates.TemplateResponse(request, "student.html", context)


@router.get("/slots", response_class=HTMLResponse)
def available_slots(
    request: Request,
    user: StudentUser,
    db: DbSession,
    now: Now,
    academic_id: Annotated[int, Query(ge=1, le=2**31 - 1)],
) -> HTMLResponse:
    academic = get_academic(db, academic_id)
    schedule.refresh_slots(db, academic.id, now)
    context = {
        "academic": academic,
        "slot_days": schedule.slot_options_by_day(db, academic.id, user.id, now),
    }
    return templates.TemplateResponse(request, "partials/available_slots.html", context)


@router.post("/appointments", response_class=HTMLResponse, status_code=201)
def create_appointment(
    request: Request,
    user: StudentUser,
    db: DbSession,
    now: Now,
    form: Annotated[AppointmentCreate, Form()],
) -> HTMLResponse:
    appointments.book_slot(db, user.id, form.slot_id, now)
    return _appointment_list(request, db, user, now, status_code=201)


@router.post("/appointments/{appointment_id}/cancel", response_class=HTMLResponse)
def cancel_appointment(
    request: Request, user: StudentUser, db: DbSession, now: Now, appointment_id: DbId
) -> HTMLResponse:
    appointments.cancel_by_student(db, user.id, appointment_id, now)
    return _appointment_list(request, db, user, now)


@router.get("/appointments/{appointment_id}/calendar.ics")
def download_calendar(user: StudentUser, db: DbSession, now: Now, appointment_id: DbId) -> Response:
    item = appointments.get_own_appointment(db, user.id, appointment_id)
    return Response(
        build_ics(item, now),
        media_type="text/calendar",
        headers={"Content-Disposition": f'attachment; filename="randevu-{item.id}.ics"'},
    )


@router.post("/slots/{slot_id}/waitlist", response_class=HTMLResponse, status_code=201)
def join_waitlist(
    request: Request, user: StudentUser, db: DbSession, now: Now, slot_id: DbId
) -> HTMLResponse:
    waitlist.join(db, user.id, slot_id, now)
    return _appointment_list(request, db, user, now, status_code=201)


@router.delete("/waitlist/{entry_id}", response_class=HTMLResponse)
def leave_waitlist(
    request: Request, user: StudentUser, db: DbSession, now: Now, entry_id: DbId
) -> HTMLResponse:
    waitlist.leave(db, user.id, entry_id)
    return _appointment_list(request, db, user, now)


@router.post("/notifications/{notification_id}/read", response_class=HTMLResponse)
def read_notification(
    request: Request, user: StudentUser, db: DbSession, now: Now, notification_id: DbId
) -> HTMLResponse:
    notifications.mark_read(db, user.id, notification_id, now)
    return templates.TemplateResponse(
        request,
        "partials/notifications.html",
        {"notifications": notifications.list_unread(db, user.id)},
    )


def _appointment_context(db: Session, user: User, now: datetime) -> dict[str, Any]:
    return {
        "appointments": appointments.list_for_student(db, user.id, now),
        "waitlist": waitlist.list_for_student(db, user.id, now),
    }


def _appointment_list(
    request: Request, db: Session, user: User, now: datetime, status_code: int = 200
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "partials/student_appointments.html",
        _appointment_context(db, user, now),
        status_code=status_code,
        headers=APPOINTMENTS_CHANGED,
    )
