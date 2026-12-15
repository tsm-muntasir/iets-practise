from fastapi import APIRouter

from app.api.deps import CurrentUser, UserSvc
from app.schemas.users import MeOut, OnboardingRequest, PreferencesOut, PreferencesUpdate, ProfileUpdate

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=MeOut)
async def get_me(user: CurrentUser, svc: UserSvc) -> MeOut:
    return await svc.me(user)


@router.patch("/me", response_model=MeOut)
async def update_me(body: ProfileUpdate, user: CurrentUser, svc: UserSvc) -> MeOut:
    return await svc.update_profile(user, body)


@router.get("/me/preferences", response_model=PreferencesOut)
async def get_preferences(user: CurrentUser, svc: UserSvc) -> PreferencesOut:
    return await svc.get_preferences(user)


@router.patch("/me/preferences", response_model=PreferencesOut)
async def update_preferences(body: PreferencesUpdate, user: CurrentUser, svc: UserSvc) -> PreferencesOut:
    return await svc.update_preferences(user, body)


@router.put("/me/onboarding", response_model=MeOut)
async def complete_onboarding(body: OnboardingRequest, user: CurrentUser, svc: UserSvc) -> MeOut:
    return await svc.complete_onboarding(user, body)
