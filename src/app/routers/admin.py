from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse

from app.dependencies import AdminUser, DbSession
from app.schemas.user import UserCreate
from app.services.users import create_user, list_users
from app.templating import templates

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("", response_class=HTMLResponse)
def admin_page(request: Request, user: AdminUser, db: DbSession) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "admin.html", {"user": user, "accounts": list_users(db)}
    )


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
