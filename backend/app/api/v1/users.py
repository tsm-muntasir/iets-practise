import json
from datetime import UTC, datetime

from fastapi import APIRouter, Response, status

from app.api.deps import Client, CurrentUser, Db, State, UserSvc
from app.core.errors import AppError
from app.schemas.account import (
    DeleteAccountRequest,
    DeletionScheduledResponse,
    MyPlanResponse,
)
from app.schemas.users import MeOut, OnboardingRequest, PreferencesOut, PreferencesUpdate, ProfileUpdate
from app.services.account_service import AccountService
from app.services.plan_service import PlanService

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


@router.get("/me/plan", response_model=MyPlanResponse)
async def my_plan(user: CurrentUser, db: Db) -> MyPlanResponse:
    plan, entitlements, source = await PlanService(db).for_user(user.id, datetime.now(UTC))
    return MyPlanResponse(plan_code=plan.code, plan_name=plan.name, entitlements=entitlements, source=source)


def _accounts(db: Db, state: State) -> AccountService:
    return AccountService(db, state.settings, state.email, state.limiter)


@router.post("/me/delete-request", response_model=DeletionScheduledResponse)
async def request_deletion(
    body: DeleteAccountRequest, user: CurrentUser, db: Db, state: State, client: Client
) -> DeletionScheduledResponse:
    if not body.confirm:
        raise AppError(
            "Please confirm that you want to delete your account.",
            code="confirmation_required",
            status_code=422,
        )
    when = await _accounts(db, state).request_deletion(user, body.password, client)
    return DeletionScheduledResponse(scheduled_for=when, grace_days=state.settings.deletion_grace_days)


@router.post("/me/export")
async def export_my_data(user: CurrentUser, db: Db, state: State, client: Client) -> Response:
    data = await _accounts(db, state).export_data(user, client)
    return Response(
        content=json.dumps(data, indent=2, ensure_ascii=False),
        media_type="application/json",
        headers={
            "Content-Disposition": 'attachment; filename="speakmaster-data-export.json"',
            "Cache-Control": "no-store",
        },
        status_code=status.HTTP_200_OK,
    )
