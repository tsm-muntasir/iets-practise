"""What a learner can do about billing, and the gateway's webhook.

Nothing here grants access. A learner who comes back from a checkout page is told to wait: the plan changes
when the verified webhook arrives (docs/PAYMENTS.md).
"""

import uuid

from fastapi import APIRouter, Request

from app.api.deps import Client, CurrentUser, State, SubscriptionSvc, VerifiedUser
from app.core.errors import AppError, TooManyRequests
from app.schemas.auth import MessageResponse
from app.schemas.billing import (
    CheckoutIn,
    CurrentSubscriptionResponse,
    ManualOrderIn,
    ManualOrderOut,
    ManualSubmitIn,
    PaymentOut,
    RedirectOut,
)

router = APIRouter(prefix="/subscriptions", tags=["billing"])
webhooks = APIRouter(prefix="/webhooks", tags=["billing"])

MAX_WEBHOOK_BYTES = 1_000_000


@router.get("/current", response_model=CurrentSubscriptionResponse)
async def current(user: CurrentUser, svc: SubscriptionSvc) -> CurrentSubscriptionResponse:
    return await svc.current(user)


@router.get("/payments", response_model=list[PaymentOut])
async def payments(user: CurrentUser, svc: SubscriptionSvc) -> list[PaymentOut]:
    return await svc.payments(user)


@router.post("/checkout", response_model=RedirectOut)
async def checkout(body: CheckoutIn, user: VerifiedUser, svc: SubscriptionSvc) -> RedirectOut:
    return RedirectOut(url=await svc.checkout(user, body.plan_code, body.interval))


@router.post("/portal", response_model=RedirectOut)
async def portal(user: CurrentUser, svc: SubscriptionSvc) -> RedirectOut:
    return RedirectOut(url=await svc.portal(user))


@router.post("/cancel", response_model=MessageResponse)
async def cancel(user: CurrentUser, svc: SubscriptionSvc, client: Client) -> MessageResponse:
    await svc.cancel(user, client.ip)
    return MessageResponse(message="Your subscription will end at the end of the period you have paid for.")


@router.post("/manual-orders", response_model=ManualOrderOut, status_code=201)
async def manual_order(body: ManualOrderIn, user: VerifiedUser, svc: SubscriptionSvc) -> ManualOrderOut:
    return await svc.manual_order(user, body.plan_code, body.duration_days)


@router.post("/manual-orders/{order_id}/submit", response_model=ManualOrderOut)
async def manual_submit(
    order_id: uuid.UUID, body: ManualSubmitIn, user: CurrentUser, svc: SubscriptionSvc
) -> ManualOrderOut:
    return await svc.manual_submit(user, order_id, body.transaction_id)


@router.post("/manual-orders/{order_id}/withdraw", response_model=MessageResponse)
async def manual_withdraw(order_id: uuid.UUID, user: CurrentUser, svc: SubscriptionSvc) -> MessageResponse:
    await svc.manual_withdraw(user, order_id)
    return MessageResponse(message="Your order has been withdrawn.")


@webhooks.post("/stripe", include_in_schema=False)
async def stripe_webhook(
    request: Request, state: State, client: Client, svc: SubscriptionSvc
) -> dict[str, str]:
    """Called by Stripe, never by a browser. The signature on the raw body is the only credential."""
    rule = state.settings.rl_webhook_ip
    limited = await state.limiter.hit(f"webhook:stripe:ip:{client.ip}", rule[0], rule[1])
    if not limited.allowed:
        raise TooManyRequests("Too many requests.", headers={"Retry-After": str(limited.retry_after_seconds)})
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_WEBHOOK_BYTES:
        raise AppError("Payload too large.", code="payload_too_large", status_code=413)
    raw = await request.body()
    if len(raw) > MAX_WEBHOOK_BYTES:
        raise AppError("Payload too large.", code="payload_too_large", status_code=413)
    outcome = await svc.handle_webhook(request.headers, raw)
    return {"status": outcome}
