from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class AllowanceOut(BaseModel):
    feature: str
    unit: str  # "seconds" or "count"
    limit: int
    used: int
    remaining: int
    resets_at: datetime
    warning: str | None  # "near_limit" at 80 percent, "exhausted" at 100 percent


class AllowancesResponse(BaseModel):
    allowances: list[AllowanceOut]


class ProviderTestResult(BaseModel):
    ok: bool
    provider: str | None = None
    model: str | None = None
    latency_ms: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    attempts: int | None = None
    dev_fallback: bool = False
    error_code: str | None = None
    message: str | None = None


class PriceEntryIn(BaseModel):
    provider: str = Field(min_length=1, max_length=40)
    model: str = Field(min_length=1, max_length=120)
    input_per_million_usd: str = Field(min_length=1, max_length=20)
    output_per_million_usd: str = Field(min_length=1, max_length=20)
    effective_from: date


class PricingIn(BaseModel):
    entries: list[PriceEntryIn] = Field(max_length=200)


class PricingOut(BaseModel):
    entries: list[dict[str, Any]]
    configured: bool
    warning: str | None
