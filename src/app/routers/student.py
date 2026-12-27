from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Form, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.dependencies import DbId, DbSession, Now, StudentUser
from app.models import User
from app.schemas.appointment import AppointmentCreate
from app.services import appointments, schedule
from app.services.users import get_academic, list_academics
from app.templating import templates

router = APIRouter(prefix="/student", tags=["student"])

# Slot listesi bu olayı dinler ve randevu alınınca/iptal edilince kendini yeniler.
APPOINTMENTS_CHANGED = {"HX-Trigger": "appointments-changed"}


@router.get("", response_class=HTMLResponse)
def student_page(request: Request, user: StudentUser, db: DbSession, now: Now) -> HTMLResponse:
    context = {
        "user": user,
        "academics": list_academics(db),
        "appointments": appointments.list_for_student(db, user.id, now),
    }
    return templates.TemplateResponse(request, "student.html", context)


@router.get("/slots", response_class=HTMLResponse)
def available_slots(
    request: Request,
    _: StudentUser,
    db: DbSession,
    now: Now,
    academic_id: Annotated[int, Query(ge=1, le=2**31 - 1)],
) -> HTMLResponse:
    academic = get_academic(db, academic_id)
    schedule.refresh_slots(db, academic.id, now)
    context = {
        "academic": academic,
        "slot_days": schedule.available_slots_by_day(db, academic.id, now),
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


def _appointment_list(
    request: Request, db: Session, user: User, now: datetime, status_code: int = 200
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "partials/student_appointments.html",
        {"appointments": appointments.list_for_student(db, user.id, now)},
        status_code=status_code,
        headers=APPOINTMENTS_CHANGED,
    )
