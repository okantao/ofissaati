import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.exception_handlers import register_exception_handlers
from app.observability import log_requests
from app.services import errors


def _build_app() -> FastAPI:
    app = FastAPI()
    app.middleware("http")(log_requests)
    register_exception_handlers(app)

    @app.get("/slot-taken")
    def slot_taken() -> None:
        raise errors.AppError(errors.SLOT_TAKEN, "Bu slot dolu.", 409)

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("gizli iç ayrıntı")

    @app.get("/items/{item_id}")
    def item(item_id: int) -> dict[str, int]:
        return {"id": item_id}

    return app


@pytest.fixture
def client() -> TestClient:
    return TestClient(_build_app(), raise_server_exceptions=False)


def test_app_error_uses_standard_body(client: TestClient) -> None:
    response = client.get("/slot-taken")

    assert response.status_code == 409
    assert response.json() == {"error": {"code": "SLOT_TAKEN", "message": "Bu slot dolu."}}


def test_unknown_route_returns_not_found_code(client: TestClient) -> None:
    response = client.get("/yok")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_wrong_method_returns_turkish_error(client: TestClient) -> None:
    response = client.post("/slot-taken")

    assert response.status_code == 405
    assert response.json()["error"] == {
        "code": "METHOD_NOT_ALLOWED",
        "message": "Bu adres için geçersiz istek yöntemi.",
    }


def test_validation_error_returns_422(client: TestClient) -> None:
    response = client.get("/items/abc")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_unexpected_error_hides_stack_trace_but_logs_it(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="app"):
        response = client.get("/boom")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "gizli iç ayrıntı" not in response.text
    assert any(r.exc_info for r in caplog.records)


def test_each_request_is_logged_with_fields(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="app.request"):
        client.get("/items/1")

    record = next(r for r in caplog.records if r.getMessage() == "request")
    assert (record.method, record.path, record.status) == ("GET", "/items/1", 200)
    assert record.duration_ms >= 0
