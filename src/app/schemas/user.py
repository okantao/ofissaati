from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

from app.config import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH
from app.models import UserRole
from app.schemas.text import NoNul

Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
    NoNul,
]
FullName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120), NoNul
]
Password = Annotated[
    str, StringConstraints(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)
]


class AccountFields(BaseModel):
    email: Email
    full_name: FullName
    password: Password


class UserCreate(AccountFields):
    # Sekreter hesabı arayüzden açılamaz; yalnızca app.create_admin komutuyla oluşturulur.
    role: Literal[UserRole.STUDENT, UserRole.ACADEMIC]
