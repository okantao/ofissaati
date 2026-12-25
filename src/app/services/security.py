from datetime import datetime, timedelta
from typing import Final

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.config import ACCESS_TOKEN_MINUTES

JWT_ALGORITHM: Final = "HS256"

# OWASP'ın önerdiği alt sınır (19 MiB). Kütüphane varsayılanı olan 64 MiB, eşzamanlı girişlerde
# ücretsiz Render servisinin 512 MB belleğini zorlar.
_hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def create_access_token(user_id: int, now: datetime, secret_key: str) -> str:
    expires_at = now + timedelta(minutes=ACCESS_TOKEN_MINUTES)
    payload = {"sub": str(user_id), "iat": now, "exp": expires_at}
    return jwt.encode(payload, secret_key, algorithm=JWT_ALGORITHM)


def read_access_token(token: str, secret_key: str) -> int | None:
    """Token geçerliyse kullanıcı id'sini, bozuk veya süresi dolmuşsa None döner."""
    try:
        payload = jwt.decode(
            token,
            secret_key,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "exp"]},
        )
        return int(payload["sub"])
    except (jwt.InvalidTokenError, ValueError):
        return None
