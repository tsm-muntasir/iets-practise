from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.tutor import MAX_TEXT_CHARS, MAX_TOPIC_CHARS

ModeId = Literal[
    "casual", "daily", "academic", "business", "job_interview", "ielts", "travel", "debate", "storytelling"
]


class StartTutorRequest(BaseModel):
    mode: ModeId
    # Words the learner typed. They are shown to the model only as data, never as instructions.
    topic: str | None = Field(default=None, max_length=MAX_TOPIC_CHARS)
    # Left out, the learner's saved preference, level and accent are used.
    feedback_mode: Literal["instant", "natural"] | None = None
    level: Literal["A1", "A2", "B1", "B2", "C1", "C2"] | None = None
    accent: Literal["en-GB", "en-US"] | None = None


class TextTurnRequest(BaseModel):
    text: str = Field(max_length=MAX_TEXT_CHARS)


class ModeOut(BaseModel):
    id: str
    label: str
    description: str


class ModesResponse(BaseModel):
    modes: list[ModeOut]


class TutorStatus(BaseModel):
    available: bool
    voice_input: bool
    voice_output: bool
    missing: list[str]
    max_turns: int
    max_text_chars: int


class CorrectionOut(BaseModel):
    said: str
    better: str
    explanation: str


class MessageOut(BaseModel):
    seq: int
    role: Literal["user", "assistant"]
    content: str
    input_mode: Literal["voice", "text"] | None
    corrections: list[CorrectionOut]
    created_at: datetime


class TutorSessionView(BaseModel):
    id: str
    mode: str
    topic: str | None
    level: str
    feedback_mode: str
    accent: str
    status: str
    user_turns: int
    turns_left: int
    report_status: str
    started_at: datetime
    ended_at: datetime | None
    messages: list[MessageOut]


class TutorSessionList(BaseModel):
    sessions: list[TutorSessionView]


class TurnResponse(BaseModel):
    user_message: MessageOut
    reply: MessageOut
    turns_left: int
    dropped_corrections: int


class TutorReportResponse(BaseModel):
    session_id: str
    status: Literal["none", "pending", "processing", "ready", "failed"]
    session_status: str
    report: dict[str, Any] | None
    error: dict[str, Any] | None
    user_turns: int
