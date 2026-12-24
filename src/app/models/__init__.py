# Tüm modeller burada import edilir; Alembic autogenerate Base.metadata'yı buradan görür.
from app.models.appointment import Appointment, WaitlistEntry
from app.models.enums import ACTIVE_STATUSES, AppointmentStatus, UserRole
from app.models.notification import Notification
from app.models.schedule import AvailabilityTemplate, Holiday, Slot, TimeOff
from app.models.user import AcademicProfile, User

__all__ = [
    "ACTIVE_STATUSES",
    "AcademicProfile",
    "Appointment",
    "AppointmentStatus",
    "AvailabilityTemplate",
    "Holiday",
    "Notification",
    "Slot",
    "TimeOff",
    "User",
    "UserRole",
    "WaitlistEntry",
]
