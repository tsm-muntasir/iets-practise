"""Password hashing (Argon2id) and access-token (JWT) helpers."""

import asyncio
import uuid
from datetime import datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.errors import Unauthorized

_hasher = PasswordHasher()  # argon2id with the library's current recommended defaults
# Verified against when the account does not exist, so response time does not reveal it.
_DUMMY_HASH = _hasher.hash("timing-equalisation-dummy-password")

ACCESS_TOKEN_TYPE = "access"  # noqa: S105  (a claim value, not a credential)
JWT_ALGORITHM = "HS256"


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(_hasher.hash, password)


async def verify_password(password: str, password_hash: str | None) -> tuple[bool, bool]:
    """Return (is_valid, needs_rehash). A missing hash is checked against a dummy hash."""

    def _check() -> tuple[bool, bool]:
        target = password_hash or _DUMMY_HASH
        try:
            _hasher.verify(target, password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False, False
        if password_hash is None:
            return False, False
        return True, _hasher.check_needs_rehash(password_hash)

    return await asyncio.to_thread(_check)


def create_access_token(
    *, user_id: uuid.UUID, secret: str, now: datetime, minutes: int
) -> tuple[str, datetime]:
    expires = now + timedelta(minutes=minutes)
    claims: dict[str, Any] = {
        "sub": str(user_id),
        "typ": ACCESS_TOKEN_TYPE,
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(claims, secret, algorithm=JWT_ALGORITHM), expires


def decode_access_token(token: str, *, secret: str) -> uuid.UUID:
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=[JWT_ALGORITHM],  # never accept the algorithm named by the token
            options={"require": ["sub", "exp", "iat", "typ"]},
        )
        if claims.get("typ") != ACCESS_TOKEN_TYPE:
            raise Unauthorized("Invalid token type.", code="invalid_token")
        return uuid.UUID(claims["sub"])
    except jwt.ExpiredSignatureError as exc:
        raise Unauthorized("Your session has expired.", code="token_expired") from exc
    except (jwt.PyJWTError, ValueError) as exc:
        raise Unauthorized("Invalid credentials.", code="invalid_token") from exc
