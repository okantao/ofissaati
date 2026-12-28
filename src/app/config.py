from functools import lru_cache
from typing import Final

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# İş kuralı sabitleri (docs/01_PRD.md → MVP Kapsamı). Kod içine sayı gömülmez, buradan okunur.
MAX_ACTIVE_APPOINTMENTS: Final = 2
CANCEL_DEADLINE_HOURS: Final = 2
NO_SHOW_LIMIT: Final = 3
BAN_DAYS: Final = 7
SLOT_HORIZON_DAYS: Final = 14
STATS_PAST_DAYS: Final = 30
SLOT_MINUTES_MIN: Final = 5
SLOT_MINUTES_MAX: Final = 120

ACCESS_TOKEN_COOKIE: Final = "access_token"
ACCESS_TOKEN_MINUTES: Final = 120
PASSWORD_MIN_LENGTH: Final = 8
PASSWORD_MAX_LENGTH: Final = 128

DISPLAY_TIMEZONE: Final = "Europe/Istanbul"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    secret_key: str
    environment: str = "development"
    log_level: str = "INFO"

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @field_validator("database_url")
    @classmethod
    def use_psycopg_driver(cls, value: str) -> str:
        # Render/Neon "postgres://" veya "postgresql://" verir; SQLAlchemy psycopg3 sürücüsünü
        # ancak açıkça "postgresql+psycopg://" yazılırsa seçer.
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value.removeprefix(prefix)
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
