"""Admin endpoints. Every route is guarded by a database-backed permission, never by anything the client says.

Built so far: user search, provider status and a live test, AI usage and prices, the cost report, speech
prices, manual payment instructions, and the payment review queue. The rest of the admin API is Phase 9.
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.ai.gateway import PRICING_KEY
from app.ai.library import CONNECTIVITY_CHECK
from app.ai.pricing import PricingError, parse_entries
from app.api.deps import Client, Db, State, SubscriptionSvc, require_permission
from app.core.costs import SPEECH_PRICING_KEY, SpeechPricingError, parse_speech_prices
from app.core.errors import AppError
from app.core.provider_errors import ProviderError
from app.core.provider_status import evaluate_all
from app.models.ai_ops import AiUsageLog
from app.models.identity import User
from app.repositories.settings import SettingsRepository
from app.repositories.users import AuthRepository, UserRepository
from app.schemas.ai import PricingIn, PricingOut, ProviderTestResult
from app.schemas.billing import (
    AdminPaymentOut,
    InstructionsIn,
    InstructionsOut,
    RejectIn,
    SpeechPriceIn,
    SpeechPricingIn,
    SpeechPricingOut,
    WebhookEventOut,
)
from app.schemas.common import Page
from app.schemas.users import AdminUserOut
from app.services.cost_report import cost_report
from app.services.subscription_service import INSTRUCTIONS_KEY

router = APIRouter(prefix="/admin", tags=["admin"])

_NO_PRICES = (
    "No prices are configured, so AI cost is shown as unknown and per-user cost ceilings cannot take effect."
)


@router.get(
    "/users",
    response_model=Page[AdminUserOut],
    dependencies=[Depends(require_permission("admin:users:read"))],
)
async def list_users(
    db: Db,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: Annotated[str | None, Query(pattern="^(active|suspended|pending_deletion)$")] = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[AdminUserOut]:
    rows, total = await UserRepository(db).search(
        q=q.strip() if q else None, status=status, limit=page_size, offset=(page - 1) * page_size
    )
    items = [
        AdminUserOut(
            id=u.id,
            email=u.email,
            full_name=p.full_name if p else None,
            status=u.status,
            email_verified=u.email_verified_at is not None,
            last_login_at=u.last_login_at,
            created_at=u.created_at,
        )
        for u, p in rows
    ]
    return Page[AdminUserOut](items=items, total=total, page=page, page_size=page_size)


@router.get("/system/providers", dependencies=[Depends(require_permission("admin:system:read"))])
async def provider_status(state: State) -> dict[str, list[dict[str, object]]]:
    statuses = evaluate_all(state.settings.provider_settings(), state.settings.app_env)
    return {"providers": [s.public_dict() for s in statuses.values()]}


@router.post("/system/providers/llm/test", response_model=ProviderTestResult)
async def test_llm(
    state: State,
    db: Db,
    client: Client,
    admin: Annotated[User, Depends(require_permission("admin:system:write"))],
) -> ProviderTestResult:
    """Make one tiny real call through the same path every feature uses. This is how to confirm that a new
    API key and model name work. It costs a few tokens and is not charged to anyone's allowance."""
    if state.gateway is None:
        raise AppError("The AI gateway is not available.", code="ai_not_configured", status_code=503)
    AuthRepository(db).add_audit(
        action="admin.ai_provider_tested", actor_user_id=admin.id, ip=client.ip, meta={"capability": "llm"}
    )
    await db.commit()
    try:
        result = await state.gateway.run(CONNECTIVITY_CHECK, {"word": "ping"}, feature="admin.provider_test")
    except ProviderError as exc:
        return ProviderTestResult(
            ok=False, error_code=exc.code, message=_PROVIDER_MESSAGES.get(exc.code, "The call failed.")
        )
    return ProviderTestResult(
        ok=True,
        provider=result.provider,
        model=result.model,
        latency_ms=result.latency_ms,
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
        attempts=result.attempts,
        dev_fallback=result.is_dev_fallback,
        message="The development fallback answered. No vendor was contacted."
        if result.is_dev_fallback
        else None,
    )


# What an admin is told. These never include the vendor's own error text, which can echo request details.
_PROVIDER_MESSAGES = {
    "provider_not_configured": (
        "No language model provider is configured. The status list shows what is missing."
    ),
    "provider_auth_error": "The provider rejected the API key or its permissions.",
    "provider_quota_exhausted": "The provider account is out of credit or at its spend limit.",
    "provider_rate_limited": "The provider is rate limiting requests. Try again shortly.",
    "provider_timeout": "The provider did not answer in time.",
    "provider_unavailable": "The provider could not be reached or had an error.",
    "provider_circuit_open": "Calls are paused after repeated failures and will resume shortly.",
    "provider_bad_request": "The provider rejected the request. Check the model supports structured output.",
    "ai_output_invalid": "The model replied, but not in the required format.",
    "ai_output_truncated": "The model's reply was cut off.",
    "ai_refused": "The model declined to answer.",
}


@router.get("/ai-usage", dependencies=[Depends(require_permission("admin:system:read"))])
async def ai_usage(db: Db, days: Annotated[int, Query(ge=1, le=365)] = 30) -> dict[str, Any]:
    """Calls, tokens and cost for the last `days` days. Cost counts only calls whose price was known."""
    since = datetime.now(UTC) - timedelta(days=days)
    where = AiUsageLog.created_at >= since
    ok = AiUsageLog.status == "ok"

    async def grouped(*columns: Any) -> list[dict[str, Any]]:
        rows = await db.execute(
            select(
                *columns,
                func.count().label("calls"),
                func.count().filter(ok).label("ok"),
                func.coalesce(func.sum(AiUsageLog.input_tokens), 0).label("input_tokens"),
                func.coalesce(func.sum(AiUsageLog.output_tokens), 0).label("output_tokens"),
                func.coalesce(func.sum(AiUsageLog.cost_micro_usd), 0).label("cost_micro_usd"),
                func.count()
                .filter(ok & AiUsageLog.cost_micro_usd.is_(None))
                .label("calls_with_unknown_cost"),
            )
            .where(where)
            .group_by(*columns)
            .order_by(*columns)
        )
        return [{k: _plain(v) for k, v in r._mapping.items()} for r in rows]

    totals = (
        (
            await db.execute(
                select(
                    func.count().label("calls"),
                    func.count().filter(ok).label("ok"),
                    func.coalesce(func.sum(AiUsageLog.input_tokens), 0).label("input_tokens"),
                    func.coalesce(func.sum(AiUsageLog.output_tokens), 0).label("output_tokens"),
                    func.coalesce(func.sum(AiUsageLog.cost_micro_usd), 0).label("cost_micro_usd"),
                    func.count()
                    .filter(ok & AiUsageLog.cost_micro_usd.is_(None))
                    .label("calls_with_unknown_cost"),
                    func.count().filter(AiUsageLog.is_dev_fallback.is_(True)).label("dev_fallback_calls"),
                ).where(where)
            )
        )
        .one()
        ._mapping
    )
    day = func.date(AiUsageLog.created_at).label("day")
    return {
        "days": days,
        "totals": {k: _plain(v) for k, v in totals.items()},
        "cost_note": "Cost sums calls with a known price. Calls without a price are unknown, not zero.",
        "by_provider": await grouped(AiUsageLog.provider, AiUsageLog.model),
        "by_feature": await grouped(AiUsageLog.feature),
        "by_status": await grouped(AiUsageLog.status),
        "by_day": await grouped(day),
        "failure_rate": _rate(totals["calls"], totals["ok"]),
    }


def _plain(value: Any) -> Any:
    """JSON-friendly: SQL sums arrive as Decimal (which would serialise as a string) and days as dates."""
    if isinstance(value, Decimal):
        return int(value)
    if isinstance(value, date):
        return str(value)
    return value


def _rate(calls: int, ok: int) -> float | None:
    return None if calls == 0 else round((calls - ok) / calls, 4)


@router.get(
    "/system/ai-pricing",
    response_model=PricingOut,
    dependencies=[Depends(require_permission("admin:system:read"))],
)
async def get_pricing(db: Db) -> PricingOut:
    stored = await SettingsRepository(db).get(PRICING_KEY)
    entries = stored.get("entries", []) if stored else []
    return PricingOut(entries=entries, configured=bool(entries), warning=None if entries else _NO_PRICES)


@router.put("/system/ai-pricing", response_model=PricingOut)
async def put_pricing(
    body: PricingIn,
    db: Db,
    client: Client,
    admin: Annotated[User, Depends(require_permission("admin:system:write"))],
) -> PricingOut:
    """Prices are USD per million tokens, copied from the vendor's current price list. Never guessed."""
    try:
        parsed = parse_entries([e.model_dump(mode="json") for e in body.entries])
    except PricingError as exc:
        raise AppError(str(exc), code="invalid_pricing", status_code=422) from exc
    entries = [
        {
            "provider": e.provider,
            "model": e.model,
            "input_per_million_usd": str(e.input_per_million_usd.normalize()),
            "output_per_million_usd": str(e.output_per_million_usd.normalize()),
            "effective_from": e.effective_from.isoformat(),
        }
        for e in parsed
    ]
    repo = SettingsRepository(db)
    before = await repo.get(PRICING_KEY)
    await repo.put(PRICING_KEY, {"entries": entries}, admin.id)
    AuthRepository(db).add_audit(
        action="admin.ai_pricing_updated",
        actor_user_id=admin.id,
        ip=client.ip,
        meta={"entries_before": len((before or {}).get("entries", [])), "entries_after": len(entries)},
    )
    await db.commit()
    return PricingOut(entries=entries, configured=bool(entries), warning=None if entries else _NO_PRICES)


@router.get("/costs", dependencies=[Depends(require_permission("admin:system:read"))])
async def costs(db: Db, state: State, days: Annotated[int, Query(ge=1, le=365)] = 30) -> dict[str, Any]:
    """What each feature costs to run, from logged usage and the prices an admin has entered."""
    return await cost_report(db, days, state.clock())


@router.get(
    "/system/speech-pricing",
    response_model=SpeechPricingOut,
    dependencies=[Depends(require_permission("admin:system:read"))],
)
async def get_speech_pricing(db: Db) -> SpeechPricingOut:
    stored = await SettingsRepository(db).get(SPEECH_PRICING_KEY)
    entries = [SpeechPriceIn(**e) for e in (stored or {}).get("entries", [])]
    return SpeechPricingOut(entries=entries, configured=bool(entries))


@router.put("/system/speech-pricing", response_model=SpeechPricingOut)
async def put_speech_pricing(
    body: SpeechPricingIn,
    db: Db,
    client: Client,
    admin: Annotated[User, Depends(require_permission("admin:system:write"))],
) -> SpeechPricingOut:
    """Speech to text: USD per audio minute. Text to speech: USD per million characters. Never guessed."""
    try:
        parsed = parse_speech_prices([e.model_dump() for e in body.entries])
    except SpeechPricingError as exc:
        raise AppError(str(exc), code="invalid_pricing", status_code=422) from exc
    entries = [
        {
            "provider": p.provider,
            "capability": p.capability,
            "usd_per_unit": format(p.usd_per_unit.normalize(), "f"),  # "15", never "1.5E+1"
            "effective_from": p.effective_from.isoformat(),
        }
        for p in parsed
    ]
    await SettingsRepository(db).put(SPEECH_PRICING_KEY, {"entries": entries}, admin.id)
    AuthRepository(db).add_audit(
        action="admin.speech_pricing_updated",
        actor_user_id=admin.id,
        ip=client.ip,
        meta={"entries_after": len(entries)},
    )
    await db.commit()
    return SpeechPricingOut(entries=[SpeechPriceIn(**e) for e in entries], configured=bool(entries))


@router.get(
    "/system/manual-payment-instructions",
    response_model=InstructionsOut,
    dependencies=[Depends(require_permission("admin:payments:read"))],
)
async def get_instructions(db: Db) -> InstructionsOut:
    stored = await SettingsRepository(db).get(INSTRUCTIONS_KEY)
    text = (stored or {}).get("text")
    return InstructionsOut(text=text, configured=bool(text))


@router.put("/system/manual-payment-instructions", response_model=InstructionsOut)
async def put_instructions(
    body: InstructionsIn,
    db: Db,
    client: Client,
    admin: Annotated[User, Depends(require_permission("admin:system:write"))],
) -> InstructionsOut:
    """How a learner sends a manual payment. Written by the owner and shown to learners as plain text."""
    text = body.text.strip()
    await SettingsRepository(db).put(INSTRUCTIONS_KEY, {"text": text}, admin.id)
    AuthRepository(db).add_audit(
        action="admin.payment_instructions_updated", actor_user_id=admin.id, ip=client.ip
    )
    await db.commit()
    return InstructionsOut(text=text, configured=True)


@router.get(
    "/payments",
    response_model=Page[AdminPaymentOut],
    dependencies=[Depends(require_permission("admin:payments:read"))],
)
async def list_payments(
    svc: SubscriptionSvc,
    status: Annotated[
        str | None, Query(pattern="^(pending|pending_review|succeeded|failed|refunded|rejected)$")
    ] = None,
    provider: Annotated[str | None, Query(pattern="^(stripe|manual)$")] = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[AdminPaymentOut]:
    items, total = await svc.admin_list(
        status=status, provider=provider, limit=page_size, offset=(page - 1) * page_size
    )
    return Page[AdminPaymentOut](items=items, total=total, page=page, page_size=page_size)


@router.get(
    "/payments/webhook-events",
    response_model=list[WebhookEventOut],
    dependencies=[Depends(require_permission("admin:payments:read"))],
)
async def webhook_events(
    svc: SubscriptionSvc,
    status: Annotated[str | None, Query(pattern="^(received|processed|failed)$")] = None,
) -> list[WebhookEventOut]:
    """Events the gateway sent. `failed` ones need a person: they were not applied."""
    return await svc.admin_webhook_events(status)


@router.post("/payments/{payment_id}/approve", response_model=AdminPaymentOut)
async def approve_payment(
    payment_id: uuid.UUID,
    svc: SubscriptionSvc,
    client: Client,
    admin: Annotated[User, Depends(require_permission("admin:payments:approve"))],
) -> AdminPaymentOut:
    return await svc.admin_approve(admin, payment_id, client.ip)


@router.post("/payments/{payment_id}/reject", response_model=AdminPaymentOut)
async def reject_payment(
    payment_id: uuid.UUID,
    body: RejectIn,
    svc: SubscriptionSvc,
    client: Client,
    admin: Annotated[User, Depends(require_permission("admin:payments:approve"))],
) -> AdminPaymentOut:
    return await svc.admin_reject(admin, payment_id, body.note, client.ip)
