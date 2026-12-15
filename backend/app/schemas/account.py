from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field, field_validator


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


class DeleteAccountRequest(BaseModel):
    # Required when the account has a password. Accounts that only use Google omit it.
    password: str | None = Field(default=None, max_length=256)
    # A deliberate second confirmation, so a stray request cannot schedule deletion.
    confirm: bool


class DeletionScheduledResponse(BaseModel):
    scheduled_for: datetime
    grace_days: int


class CancelDeletionRequest(BaseModel):
    token: str = Field(min_length=20, max_length=200)


class ContactRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    message: str = Field(min_length=10, max_length=2000)
    # Honeypot: a hidden field that people leave empty and simple bots fill in.
    website: str = Field(default="", max_length=200)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("name", "message")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("This field is required.")
        return v


class PlanPriceOut(BaseModel):
    provider: str
    kind: str
    interval: str | None
    duration_days: int | None
    currency: str
    amount_minor: int


class PlanOut(BaseModel):
    code: str
    name: str
    entitlements: dict[str, Any]
    prices: list[PlanPriceOut]


class PlansResponse(BaseModel):
    # False until payments are built and switched on. The pricing page must say so.
    payments_enabled: bool
    plans: list[PlanOut]


class MyPlanResponse(BaseModel):
    plan_code: str
    plan_name: str
    entitlements: dict[str, Any]
    source: str  # "plan" or "plan+override"
