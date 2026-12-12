import pytest

from app.config import Settings


@pytest.mark.parametrize(
    "raw",
    [
        "postgres://u:p@host:5432/db",
        "postgresql://u:p@host:5432/db",
        "postgresql+psycopg://u:p@host:5432/db",
    ],
)
def test_database_url_uses_psycopg_driver(raw: str) -> None:
    settings = Settings(database_url=raw, secret_key="x")

    assert settings.database_url == "postgresql+psycopg://u:p@host:5432/db"


def test_secret_key_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SECRET_KEY", raising=False)

    with pytest.raises(ValueError):
        Settings(database_url="postgresql://u:p@h/db", _env_file=None)
