from typing import Annotated

from fastapi import APIRouter, Form, Response

from app.config import ACCESS_TOKEN_COOKIE, ACCESS_TOKEN_MINUTES, PASSWORD_MAX_LENGTH, get_settings
from app.dependencies import DbSession
from app.schemas.text import NoNul
from app.services.clock import utc_now
from app.services.security import create_access_token
from app.services.users import authenticate

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", status_code=204)
def login(
    db: DbSession,
    email: Annotated[str, Form(max_length=255), NoNul],
    password: Annotated[str, Form(max_length=PASSWORD_MAX_LENGTH)],
) -> Response:
    user = authenticate(db, email, password)
    settings = get_settings()
    response = Response(status_code=204, headers={"HX-Redirect": "/"})
    response.set_cookie(
        ACCESS_TOKEN_COOKIE,
        create_access_token(user.id, utc_now(), settings.secret_key),
        max_age=ACCESS_TOKEN_MINUTES * 60,
        httponly=True,
        samesite="lax",
        secure=settings.is_production,
    )
    return response


@router.post("/logout", status_code=204)
def logout() -> Response:
    # Oturum kontrolü yok: süresi dolmuş token'la da çıkış yapılabilmeli.
    response = Response(status_code=204, headers={"HX-Redirect": "/login"})
    response.delete_cookie(
        ACCESS_TOKEN_COOKIE,
        httponly=True,
        samesite="lax",
        secure=get_settings().is_production,
    )
    return response
