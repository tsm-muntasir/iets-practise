import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Level = Literal["A1", "A2", "B1", "B2", "C1", "C2"]
IeltsStatus = Literal["not_planning", "preparing", "booked", "taken"]
IeltsModule = Literal["academic", "general"]
Goal = Literal[
    "conversation", "ielts_speaking", "pronunciation", "grammar", "vocabulary", "fluency", "job_interview"
]
Accent = Literal["en-GB", "en-US"]
DailyMinutes = Literal[5, 10, 15, 30, 60]


def _half_band(v: Decimal | None) -> Decimal | None:
    if v is None:
        return v
    if v < 0 or v > 9 or (v * 2) != (v * 2).to_integral_value():
        raise ValueError("Band must be between 0 and 9 in steps of 0.5.")
    return v


def _timezone(v: str | None) -> str | None:
    if v is None:
        return v
    try:
        ZoneInfo(v)
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        raise ValueError("Unknown timezone.") from exc
    return v


class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    full_name: str
    native_language: str | None
    country: str | None
    timezone: str
    current_level: Level | None
    ielts_status: IeltsStatus | None
    ielts_module: IeltsModule | None
    target_band: Decimal | None
    exam_date: date | None
    daily_minutes: int | None
    onboarding_completed_at: datetime | None


class PreferencesOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    accent: Accent
    tts_voice: str | None
    feedback_mode: Literal["instant", "natural"]
    recording_retention_days: int
    email_reminders: bool
    reminder_time: time | None


class MeOut(BaseModel):
    id: uuid.UUID
    email: str
    email_verified: bool
    # False for accounts created with Google only. The UI uses it to decide whether to ask for a password.
    has_password: bool
    status: str
    roles: list[str]
    profile: ProfileOut
    preferences: PreferencesOut
    goals: list[Goal]
    onboarding_completed: bool
    created_at: datetime


class ProfileUpdate(BaseModel):
    """PATCH body. Only fields that are present are changed."""

    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    native_language: str | None = Field(default=None, min_length=1, max_length=60)
    country: str | None = Field(default=None, min_length=2, max_length=2)
    timezone: str | None = None
    current_level: Level | None = None
    ielts_status: IeltsStatus | None = None
    ielts_module: IeltsModule | None = None
    target_band: Decimal | None = None
    exam_date: date | None = None
    daily_minutes: DailyMinutes | None = None

    _tz = field_validator("timezone")(_timezone)
    _band = field_validator("target_band")(_half_band)

    @field_validator("country")
    @classmethod
    def _country(cls, v: str | None) -> str | None:
        return v.upper() if v else v


class PreferencesUpdate(BaseModel):
    accent: Accent | None = None
    tts_voice: str | None = Field(default=None, max_length=60)
    feedback_mode: Literal["instant", "natural"] | None = None
    recording_retention_days: int | None = Field(default=None, ge=0, le=365)
    email_reminders: bool | None = None
    reminder_time: time | None = None


class OnboardingRequest(BaseModel):
    """The nine onboarding data points (full name and email come from registration)."""

    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    native_language: str = Field(min_length=1, max_length=60)
    current_level: Level
    ielts_status: IeltsStatus
    ielts_module: IeltsModule | None = None
    target_band: Decimal | None = None
    exam_date: date | None = None
    daily_minutes: DailyMinutes
    goals: list[Goal] = Field(min_length=1, max_length=7)
    timezone: str | None = None

    _tz = field_validator("timezone")(_timezone)
    _band = field_validator("target_band")(_half_band)

    @field_validator("goals")
    @classmethod
    def _unique_goals(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))

    @model_validator(mode="after")
    def _ielts_consistency(self) -> "OnboardingRequest":
        planning = self.ielts_status in ("preparing", "booked")
        if planning and self.target_band is None:
            raise ValueError("Choose a target band score.")
        if planning and self.ielts_module is None:
            raise ValueError("Choose Academic or General Training.")
        if self.exam_date is not None and self.ielts_status not in ("preparing", "booked"):
            raise ValueError("An exam date only applies if you are preparing for or have booked IELTS.")
        if self.exam_date is not None and self.exam_date < date.today():
            raise ValueError("The exam date must be today or later.")
        return self


class AdminUserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str | None
    status: str
    email_verified: bool
    last_login_at: datetime | None
    created_at: datetime
