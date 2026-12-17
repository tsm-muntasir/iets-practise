"""Progress analytics. Every route is scoped to the signed-in learner and limited by their plan's history."""

import re
import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.api.deps import AnalyticsSvc, CurrentUser
from app.core.errors import AppError
from app.schemas.analytics import CompareOut, HistoryOut, OverviewOut, ProgressOut, ReportOut

router = APIRouter(prefix="/analytics", tags=["analytics"])
_MONTH = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


@router.get("/overview", response_model=OverviewOut)
async def overview(user: CurrentUser, svc: AnalyticsSvc) -> OverviewOut:
    return OverviewOut.model_validate(await svc.overview(user.id))


@router.get("/progress", response_model=ProgressOut)
async def progress(
    user: CurrentUser, svc: AnalyticsSvc, weeks: Annotated[int, Query(ge=1, le=26)] = 12
) -> ProgressOut:
    """Weekly measured series, and the estimated bands as separate series for each scoring method."""
    return ProgressOut.model_validate(await svc.progress(user.id, weeks))


@router.get("/report/weekly", response_model=ReportOut)
async def weekly(user: CurrentUser, svc: AnalyticsSvc, week: date | None = None) -> ReportOut:
    """The week (Monday to Sunday) containing `week`, or this week, compared with the one before."""
    return ReportOut.model_validate(await svc.report(user.id, "weekly", week))


@router.get("/report/monthly", response_model=ReportOut)
async def monthly(user: CurrentUser, svc: AnalyticsSvc, month: str | None = None) -> ReportOut:
    """The month `YYYY-MM`, or this month, compared with the one before."""
    anchor = None
    if month is not None:
        match = _MONTH.match(month)
        if not match:
            raise AppError("Use a month like 2026-12.", code="invalid_month", status_code=422)
        anchor = date(int(match.group(1)), int(match.group(2)), 1)
    return ReportOut.model_validate(await svc.report(user.id, "monthly", anchor))


@router.get("/history", response_model=HistoryOut)
async def history(
    user: CurrentUser,
    svc: AnalyticsSvc,
    kind: Literal["ielts_mock", "tutor"] | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> HistoryOut:
    return HistoryOut.model_validate(await svc.history(user.id, kind=kind, offset=offset, limit=limit))


@router.get("/compare", response_model=CompareOut)
async def compare(first: uuid.UUID, second: uuid.UUID, user: CurrentUser, svc: AnalyticsSvc) -> CompareOut:
    """Two mock tests side by side. The bands are compared only if both were scored the same way."""
    return CompareOut.model_validate(await svc.compare(user.id, first, second))
