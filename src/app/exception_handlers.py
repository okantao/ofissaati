from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.services import errors


async def handle_app_error(_: Request, exc: errors.AppError) -> JSONResponse:
    return JSONResponse(errors.error_body(exc.code, exc.message), status_code=exc.status_code)


async def handle_http_exception(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = errors.CODE_BY_STATUS.get(exc.status_code, errors.INTERNAL_ERROR)
    message = exc.detail if isinstance(exc.detail, str) else "İstek işlenemedi."
    if exc.status_code == 404 and message == "Not Found":
        message = "Kayıt bulunamadı."
    return JSONResponse(
        errors.error_body(code, message), status_code=exc.status_code, headers=exc.headers
    )


async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    fields = ", ".join(".".join(str(p) for p in e["loc"][1:]) or "istek" for e in exc.errors())
    message = f"Geçersiz alan: {fields}" if fields else "Geçersiz istek."
    return JSONResponse(errors.error_body(errors.VALIDATION_ERROR, message), status_code=422)


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(errors.AppError, handle_app_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_exception)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
