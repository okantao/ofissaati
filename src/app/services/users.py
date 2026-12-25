from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import AcademicProfile, User, UserRole
from app.services import errors
from app.services.security import hash_password, verify_password

EMAIL_UNIQUE_CONSTRAINT = "uq_users_email"


def normalize_email(email: str) -> str:
    return email.strip().lower()


@lru_cache
def _dummy_hash() -> str:
    return hash_password("var-olmayan-kullanici")


def authenticate(session: Session, email: str, password: str) -> User:
    user = session.scalar(select(User).where(User.email == normalize_email(email)))
    # Kullanıcı yoksa da hash doğrulanır; yanıt süresi e-postanın kayıtlı olduğunu ele vermesin.
    password_ok = verify_password(password, user.password_hash if user else _dummy_hash())
    if user is None or not password_ok:
        raise errors.AppError(errors.INVALID_CREDENTIALS, "E-posta veya şifre hatalı.", 401)
    return user


def create_user(
    session: Session, *, email: str, full_name: str, role: UserRole, password: str
) -> User:
    user = User(
        email=normalize_email(email),
        full_name=full_name.strip(),
        role=role,
        password_hash=hash_password(password),
    )
    session.add(user)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        if exc.orig.diag.constraint_name == EMAIL_UNIQUE_CONSTRAINT:
            raise errors.AppError(
                errors.DUPLICATE, "Bu e-posta adresiyle kayıtlı bir hesap var.", 409
            ) from exc
        raise
    if role is UserRole.ACADEMIC:
        session.add(AcademicProfile(user_id=user.id))
    session.commit()
    return user


def list_users(session: Session) -> list[User]:
    return list(session.scalars(select(User).order_by(User.full_name, User.id)))
