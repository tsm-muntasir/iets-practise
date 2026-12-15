"""Authentication use cases: register, login, refresh rotation, logout, verification, reset.

Design notes
- Registration and password-reset requests answer identically whether or not the email
  exists, so they cannot be used to enumerate accounts.
- Login failures are generic. A dummy hash is verified for unknown emails so timing is similar.
- Refresh tokens rotate on every use. Re-presenting a rotated token revokes its whole family.
- Every use case commits explicitly. Emails are sent after the commit.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, Forbidden, NotFound, TooManyRequests, Unauthorized
from app.core.password_policy import validate_password
from app.core.rate_limit import RateLimiter
from app.core.security import create_access_token, hash_password, verify_password
from app.core.session_logic import RefreshOutcome, RefreshTokenState, evaluate_refresh
from app.core.tokens import generate_token, hash_token
from app.models.identity import AuthSession, User
from app.repositories.users import AuthRepository, UserRepository
from app.schemas.auth import LoginRequest, RegisterRequest
from app.services.accounts import create_user_with_defaults
from app.services.email import (
    EmailSender,
    already_registered_email,
    password_reset_email,
    verification_email,
)


@dataclass(frozen=True)
class ClientInfo:
    ip: str
    user_agent: str | None = None


@dataclass(frozen=True)
class IssuedTokens:
    access_token: str
    access_expires_at: datetime
    refresh_token: str
    refresh_expires_at: datetime
    session_id: uuid.UUID
    user: User


def utcnow() -> datetime:
    return datetime.now(UTC)


class AuthService:
    def __init__(
        self,
        db: AsyncSession,
        settings: Settings,
        email: EmailSender,
        limiter: RateLimiter,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self.db = db
        self.s = settings
        self.email = email
        self.limiter = limiter
        self.clock = clock
        self.users = UserRepository(db)
        self.auth = AuthRepository(db)

    # ---- helpers -------------------------------------------------------------------------------
    async def _limit(self, key: str, rule: tuple[int, int]) -> None:
        result = await self.limiter.hit(key, rule[0], rule[1])
        if not result.allowed:
            raise TooManyRequests(
                "Too many attempts. Please wait and try again.",
                code="rate_limited",
                headers={"Retry-After": str(result.retry_after_seconds)},
                details={"retry_after_seconds": result.retry_after_seconds},
            )

    async def _new_token(self, user_id: uuid.UUID, purpose: str, ttl: timedelta, now: datetime) -> str:
        return await self.auth.issue_token(user_id, purpose, ttl, now)

    def _issue(
        self, user: User, *, family_id: uuid.UUID | None, client: ClientInfo, now: datetime
    ) -> IssuedTokens:
        raw_refresh = generate_token(48)
        refresh_expires = now + timedelta(days=self.s.refresh_token_days)
        session = AuthSession(
            id=uuid.uuid4(),
            user_id=user.id,
            family_id=family_id or uuid.uuid4(),
            token_hash=hash_token(raw_refresh),
            user_agent=(client.user_agent or "")[:300] or None,
            ip=client.ip[:45],
            last_used_at=now,
            expires_at=refresh_expires,
        )
        self.db.add(session)
        access, access_expires = create_access_token(
            user_id=user.id,
            secret=self.s.secret_key.get_secret_value(),
            now=now,
            minutes=self.s.access_token_minutes,
        )
        return IssuedTokens(access, access_expires, raw_refresh, refresh_expires, session.id, user)

    @staticmethod
    def _check_account_state(user: User) -> None:
        if user.status == "suspended":
            raise Forbidden("This account has been suspended. Contact support.", code="account_suspended")
        if user.status == "pending_deletion":
            raise Forbidden(
                "This account is scheduled for deletion. Use the link in the email we sent to cancel it.",
                code="account_pending_deletion",
            )
        if user.status != "active":
            raise Forbidden("This account is not available.", code="account_unavailable")

    # ---- registration --------------------------------------------------------------------------
    async def register(self, req: RegisterRequest, client: ClientInfo) -> None:
        await self._limit(f"register:ip:{client.ip}", self.s.rl_register_ip)
        if not req.accept_terms:
            raise AppError(
                "You must accept the Terms and Privacy Policy.", code="terms_required", status_code=422
            )
        if not req.confirm_age:
            raise AppError(
                "You must be 16 or older to create an account.", code="age_required", status_code=422
            )
        problems = validate_password(req.password, email=req.email, full_name=req.full_name)
        if problems:
            raise AppError(
                "Choose a stronger password.",
                code="weak_password",
                status_code=422,
                details={"problems": problems},
            )

        now = self.clock()
        existing = await self.users.get_by_email(req.email)
        if existing is not None:
            self.auth.add_audit(action="auth.register_duplicate", actor_user_id=existing.id, ip=client.ip)
            await self.db.commit()
            await self.email.send(already_registered_email(self.s, req.email))
            return

        password_hash = await hash_password(req.password)
        try:
            user = await create_user_with_defaults(
                self.db,
                email=req.email,
                full_name=req.full_name,
                password_hash=password_hash,
                email_verified=False,
                now=now,
            )
            raw = await self._new_token(
                user.id, "verify_email", timedelta(hours=self.s.email_token_hours), now
            )
            self.auth.add_audit(
                action="auth.register",
                actor_user_id=user.id,
                entity_type="user",
                entity_id=str(user.id),
                ip=client.ip,
                user_agent=client.user_agent,
            )
            await self.db.commit()
        except IntegrityError:
            # Two simultaneous registrations for one email. Behave like the duplicate case.
            await self.db.rollback()
            await self.email.send(already_registered_email(self.s, req.email))
            return
        await self.email.send(verification_email(self.s, req.email, req.full_name, raw))

    # ---- login / refresh / logout --------------------------------------------------------------
    async def login(self, req: LoginRequest, client: ClientInfo) -> IssuedTokens:
        await self._limit(f"login:ip:{client.ip}", self.s.rl_login_ip)
        await self._limit(f"login:acct:{req.email}", self.s.rl_login_account)
        now = self.clock()
        user = await self.users.get_by_email(req.email)
        valid, needs_rehash = await verify_password(req.password, user.password_hash if user else None)
        if user is None or not valid:
            self.auth.add_audit(
                action="auth.login_failed",
                actor_user_id=user.id if user else None,
                ip=client.ip,
                meta={"email_known": user is not None},
            )
            await self.db.commit()
            raise Unauthorized("Incorrect email or password.", code="invalid_credentials")
        self._check_account_state(user)
        if needs_rehash:
            user.password_hash = await hash_password(req.password)
        user.last_login_at = now
        issued = self._issue(user, family_id=None, client=client, now=now)
        self.auth.add_audit(
            action="auth.login", actor_user_id=user.id, ip=client.ip, user_agent=client.user_agent
        )
        await self.db.commit()
        await self.limiter.reset(f"login:acct:{req.email}")
        return issued

    async def issue_for_user(self, user: User, client: ClientInfo, *, action: str) -> IssuedTokens:
        """Create a login session for an already authenticated user (used by Google sign-in)."""
        self._check_account_state(user)
        now = self.clock()
        user.last_login_at = now
        issued = self._issue(user, family_id=None, client=client, now=now)
        self.auth.add_audit(action=action, actor_user_id=user.id, ip=client.ip, user_agent=client.user_agent)
        await self.db.commit()
        return issued

    async def refresh(self, raw_refresh: str | None, client: ClientInfo) -> IssuedTokens:
        if not raw_refresh:
            raise Unauthorized("Please log in again.", code="invalid_refresh")
        now = self.clock()
        row = await self.auth.get_session_by_hash_for_update(hash_token(raw_refresh))
        state = (
            RefreshTokenState(row.revoked_at, row.revoked_reason, row.expires_at) if row is not None else None
        )
        outcome = evaluate_refresh(state, now)
        if outcome is RefreshOutcome.REUSED and row is not None:
            await self.auth.revoke_family(row.family_id, now, "reuse_detected")
            self.auth.add_audit(
                action="auth.refresh_reuse_detected",
                actor_user_id=row.user_id,
                ip=client.ip,
                entity_type="auth_session",
                entity_id=str(row.id),
            )
            await self.db.commit()
            raise Unauthorized(
                "Your session was ended for security. Please log in again.", code="session_revoked"
            )
        if outcome is RefreshOutcome.RACE:
            await self.db.rollback()
            raise AppError(
                "A refresh is already in progress. Retry.", code="refresh_in_progress", status_code=409
            )
        if outcome is not RefreshOutcome.OK or row is None:
            await self.db.rollback()
            raise Unauthorized("Please log in again.", code="invalid_refresh")

        user = await self.users.get(row.user_id)
        if user is None or user.status != "active":
            await self.auth.revoke_family(row.family_id, now, "account_unavailable")
            await self.db.commit()
            raise Unauthorized("Please log in again.", code="invalid_refresh")

        issued = self._issue(user, family_id=row.family_id, client=client, now=now)
        await self.db.flush()
        row.revoked_at = now
        row.revoked_reason = "rotated"
        row.replaced_by_id = issued.session_id
        await self.db.commit()
        return issued

    async def logout(self, raw_refresh: str | None, client: ClientInfo) -> None:
        if not raw_refresh:
            return
        now = self.clock()
        row = await self.auth.get_session_by_hash(hash_token(raw_refresh))
        if row is not None and row.revoked_at is None:
            row.revoked_at = now
            row.revoked_reason = "logout"
            self.auth.add_audit(action="auth.logout", actor_user_id=row.user_id, ip=client.ip)
            await self.db.commit()

    async def logout_all(self, user: User, client: ClientInfo) -> int:
        count = await self.auth.revoke_all_for_user(user.id, self.clock(), "logout_all")
        self.auth.add_audit(
            action="auth.logout_all", actor_user_id=user.id, ip=client.ip, meta={"sessions": count}
        )
        await self.db.commit()
        return count

    async def list_sessions(self, user: User) -> list[AuthSession]:
        return await self.auth.list_active_sessions(user.id, self.clock())

    async def revoke_session(self, user: User, session_id: uuid.UUID, client: ClientInfo) -> None:
        row = await self.auth.get_session_for_user(session_id, user.id)  # scoped to the caller
        if row is None:
            raise NotFound("Session not found.", code="session_not_found")
        if row.revoked_at is None:
            row.revoked_at = self.clock()
            row.revoked_reason = "user_revoked"
            self.auth.add_audit(
                action="auth.session_revoked",
                actor_user_id=user.id,
                ip=client.ip,
                entity_type="auth_session",
                entity_id=str(row.id),
            )
            await self.db.commit()

    # ---- email verification ----------------------------------------------------------------------
    async def verify_email(self, token: str) -> None:
        now = self.clock()
        user_id = await self.auth.consume_token(hash_token(token), "verify_email", now)
        if user_id is None:
            await self.db.rollback()
            raise AppError("This link is invalid or has expired.", code="invalid_token", status_code=400)
        user = await self.users.get(user_id)
        if user is not None and user.email_verified_at is None:
            user.email_verified_at = now
        self.auth.add_audit(action="auth.email_verified", actor_user_id=user_id)
        await self.db.commit()

    async def resend_verification(self, user: User, client: ClientInfo) -> bool:
        """Returns False if the address was already verified."""
        await self._limit(f"verify-resend:user:{user.id}", self.s.rl_email_flow_account)
        if user.email_verified_at is not None:
            return False
        now = self.clock()
        profile = await self.users.get_profile(user.id)
        raw = await self._new_token(user.id, "verify_email", timedelta(hours=self.s.email_token_hours), now)
        await self.db.commit()
        await self.email.send(
            verification_email(self.s, user.email, profile.full_name if profile else "", raw)
        )
        return True

    # ---- password reset ----------------------------------------------------------------------------
    async def forgot_password(self, email: str, client: ClientInfo) -> None:
        await self._limit(f"forgot:ip:{client.ip}", self.s.rl_email_flow_ip)
        await self._limit(f"forgot:acct:{email}", self.s.rl_email_flow_account)
        user = await self.users.get_by_email(email)
        if user is None or user.status != "active":
            return  # identical response, nothing sent
        now = self.clock()
        raw = await self._new_token(
            user.id, "reset_password", timedelta(minutes=self.s.reset_token_minutes), now
        )
        self.auth.add_audit(action="auth.password_reset_requested", actor_user_id=user.id, ip=client.ip)
        await self.db.commit()
        await self.email.send(password_reset_email(self.s, user.email, raw))

    async def reset_password(self, token: str, new_password: str, client: ClientInfo) -> None:
        await self._limit(f"reset:ip:{client.ip}", self.s.rl_email_flow_ip)
        now = self.clock()
        token_hash = hash_token(token)
        user_id = await self.auth.peek_token(token_hash, "reset_password", now)
        if user_id is None:
            raise AppError("This link is invalid or has expired.", code="invalid_token", status_code=400)
        user = await self.users.get(user_id)
        profile = await self.users.get_profile(user_id)
        if user is None:
            raise AppError("This link is invalid or has expired.", code="invalid_token", status_code=400)
        problems = validate_password(
            new_password, email=user.email, full_name=profile.full_name if profile else None
        )
        if problems:  # checked before consuming so a weak password does not burn the link
            raise AppError(
                "Choose a stronger password.",
                code="weak_password",
                status_code=422,
                details={"problems": problems},
            )
        consumed = await self.auth.consume_token(token_hash, "reset_password", now)
        if consumed is None:  # lost a race with another request using the same link
            await self.db.rollback()
            raise AppError("This link is invalid or has expired.", code="invalid_token", status_code=400)
        user.password_hash = await hash_password(new_password)
        if user.email_verified_at is None:
            user.email_verified_at = now  # receiving the link proves control of the address
        revoked = await self.auth.revoke_all_for_user(user.id, now, "password_reset")
        self.auth.add_audit(
            action="auth.password_reset",
            actor_user_id=user.id,
            ip=client.ip,
            meta={"sessions_revoked": revoked},
        )
        await self.db.commit()
