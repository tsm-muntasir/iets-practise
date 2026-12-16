"""The single entry point for every language-model call.

For each call it: checks the provider is configured, applies the per-user cost ceiling and the daily
allowance (atomically, in the database), runs the structured request with retries and fallback, writes
a usage row even when the call fails, and gives the allowance back if the user got nothing.

Usage rows are written in their own session, so a failure inside the caller's transaction cannot erase
the record that a paid call happened.
"""

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.interfaces import LLMProvider, StructuredResult
from app.ai.pricing import PriceEntry, PricingError, cost_micro_usd, find_price, parse_entries
from app.ai.prompts import PromptSpec
from app.ai.structured import generate_structured
from app.core.errors import AppError
from app.core.logging import request_id_var
from app.core.provider_errors import (
    AIOutputInvalid,
    AIOutputTruncated,
    AIRefusal,
    ProviderError,
    ProviderNotConfigured,
    ProviderQuotaExhausted,
    ProviderRateLimited,
    ProviderTimeout,
)
from app.core.quota import Feature, calendar_month_period_key
from app.models.ai_ops import AiUsageLog
from app.repositories.settings import SettingsRepository
from app.services.plan_service import PlanService
from app.services.quota_service import QuotaService

log = logging.getLogger(__name__)
PRICING_KEY = "ai_pricing"


def _status_for(error: Exception) -> str:
    if isinstance(error, ProviderNotConfigured):
        return "not_configured"
    if isinstance(error, ProviderTimeout):
        return "timeout"
    if isinstance(error, ProviderRateLimited):
        return "rate_limited"
    if isinstance(error, AIRefusal):
        return "refused"
    if isinstance(error, AIOutputInvalid | AIOutputTruncated):
        return "invalid_output"
    if isinstance(error, ProviderQuotaExhausted):
        return "quota_exhausted"
    return "error"


class CostCeilingReached(AppError):
    status_code = 402
    code = "cost_ceiling_reached"


class AIGateway:
    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        llm: LLMProvider | None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._factory, self._llm, self._clock = session_factory, llm, clock

    @property
    def configured(self) -> bool:
        return self._llm is not None

    async def run(
        self,
        spec: PromptSpec,
        values: dict[str, object],
        *,
        feature: str,
        user_id: uuid.UUID | None = None,
        charge: Feature | None = None,
        source_id: str | None = None,
    ) -> StructuredResult[BaseModel]:
        """Run a prompt. `charge` takes one unit of that allowance, and gives it back on failure."""
        source = source_id or uuid.uuid4().hex
        if self._llm is None:
            error = ProviderNotConfigured("No language model provider is configured.", provider="none")
            await self._log_failure(spec, feature, user_id, "none", error)
            raise error

        charged = False
        if user_id is not None:
            await self._check_cost_ceiling(user_id)
            if charge is not None:
                async with self._factory() as db:
                    await QuotaService(db, self._clock).reserve(
                        user_id, charge, 1, source_type="ai_call", source_id=source
                    )
                charged = True

        try:
            result = await generate_structured(self._llm, spec, values)
        except Exception as exc:
            if charged and user_id is not None and charge is not None:
                async with self._factory() as db:
                    await QuotaService(db, self._clock).refund(
                        charge, source_type="ai_call", source_id=source
                    )
            await self._log_failure(spec, feature, user_id, self._llm.name, exc)
            raise
        await self._log_success(spec, feature, user_id, result)
        return result

    # ---- usage logging ---------------------------------------------------------------------------
    async def _prices(self, db: AsyncSession) -> list[PriceEntry]:
        stored = await SettingsRepository(db).get(PRICING_KEY)
        try:
            return parse_entries(stored.get("entries", [])) if stored else []
        except PricingError:
            log.error("stored AI price table is invalid, costs will be unknown")
            return []

    async def _write(self, row: AiUsageLog) -> None:
        try:
            async with self._factory() as db:
                db.add(row)
                await db.commit()
        except Exception:
            # Never let bookkeeping break the user's request, but make the gap visible.
            log.exception(
                "could not write AI usage row", extra={"feature": row.feature, "status": row.status}
            )

    async def _log_success(
        self, spec: PromptSpec, feature: str, user_id: uuid.UUID | None, result: StructuredResult[BaseModel]
    ) -> None:
        cost = None
        try:
            async with self._factory() as db:
                prices = await self._prices(db)
            entry = find_price(prices, result.provider, result.model, self._clock())
            cost = cost_micro_usd(entry, result.usage.input_tokens, result.usage.output_tokens)
        except Exception:
            log.exception("could not look up AI prices")
        await self._write(
            AiUsageLog(
                user_id=user_id,
                feature=feature,
                provider=result.provider,
                model=result.model,
                prompt_id=spec.id,
                prompt_version=spec.version,
                attempts=result.attempts,
                input_tokens=result.usage.input_tokens,
                output_tokens=result.usage.output_tokens,
                cost_micro_usd=cost,
                latency_ms=result.latency_ms,
                status="ok",
                is_dev_fallback=result.is_dev_fallback,
                request_id=request_id_var.get(),
            )
        )

    async def _log_failure(
        self, spec: PromptSpec, feature: str, user_id: uuid.UUID | None, provider: str, error: Exception
    ) -> None:
        await self._write(
            AiUsageLog(
                user_id=user_id,
                feature=feature,
                provider=provider,
                prompt_id=spec.id,
                prompt_version=spec.version,
                status=_status_for(error),
                error_code=getattr(error, "code", type(error).__name__)[:60],
                request_id=request_id_var.get(),
            )
        )
        if isinstance(error, ProviderError):
            log.warning(
                "AI call failed", extra={"provider": provider, "feature": feature, "error_code": error.code}
            )
        else:
            log.exception("AI call failed unexpectedly", extra={"provider": provider, "feature": feature})

    # ---- cost ceiling ----------------------------------------------------------------------------
    async def _check_cost_ceiling(self, user_id: uuid.UUID) -> None:
        """Refuse once this month's AI cost reaches the ceiling. Off without a ceiling or prices."""
        now = self._clock()
        async with self._factory() as db:
            resolved = await PlanService(db).resolve(user_id, now)
            ceiling = resolved.entitlements.get("monthly_cost_ceiling_usd")
            if ceiling is None:
                return
            month_start = datetime(now.year, now.month, 1, tzinfo=UTC)
            spent_micro = (
                await db.execute(
                    select(func.coalesce(func.sum(AiUsageLog.cost_micro_usd), 0)).where(
                        AiUsageLog.user_id == user_id, AiUsageLog.created_at >= month_start
                    )
                )
            ).scalar_one()
        if Decimal(spent_micro) >= Decimal(str(ceiling)) * 1_000_000:
            raise CostCeilingReached(
                "Your AI usage limit for this month has been reached.",
                details={"period": calendar_month_period_key(now), "ceiling_usd": float(ceiling)},
            )
