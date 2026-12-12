import os

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.db import engine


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
