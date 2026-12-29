from typing import Final

# Hata kodları tek yerde tutulur; router'lar ve servisler bu sabitleri kullanır.
NOT_AUTHENTICATED: Final = "NOT_AUTHENTICATED"
INVALID_CREDENTIALS: Final = "INVALID_CREDENTIALS"
FORBIDDEN: Final = "FORBIDDEN"
NOT_FOUND: Final = "NOT_FOUND"
SLOT_TAKEN: Final = "SLOT_TAKEN"
DUPLICATE: Final = "DUPLICATE"
TEMPLATE_OVERLAP: Final = "TEMPLATE_OVERLAP"
VALIDATION_ERROR: Final = "VALIDATION_ERROR"
METHOD_NOT_ALLOWED: Final = "METHOD_NOT_ALLOWED"
ACTIVE_LIMIT_REACHED: Final = "ACTIVE_LIMIT_REACHED"
CANCEL_DEADLINE_PASSED: Final = "CANCEL_DEADLINE_PASSED"
STUDENT_BANNED: Final = "STUDENT_BANNED"
INVALID_TRANSITION: Final = "INVALID_TRANSITION"
DB_UNAVAILABLE: Final = "DB_UNAVAILABLE"
INTERNAL_ERROR: Final = "INTERNAL_ERROR"

# HTTPException gibi kod taşımayan hatalar için durum koduna göre varsayılan kod.
CODE_BY_STATUS: Final[dict[int, str]] = {
    401: NOT_AUTHENTICATED,
    403: FORBIDDEN,
    404: NOT_FOUND,
    405: METHOD_NOT_ALLOWED,
    409: DUPLICATE,
    422: VALIDATION_ERROR,
}


class AppError(Exception):
    """Kullanıcıya {"error": {"code", "message"}} olarak dönen bilinen hata."""

    def __init__(self, code: str, message: str, status_code: int) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def error_body(code: str, message: str) -> dict[str, dict[str, str]]:
    return {"error": {"code": code, "message": message}}
