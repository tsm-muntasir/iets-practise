"""Profile, preferences and onboarding use cases."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.models.identity import LearningGoal, User, UserPreference, UserProfile
from app.repositories.users import AuthRepository, UserRepository
from app.schemas.users import (
    MeOut,
    OnboardingRequest,
    PreferencesOut,
    PreferencesUpdate,
    ProfileOut,
    ProfileUpdate,
)


class UserService:
    def __init__(self, db: AsyncSession, clock: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        self.db = db
        self.clock = clock
        self.users = UserRepository(db)
        self.auth = AuthRepository(db)

    async def _profile(self, user_id: uuid.UUID) -> UserProfile:
        profile = await self.users.get_profile(user_id)
        if profile is None:
            raise NotFound("Profile not found.", code="profile_not_found")
        return profile

    async def _prefs(self, user_id: uuid.UUID) -> UserPreference:
        prefs = await self.users.get_preferences(user_id)
        if prefs is None:
            raise NotFound("Preferences not found.", code="preferences_not_found")
        return prefs

    async def me(self, user: User) -> MeOut:
        profile = await self._profile(user.id)
        prefs = await self._prefs(user.id)
        goals = await self.users.list_goals(user.id)
        return MeOut(
            id=user.id,
            email=user.email,
            email_verified=user.email_verified_at is not None,
            has_password=user.password_hash is not None,
            status=user.status,
            roles=await self.users.role_names(user.id),
            profile=ProfileOut.model_validate(profile),
            preferences=PreferencesOut.model_validate(prefs),
            goals=sorted(g.goal_type for g in goals),
            onboarding_completed=profile.onboarding_completed_at is not None,
            created_at=user.created_at,
        )

    async def update_profile(self, user: User, body: ProfileUpdate) -> MeOut:
        profile = await self._profile(user.id)
        for field, value in body.model_dump(exclude_unset=True).items():
            if value is None and field in ("full_name", "timezone"):
                continue  # these columns are NOT NULL
            setattr(profile, field, value)
        self.auth.add_audit(
            action="profile.update",
            actor_user_id=user.id,
            meta={"fields": sorted(body.model_dump(exclude_unset=True))},
        )
        await self.db.commit()
        return await self.me(user)

    async def get_preferences(self, user: User) -> PreferencesOut:
        return PreferencesOut.model_validate(await self._prefs(user.id))

    async def update_preferences(self, user: User, body: PreferencesUpdate) -> PreferencesOut:
        prefs = await self._prefs(user.id)
        for field, value in body.model_dump(exclude_unset=True).items():
            if value is None and field in (
                "accent",
                "feedback_mode",
                "recording_retention_days",
                "email_reminders",
            ):
                continue  # NOT NULL columns keep their value if null is sent
            setattr(prefs, field, value)
        await self.db.commit()
        return PreferencesOut.model_validate(prefs)

    async def complete_onboarding(self, user: User, body: OnboardingRequest) -> MeOut:
        profile = await self._profile(user.id)
        if body.full_name:
            profile.full_name = body.full_name
        if body.timezone:
            profile.timezone = body.timezone
        profile.native_language = body.native_language
        profile.current_level = body.current_level
        profile.ielts_status = body.ielts_status
        planning = body.ielts_status in ("preparing", "booked")
        profile.ielts_module = body.ielts_module if planning else None
        profile.target_band = body.target_band if planning else None
        profile.exam_date = body.exam_date if planning else None
        profile.daily_minutes = body.daily_minutes
        profile.onboarding_completed_at = self.clock()

        await self.db.execute(delete(LearningGoal).where(LearningGoal.user_id == user.id))
        for goal in body.goals:
            self.db.add(LearningGoal(user_id=user.id, goal_type=goal))
        self.auth.add_audit(action="profile.onboarding_completed", actor_user_id=user.id)
        await self.db.commit()
        return await self.me(user)
