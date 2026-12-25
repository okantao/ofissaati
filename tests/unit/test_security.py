from datetime import timedelta

import jwt
import pytest

from app.config import ACCESS_TOKEN_MINUTES
from app.services.clock import utc_now
from app.services.security import (
    create_access_token,
    hash_password,
    read_access_token,
    verify_password,
)

SECRET = "birim-testi-icin-yeterince-uzun-anahtar"
LIFETIME = timedelta(minutes=ACCESS_TOKEN_MINUTES)


def test_password_is_hashed_and_verified() -> None:
    hashed = hash_password("dogru-sifre")

    assert "dogru-sifre" not in hashed
    assert verify_password("dogru-sifre", hashed) is True
    assert verify_password("yanlis-sifre", hashed) is False


def test_malformed_hash_is_rejected() -> None:
    assert verify_password("sifre", "hash-degil") is False


def test_token_round_trip() -> None:
    assert read_access_token(create_access_token(42, utc_now(), SECRET), SECRET) == 42


def test_token_expires_after_its_lifetime() -> None:
    just_expired = utc_now() - LIFETIME - timedelta(seconds=1)
    still_valid = utc_now() - LIFETIME + timedelta(minutes=1)

    assert read_access_token(create_access_token(42, just_expired, SECRET), SECRET) is None
    assert read_access_token(create_access_token(42, still_valid, SECRET), SECRET) == 42


def test_token_signed_with_another_key_is_rejected() -> None:
    token = create_access_token(42, utc_now(), "baska-bir-anahtar-yeterince-uzun-olsun")

    assert read_access_token(token, SECRET) is None


def test_unsigned_token_is_rejected() -> None:
    payload = {"sub": "42", "exp": utc_now() + LIFETIME}

    assert read_access_token(jwt.encode(payload, None, algorithm="none"), SECRET) is None


@pytest.mark.parametrize("payload", [{"sub": "42"}, {"exp": 9999999999}])
def test_token_without_required_claims_is_rejected(payload: dict[str, object]) -> None:
    assert read_access_token(jwt.encode(payload, SECRET, algorithm="HS256"), SECRET) is None


def test_garbage_token_is_rejected() -> None:
    assert read_access_token("token-degil", SECRET) is None
