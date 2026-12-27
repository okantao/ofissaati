from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.exception_handlers import register_exception_handlers
from app.observability import configure_logging, log_requests
from app.routers import academic, admin, auth, health, pages, student
from app.templating import STATIC_DIR


def create_app() -> FastAPI:
    configure_logging(get_settings().log_level)
    app = FastAPI(title="OfisSaati")
    app.middleware("http")(log_requests)
    register_exception_handlers(app)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(admin.router)
    app.include_router(academic.router)
    app.include_router(student.router)
    app.include_router(pages.router)
    return app


app = create_app()
