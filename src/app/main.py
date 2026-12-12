from fastapi import FastAPI

from app.config import get_settings
from app.exception_handlers import register_exception_handlers
from app.observability import configure_logging, log_requests
from app.routers import health


def create_app() -> FastAPI:
    configure_logging(get_settings().log_level)
    app = FastAPI(title="OfisSaati")
    app.middleware("http")(log_requests)
    register_exception_handlers(app)
    app.include_router(health.router)
    return app


app = create_app()
