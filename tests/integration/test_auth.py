from collections.abc import Callable
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import ACCESS_TOKEN_COOKIE, ACCESS_TOKEN_MINUTES, get_settings
from app.models import User, UserRole
from app.services.clock import utc_now
from app.services.security import create_access_token
from tests.integration.conftest import PASSWORD

pytestmark = pytest.mark.integration

HOMES = {
    UserRole.STUDENT: "/student",
    UserRole.ACADEMIC: "/academic",
    UserRole.ADMIN: "/admin",
}


def test_login_sets_http_only_cookie(client: TestClient, make_user: Callable[..., User]) -> None:
    user = make_user(UserRole.STUDENT)

    response = client.post("/auth/login", data={"email": user.email, "password": PASSWORD})

    assert response.status_code == 204
    assert response.headers["HX-Redirect"] == "/"
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{ACCESS_TOKEN_COOKIE}=")
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert "Secure" not in cookie


def test_cookie_is_secure_in_production(
    client: TestClient, make_user: Callable[..., User], monkeypatch: pytest.MonkeyPatch
) -> None:
    user = make_user(UserRole.STUDENT)
    monkeypatch.setattr(get_settings(), "environment", "production")

    response = client.post("/auth/login", data={"email": user.email, "password": PASSWORD})

    assert "Secure" in response.headers["set-cookie"]


def test_nul_character_in_email_is_rejected(client: TestClient) -> None:
    response = client.post("/auth/login", data={"email": "a\x00@example.edu", "password": "x"})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_login_ignores_email_case_and_spaces(
    client: TestClient, make_user: Callable[..., User]
) -> None:
    make_user(UserRole.STUDENT, email="ogrenci@example.edu")

    response = client.post(
        "/auth/login", data={"email": " Ogrenci@Example.edu ", "password": PASSWORD}
    )

    assert response.status_code == 204


def test_wrong_password_and_unknown_email_look_the_same(
    client: TestClient, make_user: Callable[..., User]
) -> None:
    user = make_user(UserRole.STUDENT)

    wrong = client.post("/auth/login", data={"email": user.email, "password": "yanlis"})
    unknown = client.post("/auth/login", data={"email": "yok@example.edu", "password": PASSWORD})

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert wrong.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert "set-cookie" not in wrong.headers


def test_login_without_password_is_invalid(client: TestClient) -> None:
    response = client.post("/auth/login", data={"email": "a@example.edu"})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize("role", list(UserRole))
def test_home_redirects_to_role_page(
    client: TestClient, login_as: Callable[[UserRole], User], role: UserRole
) -> None:
    user = login_as(role)

    response = client.get("/")

    assert response.url.path == HOMES[role]
    assert response.status_code == 200
    assert user.full_name in response.text


@pytest.mark.parametrize("role", list(UserRole))
@pytest.mark.parametrize("page_role", list(UserRole))
def test_pages_are_limited_to_their_role(
    client: TestClient,
    login_as: Callable[[UserRole], User],
    role: UserRole,
    page_role: UserRole,
) -> None:
    login_as(role)

    response = client.get(HOMES[page_role])

    if role is page_role:
        assert response.status_code == 200
    else:
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "FORBIDDEN"


@pytest.mark.parametrize("path", HOMES.values())
def test_pages_require_login(client: TestClient, path: str) -> None:
    api_response = client.get(path)
    browser_response = client.get(path, headers={"accept": "text/html"})

    assert api_response.status_code == browser_response.status_code == 401
    assert api_response.json()["error"]["code"] == "NOT_AUTHENTICATED"
    assert 'hx-post="/auth/login"' in browser_response.text


def test_logout_ends_the_session(client: TestClient, login_as: Callable[[UserRole], User]) -> None:
    login_as(UserRole.STUDENT)

    response = client.post("/auth/logout")

    assert response.status_code == 204
    assert response.headers["HX-Redirect"] == "/login"
    assert client.get("/student").status_code == 401


def test_expired_token_is_rejected(client: TestClient, make_user: Callable[..., User]) -> None:
    user = make_user(UserRole.STUDENT)
    issued_at = utc_now() - timedelta(minutes=ACCESS_TOKEN_MINUTES + 1)
    client.cookies.set(
        ACCESS_TOKEN_COOKIE, create_access_token(user.id, issued_at, get_settings().secret_key)
    )

    assert client.get("/student").status_code == 401


def test_token_of_deleted_user_is_rejected(
    client: TestClient, login_as: Callable[[UserRole], User], db_session: Session
) -> None:
    db_session.delete(login_as(UserRole.STUDENT))
    db_session.commit()

    assert client.get("/student").status_code == 401
