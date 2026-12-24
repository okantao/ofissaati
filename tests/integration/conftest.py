import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.db import engine

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _database_reachable() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except OperationalError:
        return False
    return True


@pytest.fixture(scope="session")
def require_db() -> None:
    # CI'da (REQUIRE_DB=1) veritabanı yoksa test başarısız olur; yerelde Docker yoksa atlanır.
    if _database_reachable():
        return
    if os.environ.get("REQUIRE_DB") == "1":
        pytest.fail("PostgreSQL'e bağlanılamadı (REQUIRE_DB=1).")
    pytest.skip("PostgreSQL çalışmıyor; 'docker compose up -d db' ile başlatın.")


def _alembic_config() -> Config:
    config = Config()
    config.set_main_option("script_location", str(PROJECT_ROOT / "migrations"))
    return config


@pytest.fixture(scope="session")
def migrated_db(require_db: None) -> Config:
    # Şema sıfırlandığı için yalnızca test veritabanında çalışır; geliştirme/canlı DB silinmesin.
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Entegrasyon testleri yalnızca adı '_test' ile biten veritabanında çalışır.")
    config = _alembic_config()
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    return config


@pytest.fixture
def db_session(migrated_db: Config) -> Iterator[Session]:
    # Test ne commit ederse etsin dış transaction geri alınır, testler birbirini etkilemez.
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()
