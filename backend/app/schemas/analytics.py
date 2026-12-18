from datetime import date, datetime
from typing import Any

from pydantic import BaseModel


class RecommendationOut(BaseModel):
    kind: str
    title: str
    reason: str
    path: str
    estimated: bool


class OverviewOut(BaseModel):
    history_days: int | None
    timezone: str
    measured: dict[str, Any]
    estimated: dict[str, Any]
    recommendations: list[RecommendationOut]


class ProgressOut(BaseModel):
    history_days: int | None
    window_start: date | None
    weeks: list[date]
    measured: dict[str, Any]
    estimated: dict[str, Any]


class ReportOut(BaseModel):
    kind: str
    start: date
    end: date
    previous_start: date
    previous_end: date
    partial_by_plan: bool
    history_days: int | None
    measured: dict[str, Any]
    estimated: dict[str, Any]


class HistoryItem(BaseModel):
    session_id: str
    kind: str
    date: date
    started_at: datetime
    status: str
    duration_seconds: int | None
    speaking_seconds: int | None
    test_id: str | None
    report_status: str | None
    estimated_band: float | None
    band_basis: str | None
    tutor_session_id: str | None
    mode: str | None
    topic: str | None


class HistoryOut(BaseModel):
    total: int
    offset: int
    items: list[HistoryItem]
    history_days: int | None
    score_label: str


class CompareOut(BaseModel):
    score_label: str
    older: dict[str, Any]
    newer: dict[str, Any]
    estimated: dict[str, Any]
    measured_change: dict[str, Any]
