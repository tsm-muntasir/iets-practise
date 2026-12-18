"""Request and response shapes for subscriptions, manual payments and the admin payment screens."""

import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_TRANSACTION_ID = re.compile(r"^[A-Za-z0-9._\-]{4,60}$")


class SubscriptionOut(BaseModel):
    status: str
    provider: str
    kind: Literal["recurring", "prepaid_pass"]
    plan_code: str
    plan_name: str
    current_period_end: datetime | None
    cancel_at_period_end: bool
    grace_until: datetime | None
    # False once the period or the grace period is over but the record has not been closed yet.
    grants_access: bool


class ManualOrderOut(BaseModel):
    id: uuid.UUID
    status: Literal["pending", "pending_review"]
    plan_code: str | None
    plan_name: str | None
    duration_days: int | None
    amount_minor: int
    currency: str
    reference: str
    transaction_id: str | None
    created_at: datetime


class CurrentSubscriptionResponse(BaseModel):
    payments_enabled: bool
    card_payments_available: bool
    manual_payments_available: bool
    subscription: SubscriptionOut | None
    open_manual_order: ManualOrderOut | None
    manual_payment_instructions: str | None


class PaymentOut(BaseModel):
    id: uuid.UUID
    provider: str
    status: str
    amount_minor: int
    currency: str
    plan_code: str | None
    created_at: datetime
    paid_at: datetime | None
    invoice_url: str | None
    reference: str | None
    transaction_id: str | None
    failure_reason: str | None
    review_note: str | None


class CheckoutIn(BaseModel):
    plan_code: str = Field(min_length=1, max_length=20)
    interval: Literal["month", "year"]


class RedirectOut(BaseModel):
    url: str


class ManualOrderIn(BaseModel):
    plan_code: str = Field(min_length=1, max_length=20)
    duration_days: int = Field(ge=1, le=3650)


class ManualSubmitIn(BaseModel):
    transaction_id: str = Field(min_length=1, max_length=80)

    @field_validator("transaction_id")
    @classmethod
    def _clean(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not _TRANSACTION_ID.match(cleaned):
            raise ValueError("Use the transaction ID from your payment receipt (letters and numbers only).")
        return cleaned


class AdminPaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None
    user_email: str | None
    provider: str
    status: str
    amount_minor: int
    currency: str
    plan_code: str | None
    duration_days: int | None
    reference: str | None
    transaction_id: str | None
    created_at: datetime
    paid_at: datetime | None
    reviewed_at: datetime | None
    review_note: str | None


class RejectIn(BaseModel):
    note: str = Field(min_length=3, max_length=500)

    @field_validator("note")
    @classmethod
    def _strip(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("Give a short reason the learner can read.")
        return value


class WebhookEventOut(BaseModel):
    id: uuid.UUID
    provider: str
    event_id: str
    event_type: str
    status: str
    error: str | None
    received_at: datetime
    processed_at: datetime | None


class InstructionsIn(BaseModel):
    text: str = Field(min_length=10, max_length=2000)


class InstructionsOut(BaseModel):
    text: str | None
    configured: bool


class SpeechPriceIn(BaseModel):
    provider: str = Field(min_length=1, max_length=40)
    capability: Literal["stt", "tts"]
    # USD per audio minute (speech to text) or per million characters (text to speech).
    # Copy it from the vendor's price list.
    usd_per_unit: str = Field(min_length=1, max_length=20, pattern=r"^\d{1,6}(\.\d{1,6})?$")
    effective_from: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")


class SpeechPricingIn(BaseModel):
    entries: list[SpeechPriceIn] = Field(max_length=50)


class SpeechPricingOut(BaseModel):
    entries: list[SpeechPriceIn]
    configured: bool
