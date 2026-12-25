from collections.abc import Callable
from typing import Annotated

from fastapi import Cookie, Depends
from sqlalchemy.orm import Session

from app.config import ACCESS_TOKEN_COOKIE, get_settings
from app.db import get_db
from app.models import User, UserRole
from app.services import errors
from app.services.security import read_access_token

DbSession = Annotated[Session, Depends(get_db)]


def get_optional_user(
    db: DbSession,
    token: Annotated[str | None, Cookie(alias=ACCESS_TOKEN_COOKIE)] = None,
) -> User | None:
    if token is None:
        return None
    user_id = read_access_token(token, get_settings().secret_key)
    # Rol token'da değil veritabanında okunur: silinen hesap veya değişen rol hemen etkili olur.
    return db.get(User, user_id) if user_id is not None else None


def get_current_user(user: Annotated[User | None, Depends(get_optional_user)]) -> User:
    if user is None:
        raise errors.AppError(errors.NOT_AUTHENTICATED, "Devam etmek için giriş yapın.", 401)
    return user


def require_role(*roles: UserRole) -> Callable[[User], User]:
    def check_role(user: Annotated[User, Depends(get_current_user)]) -> User:
        if user.role not in roles:
            raise errors.AppError(errors.FORBIDDEN, "Bu işlem için yetkiniz yok.", 403)
        return user

    return check_role


OptionalUser = Annotated[User | None, Depends(get_optional_user)]
StudentUser = Annotated[User, Depends(require_role(UserRole.STUDENT))]
AcademicUser = Annotated[User, Depends(require_role(UserRole.ACADEMIC))]
AdminUser = Annotated[User, Depends(require_role(UserRole.ADMIN))]
