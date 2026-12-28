from datetime import UTC, datetime

import pytest

from app.templating import local_time, percent


def test_local_time_converts_utc_to_istanbul() -> None:
    utc_value = datetime(2026, 12, 15, 9, 30, tzinfo=UTC)

    assert local_time(utc_value) == "15.12.2026 12:30"


def test_local_time_rejects_naive_datetime() -> None:
    with pytest.raises(ValueError):
        local_time(datetime(2026, 12, 15, 9, 30))


@pytest.mark.parametrize(("value", "label"), [(None, "—"), (0.0, "%0"), (0.666, "%67")])
def test_percent(value: float | None, label: str) -> None:
    assert percent(value) == label
