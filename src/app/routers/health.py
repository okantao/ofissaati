from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.services import errors
from app.services.health import is_database_healthy

router = APIRouter(tags=["health"])


@router.get("/health")
def health(db: Annotated[Session, Depends(get_db)]) -> JSONResponse:
    if is_database_healthy(db):
        return JSONResponse({"status": "ok", "db": "ok"})
    # Sözleşmedeki status/db alanları korunur, ortak hata gövdesi de eklenir.
    body = {"status": "error", "db": "error"}
    body |= errors.error_body(errors.DB_UNAVAILABLE, "Veritabanına ulaşılamıyor.")
    return JSONResponse(body, status_code=503)
