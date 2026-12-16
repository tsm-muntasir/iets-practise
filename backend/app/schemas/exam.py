from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.services.exam_service import NOTES_MAX_CHARS


class StartTestRequest(BaseModel):
    module: Literal["academic", "general"] = "academic"
    # Left out, the learner's saved accent preference is used.
    accent: Literal["en-GB", "en-US"] | None = None


class NotesRequest(BaseModel):
    notes: str = Field(max_length=NOTES_MAX_CHARS)


class QuestionOut(BaseModel):
    seq: int
    part: int
    text: str
    seconds_allowed: int


class CueCardOut(BaseModel):
    topic: str
    prompt: str
    bullet_points: list[str]
    closing_prompt: str


class ProgressOut(BaseModel):
    part1_total: int
    part1_done: int
    part3_total: int
    part3_done: int


class MockTestView(BaseModel):
    """Everything the exam room needs, and nothing about questions that have not been asked yet."""

    id: str
    phase: str
    module: str
    accent: str
    server_time: datetime  # the client shows its countdown against this, not its own clock
    phase_deadline_at: datetime | None
    seconds_left: int | None
    progress: ProgressOut
    question: QuestionOut | None
    cue_card: CueCardOut | None
    notes: str | None
    can_start_speaking: bool
    report_status: str
    started_at: datetime


class MockTestSummary(BaseModel):
    id: str
    started_at: datetime
    phase: str
    report_status: str
    overall_band: float | None
    overall_basis: str | None
    score_label: str | None


class MockTestListResponse(BaseModel):
    tests: list[MockTestSummary]


class ExamStatus(BaseModel):
    available: bool
    missing: list[str]
    minimum_audio_ms: int


class ReportResponse(BaseModel):
    test_id: str
    phase: str
    status: str  # not_ready | pending | processing | ready | failed | abandoned
    started_at: datetime
    error: dict[str, Any] | None
    evaluation: dict[str, Any] | None
    turns: list[dict[str, Any]]
