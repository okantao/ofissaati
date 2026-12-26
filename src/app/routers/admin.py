from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.dependencies import AdminUser, DbId, DbSession, Now
from app.schemas.schedule import HolidayCreate
from app.schemas.user import UserCreate
from app.services.clock import local_day
from app.services.schedule import add_holiday, delete_holiday, list_holidays
from app.services.users import create_user, list_users
from app.templating import templates

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("", response_class=HTMLResponse)
def admin_page(request: Request, user: AdminUser, db: DbSession, now: Now) -> HTMLResponse:
    context = {
        "user": user,
        "accounts": list_users(db),
        "holidays": list_holidays(db, now),
        "today": local_day(now),
    }
    return templates.TemplateResponse(request, "admin.html", context)


@router.post("/users", response_class=HTMLResponse, status_code=201)
def add_user(
    request: Request, _: AdminUser, db: DbSession, form: Annotated[UserCreate, Form()]
) -> HTMLResponse:
    account = create_user(
        db, email=form.email, full_name=form.full_name, role=form.role, password=form.password
    )
    return templates.TemplateResponse(
        request, "partials/user_row.html", {"account": account}, status_code=201
    )


@router.post("/holidays", response_class=HTMLResponse, status_code=201)
def create_holiday(
    request: Request,
    _: AdminUser,
    db: DbSession,
    now: Now,
    form: Annotated[HolidayCreate, Form()],
) -> HTMLResponse:
    add_holiday(db, day=form.day, name=form.name, now=now)
    return _holiday_list(request, db, now, status_code=201)


@router.delete("/holidays/{holiday_id}", response_class=HTMLResponse)
def remove_holiday(
    request: Request, _: AdminUser, db: DbSession, now: Now, holiday_id: DbId
) -> HTMLResponse:
    delete_holiday(db, holiday_id, now)
    return _holiday_list(request, db, now)


def _holiday_list(
    request: Request, db: Session, now: datetime, status_code: int = 200
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "partials/holidays.html",
        {"holidays": list_holidays(db, now)},
        status_code=status_code,
    )
