"""Endpoints that need no login: plans for the pricing page, and the contact form."""

import logging

from fastapi import APIRouter, status

from app.api.deps import Client, Db, State
from app.core.errors import AppError, TooManyRequests
from app.schemas.account import ContactRequest, PlanOut, PlanPriceOut, PlansResponse
from app.schemas.auth import MessageResponse
from app.services.email import contact_message_email
from app.services.plan_service import PlanService

router = APIRouter(tags=["public"])
log = logging.getLogger(__name__)


@router.get("/plans", response_model=PlansResponse)
async def list_plans(db: Db, state: State) -> PlansResponse:
    """Limits come from the database, so the pricing page cannot disagree with what is enforced.

    `prices` stays empty until the owner confirms prices. `payments_enabled` stays false until
    payments exist."""
    rows = await PlanService(db).list_public()
    return PlansResponse(
        payments_enabled=state.settings.payments_enabled,
        plans=[
            PlanOut(
                code=plan.code,
                name=plan.name,
                entitlements=plan.entitlements,
                prices=[
                    PlanPriceOut(
                        provider=p.provider,
                        kind=p.kind,
                        interval=p.interval,
                        duration_days=p.duration_days,
                        currency=p.currency,
                        amount_minor=p.amount_minor,
                    )
                    for p in prices
                ],
            )
            for plan, prices in rows
        ],
    )


@router.post("/contact", status_code=status.HTTP_202_ACCEPTED, response_model=MessageResponse)
async def contact(body: ContactRequest, state: State, client: Client) -> MessageResponse:
    support = state.settings.support_email
    if not support:
        raise AppError(
            "The contact form is not available right now.", code="contact_unavailable", status_code=503
        )
    rule = state.settings.rl_contact_ip
    result = await state.limiter.hit(f"contact:ip:{client.ip}", rule[0], rule[1])
    if not result.allowed:
        raise TooManyRequests(
            "Too many messages. Please try again later.",
            headers={"Retry-After": str(result.retry_after_seconds)},
        )
    if body.website:  # honeypot filled in: answer normally but send nothing
        log.info("contact form honeypot triggered", extra={"ip": client.ip})
        return MessageResponse(message="Thanks. Your message has been sent.")
    await state.email.send(contact_message_email(support, body.name, body.email, body.message))
    return MessageResponse(message="Thanks. Your message has been sent.")
