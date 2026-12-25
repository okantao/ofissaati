import pytest

from app.dependencies import get_current_user, require_role
from app.models import User, UserRole
from app.services.errors import AppError


def test_missing_user_is_unauthenticated() -> None:
    with pytest.raises(AppError) as caught:
        get_current_user(None)

    assert (caught.value.status_code, caught.value.code) == (401, "NOT_AUTHENTICATED")


@pytest.mark.parametrize("allowed", list(UserRole))
@pytest.mark.parametrize("actual", list(UserRole))
def test_only_the_required_role_passes(allowed: UserRole, actual: UserRole) -> None:
    user = User(role=actual)
    check = require_role(allowed)

    if actual is allowed:
        assert check(user) is user
    else:
        with pytest.raises(AppError) as caught:
            check(user)
        assert (caught.value.status_code, caught.value.code) == (403, "FORBIDDEN")
