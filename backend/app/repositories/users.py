"""Data access for identity tables. No business rules and no HTTP concerns here.

Every method that returns user-owned rows (sessions, tokens) takes a user_id, so there is
no unscoped getter that a route could call with a client-supplied ID.
"""

import uuid
from datetime import datetime, timedelta
from typing import cast

from sqlalchemy import func, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tokens import generate_token, hash_token
from app.models.identity import (
    AuditLog,
    AuthSession,
    AuthToken,
    LearningGoal,
    OAuthAccount,
    Permission,
    Role,
    RolePermission,
    User,
    UserPreference,
    UserProfile,
    UserRole,
)


class UserRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get(self, user_id: uuid.UUID) -> User | None:
        return await self.db.get(User, user_id)

    async def get_by_email(self, email: str) -> User | None:
        return (await self.db.execute(select(User).where(User.email == email))).scalar_one_or_none()

    async def get_profile(self, user_id: uuid.UUID) -> UserProfile | None:
        return await self.db.get(UserProfile, user_id)

    async def get_preferences(self, user_id: uuid.UUID) -> UserPreference | None:
        return await self.db.get(UserPreference, user_id)

    async def list_goals(self, user_id: uuid.UUID) -> list[LearningGoal]:
        rows = await self.db.execute(
            select(LearningGoal).where(LearningGoal.user_id == user_id, LearningGoal.is_active.is_(True))
        )
        return list(rows.scalars())

    async def role_names(self, user_id: uuid.UUID) -> list[str]:
        rows = await self.db.execute(
            select(Role.name).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user_id)
        )
        return sorted(rows.scalars())

    async def has_permission(self, user_id: uuid.UUID, code: str) -> bool:
        stmt = (
            select(func.count())
            .select_from(UserRole)
            .join(RolePermission, RolePermission.role_id == UserRole.role_id)
            .join(Permission, Permission.id == RolePermission.permission_id)
            .where(UserRole.user_id == user_id, Permission.code == code)
        )
        return bool((await self.db.execute(stmt)).scalar_one())

    async def role_by_name(self, name: str) -> Role | None:
        return (await self.db.execute(select(Role).where(Role.name == name))).scalar_one_or_none()

    async def get_oauth_account(self, provider: str, provider_user_id: str) -> OAuthAccount | None:
        stmt = select(OAuthAccount).where(
            OAuthAccount.provider == provider, OAuthAccount.provider_user_id == provider_user_id
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def search(
        self, *, q: str | None, status: str | None, limit: int, offset: int
    ) -> tuple[list[tuple[User, UserProfile | None]], int]:
        stmt = select(User, UserProfile).outerjoin(UserProfile, UserProfile.user_id == User.id)
        count_stmt = (
            select(func.count()).select_from(User).outerjoin(UserProfile, UserProfile.user_id == User.id)
        )
        if q:
            escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            pattern = f"%{escaped}%"
            cond = (User.email.ilike(pattern, escape="\\")) | (
                UserProfile.full_name.ilike(pattern, escape="\\")
            )
            stmt, count_stmt = stmt.where(cond), count_stmt.where(cond)
        if status:
            stmt, count_stmt = stmt.where(User.status == status), count_stmt.where(User.status == status)
        total = (await self.db.execute(count_stmt)).scalar_one()
        rows = await self.db.execute(
            stmt.order_by(User.created_at.desc(), User.id).limit(limit).offset(offset)
        )
        return [(u, p) for u, p in rows.all()], total


class AuthRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_session_by_hash_for_update(self, token_hash: str) -> AuthSession | None:
        """Row-locks the refresh token so two concurrent refreshes are serialised."""
        stmt = select(AuthSession).where(AuthSession.token_hash == token_hash).with_for_update()
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_session_by_hash(self, token_hash: str) -> AuthSession | None:
        stmt = select(AuthSession).where(AuthSession.token_hash == token_hash)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_active_sessions(self, user_id: uuid.UUID, now: datetime) -> list[AuthSession]:
        stmt = (
            select(AuthSession)
            .where(
                AuthSession.user_id == user_id,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > now,
            )
            .order_by(AuthSession.last_used_at.desc())
        )
        return list((await self.db.execute(stmt)).scalars())

    async def get_session_for_user(self, session_id: uuid.UUID, user_id: uuid.UUID) -> AuthSession | None:
        stmt = select(AuthSession).where(AuthSession.id == session_id, AuthSession.user_id == user_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def revoke_family(self, family_id: uuid.UUID, now: datetime, reason: str) -> int:
        stmt = (
            update(AuthSession)
            .where(AuthSession.family_id == family_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=now, revoked_reason=reason)
        )
        result = cast("CursorResult[tuple[()]]", await self.db.execute(stmt))
        return result.rowcount or 0

    async def revoke_all_for_user(self, user_id: uuid.UUID, now: datetime, reason: str) -> int:
        stmt = (
            update(AuthSession)
            .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=now, revoked_reason=reason)
        )
        result = cast("CursorResult[tuple[()]]", await self.db.execute(stmt))
        return result.rowcount or 0

    async def consume_token(self, token_hash: str, purpose: str, now: datetime) -> uuid.UUID | None:
        """Atomically mark a token used. Returns the user_id, or None if unknown, used or expired.

        A single UPDATE ... RETURNING means two simultaneous requests cannot both succeed.
        """
        stmt = (
            update(AuthToken)
            .where(
                AuthToken.token_hash == token_hash,
                AuthToken.purpose == purpose,
                AuthToken.used_at.is_(None),
                AuthToken.expires_at > now,
            )
            .values(used_at=now)
            .returning(AuthToken.user_id)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def issue_token(self, user_id: uuid.UUID, purpose: str, ttl: timedelta, now: datetime) -> str:
        """Create a single-use token and void older unused ones. The raw value is returned once."""
        await self.invalidate_tokens(user_id, purpose, now)
        raw = generate_token()
        self.db.add(
            AuthToken(user_id=user_id, purpose=purpose, token_hash=hash_token(raw), expires_at=now + ttl)
        )
        await self.db.flush()
        return raw

    async def revoke_others(
        self, user_id: uuid.UUID, keep_token_hash: str | None, now: datetime, reason: str
    ) -> int:
        stmt = update(AuthSession).where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        if keep_token_hash:
            stmt = stmt.where(AuthSession.token_hash != keep_token_hash)
        result = cast(
            "CursorResult[tuple[()]]",
            await self.db.execute(stmt.values(revoked_at=now, revoked_reason=reason)),
        )
        return result.rowcount or 0

    async def peek_token(self, token_hash: str, purpose: str, now: datetime) -> uuid.UUID | None:
        """Read-only check that a token is currently valid. Does not consume it."""
        stmt = select(AuthToken.user_id).where(
            AuthToken.token_hash == token_hash,
            AuthToken.purpose == purpose,
            AuthToken.used_at.is_(None),
            AuthToken.expires_at > now,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def invalidate_tokens(self, user_id: uuid.UUID, purpose: str, now: datetime) -> None:
        stmt = (
            update(AuthToken)
            .where(AuthToken.user_id == user_id, AuthToken.purpose == purpose, AuthToken.used_at.is_(None))
            .values(used_at=now)
        )
        await self.db.execute(stmt)

    def add_audit(
        self,
        *,
        action: str,
        actor_user_id: uuid.UUID | None,
        entity_type: str | None = None,
        entity_id: str | None = None,
        ip: str | None = None,
        user_agent: str | None = None,
        meta: dict[str, object] | None = None,
    ) -> None:
        self.db.add(
            AuditLog(
                action=action,
                actor_user_id=actor_user_id,
                entity_type=entity_type,
                entity_id=entity_id,
                ip=ip,
                user_agent=(user_agent or "")[:300] or None,
                meta=meta or {},
            )
        )
