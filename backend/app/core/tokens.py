"""Opaque token and PKCE helpers. Standard library only.

Opaque tokens (refresh, email verification, password reset) carry 256 bits of
randomness, so a plain SHA-256 of the token is a sufficient storage hash. Only the
hash is stored. The raw value is shown once to the client or emailed.
"""

import base64
import hashlib
import hmac
import secrets


def generate_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def pkce_verifier() -> str:
    """RFC 7636 code_verifier: 43-128 unreserved characters."""
    return secrets.token_urlsafe(64)


def pkce_challenge(verifier: str) -> str:
    """RFC 7636 S256 code_challenge."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
