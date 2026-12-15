from fastapi import APIRouter

from app.api.deps import CurrentUser, Db
from app.core.quota import Feature
from app.schemas.ai import AllowanceOut, AllowancesResponse
from app.services.quota_service import QuotaService

router = APIRouter(prefix="/usage", tags=["usage"])

_UNITS = {Feature.SPEAKING_SECONDS: "seconds", Feature.MOCK_TESTS: "count", Feature.AI_TEXT_REQUESTS: "count"}


@router.get("/allowances", response_model=AllowancesResponse)
async def allowances(user: CurrentUser, db: Db) -> AllowancesResponse:
    """What the user may still use today and this month. Same function that enforces the limits."""
    items = await QuotaService(db).allowances(user.id)
    return AllowancesResponse(
        allowances=[
            AllowanceOut(
                feature=a.feature,
                unit=_UNITS[Feature(a.feature)],
                limit=a.limit,
                used=a.used,
                remaining=a.remaining,
                resets_at=a.resets_at,
                warning=a.warning,
            )
            for a in items
        ]
    )
