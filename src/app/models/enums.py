from enum import StrEnum
from typing import Final

from sqlalchemy import Enum


class UserRole(StrEnum):
    STUDENT = "student"
    ACADEMIC = "academic"
    ADMIN = "admin"


class AppointmentStatus(StrEnum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    COMPLETED = "COMPLETED"
    NO_SHOW = "NO_SHOW"
    CANCELLED = "CANCELLED"


ACTIVE_STATUSES: Final = (AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED)


def enum_column_type(enum_class: type[StrEnum], name: str) -> Enum:
    # Yerel PostgreSQL ENUM yerine VARCHAR + CHECK: değer eklemek/çıkarmak sıradan bir
    # migration olur, downgrade'de geride tip kalmaz.
    return Enum(
        enum_class,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=lambda members: [member.value for member in members],
    )
