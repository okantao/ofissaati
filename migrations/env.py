from logging.config import fileConfig

from alembic import context

import app.models  # noqa: F401  (modelleri Base.metadata'ya kaydeder)
from app.db import Base, engine

config = context.config
# Testler Config'i dosyasız kurar; böylece pytest'in log yakalaması bozulmaz.
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def run_migrations() -> None:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    raise SystemExit("Offline (--sql) mod desteklenmiyor; veritabanı bağlantısı gerekir.")
run_migrations()
