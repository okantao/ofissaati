from datetime import UTC, datetime


def utc_now() -> datetime:
    """Uygulamadaki tek saat kaynağı; testler bunun yerine sabit bir `now` verir."""
    return datetime.now(UTC)
