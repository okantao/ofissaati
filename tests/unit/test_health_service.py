from sqlalchemy.exc import OperationalError

from app.services.health import is_database_healthy


class _FakeSession:
    def __init__(self, fail: bool) -> None:
        self.fail = fail

    def execute(self, *_: object) -> None:
        if self.fail:
            raise OperationalError("SELECT 1", {}, Exception("down"))


def test_healthy_when_select_succeeds() -> None:
    assert is_database_healthy(_FakeSession(fail=False)) is True


def test_unhealthy_when_select_fails() -> None:
    assert is_database_healthy(_FakeSession(fail=True)) is False
