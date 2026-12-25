from typing import Final

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.dependencies import AcademicUser, OptionalUser, StudentUser
from app.models import UserRole
from app.templating import templates

router = APIRouter(tags=["pages"], include_in_schema=False)

HOME_BY_ROLE: Final = {
    UserRole.STUDENT: "/student",
    UserRole.ACADEMIC: "/academic",
    UserRole.ADMIN: "/admin",
}


@router.get("/")
def home(user: OptionalUser) -> RedirectResponse:
    return RedirectResponse(HOME_BY_ROLE[user.role] if user else "/login", status_code=303)


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, user: OptionalUser) -> Response:
    if user:
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(request, "login.html")


@router.get("/student", response_class=HTMLResponse)
def student_page(request: Request, user: StudentUser) -> HTMLResponse:
    return templates.TemplateResponse(request, "student.html", {"user": user})


@router.get("/academic", response_class=HTMLResponse)
def academic_page(request: Request, user: AcademicUser) -> HTMLResponse:
    return templates.TemplateResponse(request, "academic.html", {"user": user})
