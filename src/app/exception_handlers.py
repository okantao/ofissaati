from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.services import errors
from app.templating import templates


async def handle_app_error(request: Request, exc: errors.AppError) -> Response:
    # Tarayıcıda korumalı bir sayfayı açan kişi ham JSON yerine giriş formunu görür.
    if exc.code == errors.NOT_AUTHENTICATED and "text/html" in request.headers.get("accept", ""):
        return templates.TemplateResponse(request, "login.html", status_code=exc.status_code)
    return JSONResponse(errors.error_body(exc.code, exc.message), status_code=exc.status_code)


async def handle_http_exception(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = errors.CODE_BY_STATUS.get(exc.status_code, errors.INTERNAL_ERROR)
    message = exc.detail if isinstance(exc.detail, str) else "İstek işlenemedi."
    if exc.status_code == 404 and message == "Not Found":
        message = "Kayıt bulunamadı."
    if exc.status_code == 405:
        message = "Bu adres için geçersiz istek yöntemi."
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
