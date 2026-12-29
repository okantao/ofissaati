from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import create_admin
from app.models import AcademicProfile, User, UserRole
from tests.integration.conftest import PASSWORD

pytestmark = pytest.mark.integration

LoginAs = Callable[[UserRole], User]


def _form(**overrides: str) -> dict[str, str]:
    return {
        "email": "Yeni@example.edu",
        "full_name": "Yeni Kişi",
        "role": "student",
        "password": PASSWORD,
    } | overrides


@pytest.mark.parametrize("role", ["student", "academic"])
def test_admin_creates_account_that_can_log_in(
    client: TestClient, login_as: LoginAs, db_session: Session, role: str
) -> None:
    login_as(UserRole.ADMIN)

    response = client.post("/admin/users", data=_form(role=role))

    assert response.status_code == 201
    assert "yeni@example.edu" in response.text
    assert PASSWORD not in response.text
    created = db_session.scalar(select(User).where(User.email == "yeni@example.edu"))
    assert created.role == role
    assert (db_session.get(AcademicProfile, created.id) is not None) is (role == "academic")
    login = client.post("/auth/login", data={"email": created.email, "password": PASSWORD})
    assert login.status_code == 204


def test_nul_character_is_rejected(client: TestClient, login_as: LoginAs) -> None:
    login_as(UserRole.ADMIN)

    responses = [
        client.post("/admin/users", data=_form(full_name="Ad\x00Soyad")),
        client.post("/admin/users", data=_form(email="a\x00b@example.edu")),
        client.post("/admin/holidays", data={"day": "2099-01-01", "name": "Tatil\x00"}),
    ]

    assert [response.status_code for response in responses] == [422, 422, 422]


def test_duplicate_email_conflicts(client: TestClient, login_as: LoginAs) -> None:
    login_as(UserRole.ADMIN)
    client.post("/admin/users", data=_form())

    response = client.post("/admin/users", data=_form(email="YENI@example.edu"))

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "DUPLICATE"


@pytest.mark.parametrize(
    "overrides",
    [{"email": "adres-degil"}, {"password": "kisa"}, {"full_name": "  "}, {"role": "admin"}],
)
def test_invalid_account_is_rejected(
    client: TestClient, login_as: LoginAs, overrides: dict[str, str]
) -> None:
    login_as(UserRole.ADMIN)

    response = client.post("/admin/users", data=_form(**overrides))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize("role", [UserRole.STUDENT, UserRole.ACADEMIC])
def test_only_admin_creates_accounts(client: TestClient, login_as: LoginAs, role: UserRole) -> None:
    login_as(role)

    assert client.post("/admin/users", data=_form()).status_code == 403


def test_creating_accounts_requires_login(client: TestClient) -> None:
    assert client.post("/admin/users", data=_form()).status_code == 401


def test_admin_page_escapes_names(client: TestClient, login_as: LoginAs) -> None:
    login_as(UserRole.ADMIN)
    client.post("/admin/users", data=_form(full_name="<script>x</script>"))

    page = client.get("/admin").text

    assert "<script>x</script>" not in page
    assert "&lt;script&gt;x&lt;/script&gt;" in page


def test_create_admin_command(db_session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(create_admin, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(create_admin.getpass, "getpass", lambda _: PASSWORD)
    argv = ["--email", "sekreter@example.edu", "--name", "Sekreter"]

    assert create_admin.main(argv) == 0
    created = db_session.scalar(select(User).where(User.email == "sekreter@example.edu"))
    assert created.role is UserRole.ADMIN
    assert create_admin.main(argv) == 1


def test_create_admin_command_rejects_short_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(create_admin.getpass, "getpass", lambda _: "kisa")

    assert create_admin.main(["--email", "s@example.edu", "--name", "Sekreter"]) == 1
