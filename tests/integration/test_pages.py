import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_root_redirects_to_login(client: TestClient) -> None:
    response = client.get("/", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_login_page_renders_htmx_form(client: TestClient) -> None:
    response = client.get("/login")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert 'hx-post="/auth/login"' in response.text
    assert 'name="email"' in response.text
    assert 'name="password"' in response.text


def test_static_assets_are_served(client: TestClient) -> None:
    assert client.get("/static/css/app.css").status_code == 200
    assert client.get("/static/js/app.js").status_code == 200


def test_unknown_page_returns_error_body(client: TestClient) -> None:
    response = client.get("/olmayan-sayfa")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
