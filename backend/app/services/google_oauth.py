"""Google sign-in: authorization code flow with PKCE.

Flow
1. `start()` stores a PKCE verifier (and the consent flags the user ticked) in short-lived
   storage under a random `state`, and returns the Google authorization URL.
2. Google redirects the browser to the frontend with `code` and `state`. The frontend posts
   both to `callback()`.
3. `callback()` redeems `state` exactly once, exchanges the code (server to server, with the
   client secret and the PKCE verifier), verifies the ID token signature and claims, and
   requires `email_verified`.

Account linking rules
- An existing Google link signs that user in.
- A local account with the same email is linked only because Google asserts the address is
  verified. If the local account's email was never verified, someone may have pre-registered
  it with a password the real owner does not know. In that case the password is removed and
  all sessions are revoked before linking.
- A brand-new account needs the Terms and age confirmations, otherwise `consent_required`.
"""

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.core.kv import KeyValueStore
from app.core.tokens import generate_token, pkce_challenge, pkce_verifier
from app.models.identity import OAuthAccount, User
from app.repositories.users import AuthRepository, UserRepository
from app.services.accounts import create_user_with_defaults
from app.services.auth_service import AuthService, ClientInfo, IssuedTokens

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105  (public endpoint URL)
JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = ("https://accounts.google.com", "accounts.google.com")
STATE_TTL_SECONDS = 600

IdTokenVerifier = Callable[[str, str], Awaitable[dict[str, Any]]]


_jwks_client: jwt.PyJWKClient | None = None


def _get_jwks_client() -> jwt.PyJWKClient:
    """One shared client, so Google's signing keys are cached between sign-ins (PyJWT refreshes them)."""
    global _jwks_client
    if _jwks_client is None:
        _jwks_client = jwt.PyJWKClient(JWKS_URL, cache_keys=True)
    return _jwks_client


async def verify_google_id_token(id_token: str, client_id: str) -> dict[str, Any]:
    """Verify signature (Google's published keys), audience, issuer and expiry."""

    def _verify() -> dict[str, Any]:
        signing_key = _get_jwks_client().get_signing_key_from_jwt(id_token)
        return jwt.decode(
            id_token,
            signing_key.key,
            algorithms=["RS256"],
            audience=client_id,
            issuer=list(ISSUERS),
            options={"require": ["exp", "iat", "aud", "iss", "sub"]},
        )

    try:
        return await asyncio.to_thread(_verify)
    except jwt.PyJWTError as exc:
        raise AppError(
            "Google sign-in could not be verified.", code="oauth_invalid_token", status_code=400
        ) from exc


class GoogleOAuthService:
    def __init__(
        self,
        db: AsyncSession,
        settings: Settings,
        kv: KeyValueStore,
        auth_service: AuthService,
        http: httpx.AsyncClient,
        verify_id_token: IdTokenVerifier = verify_google_id_token,
    ) -> None:
        self.db, self.s, self.kv, self.auth_service, self.http = db, settings, kv, auth_service, http
        self.verify_id_token = verify_id_token
        self.users = UserRepository(db)
        self.auth = AuthRepository(db)

    def _require_configured(self) -> tuple[str, str, str]:
        client_id, secret, redirect = (
            self.s.google_client_id,
            self.s.google_client_secret,
            self.s.google_redirect_uri,
        )
        if not client_id or not secret or not redirect:
            raise AppError("Google sign-in is not configured.", code="oauth_not_configured", status_code=503)
        return client_id, secret.get_secret_value(), redirect

    async def start(self, *, accept_terms: bool, confirm_age: bool) -> str:
        client_id, _, redirect = self._require_configured()
        state, verifier = generate_token(24), pkce_verifier()
        payload = json.dumps({"v": verifier, "terms": accept_terms, "age": confirm_age})
        await self.kv.set(f"oauth:google:{state}", payload, STATE_TTL_SECONDS)
        query = urlencode(
            {
                "client_id": client_id,
                "redirect_uri": redirect,
                "response_type": "code",
                "scope": "openid email profile",
                "state": state,
                "code_challenge": pkce_challenge(verifier),
                "code_challenge_method": "S256",
                "prompt": "select_account",
            }
        )
        return f"{AUTH_URL}?{query}"

    async def callback(self, code: str, state: str, client: ClientInfo) -> IssuedTokens:
        client_id, client_secret, redirect = self._require_configured()
        raw = await self.kv.pop(f"oauth:google:{state}")
        if raw is None:
            raise AppError(
                "This sign-in attempt expired. Please try again.", code="oauth_invalid_state", status_code=400
            )
        saved = json.loads(raw)

        try:
            response = await self.http.post(
                TOKEN_URL,
                data={
                    "code": code,
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": redirect,
                    "grant_type": "authorization_code",
                    "code_verifier": saved["v"],
                },
                timeout=15,
            )
        except httpx.HTTPError as exc:
            raise AppError(
                "Google could not be reached. Try again.", code="oauth_unavailable", status_code=502
            ) from exc
        if response.status_code != 200:
            raise AppError("Google rejected the sign-in.", code="oauth_exchange_failed", status_code=400)
        id_token = response.json().get("id_token")
        if not id_token:
            raise AppError(
                "Google did not return an identity.", code="oauth_exchange_failed", status_code=400
            )

        claims = await self.verify_id_token(id_token, client_id)
        email = str(claims.get("email", "")).strip().lower()
        if not email or claims.get("email_verified") is not True:
            raise AppError(
                "Your Google email address is not verified.", code="oauth_email_unverified", status_code=400
            )

        user = await self._resolve_user(claims, email, saved)
        return await self.auth_service.issue_for_user(user, client, action="auth.login_google")

    async def _resolve_user(self, claims: dict[str, Any], email: str, saved: dict[str, Any]) -> User:
        now = self.auth_service.clock()
        sub = str(claims["sub"])
        linked = await self.users.get_oauth_account("google", sub)
        if linked is not None:
            user = await self.users.get(linked.user_id)
            if user is None:  # cannot happen with the cascade, but fail closed
                raise AppError("Account not found.", code="oauth_account_missing", status_code=400)
            return user

        user = await self.users.get_by_email(email)
        if user is not None:
            if user.email_verified_at is None:
                # Pre-registration protection: the password may belong to someone else.
                user.password_hash = None
                user.email_verified_at = now
                await self.auth.revoke_all_for_user(user.id, now, "oauth_link_takeover_protection")
        else:
            if not (saved.get("terms") and saved.get("age")):
                raise AppError(
                    "Please accept the Terms and confirm you are 16 or older to create an account.",
                    code="consent_required",
                    status_code=422,
                )
            name = " ".join(str(claims.get("name") or email.split("@")[0]).split())[:120] or "Learner"
            try:
                user = await create_user_with_defaults(
                    self.db, email=email, full_name=name, password_hash=None, email_verified=True, now=now
                )
            except IntegrityError:
                await self.db.rollback()
                raise AppError("Please try signing in again.", code="oauth_retry", status_code=409) from None

        self.db.add(OAuthAccount(user_id=user.id, provider="google", provider_user_id=sub, email=email))
        self.auth.add_audit(action="auth.oauth_linked", actor_user_id=user.id, meta={"provider": "google"})
        await self.db.flush()
        return user
