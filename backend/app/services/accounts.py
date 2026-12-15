"""Shared account creation, used by email registration and Google sign-up."""

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import CURRENT_TERMS_VERSION
from app.core.errors import AppError
from app.models.identity import User, UserPreference, UserProfile, UserRole
from app.repositories.users import UserRepository


async def create_user_with_defaults(
    db: AsyncSession,
    *,
    email: str,
    full_name: str,
    password_hash: str | None,
    email_verified: bool,
    now: datetime,
) -> User:
    """Create user, profile, preferences and the `learner` role in the caller's transaction."""
    repo = UserRepository(db)
    learner = await repo.role_by_name("learner")
    if learner is None:
        raise AppError(
            "The database has not been seeded with roles. Run migrations.",
            code="not_seeded",
            status_code=500,
        )
    user = User(
        email=email,
        password_hash=password_hash,
        email_verified_at=now if email_verified else None,
        terms_accepted_at=now,
        terms_version=CURRENT_TERMS_VERSION,
        age_confirmed_at=now,
    )
    db.add(user)
    await db.flush()  # assigns user.id
    db.add(UserProfile(user_id=user.id, full_name=full_name))
    db.add(UserPreference(user_id=user.id))
    db.add(UserRole(user_id=user.id, role_id=learner.id))
    await db.flush()
    return user
