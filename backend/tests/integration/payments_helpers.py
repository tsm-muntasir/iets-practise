"""Shared pieces for the payment tests. Every price and amount here is a TEST number, not a real price."""

import json
from datetime import timedelta

from sqlalchemy import text

from app.payments.stripe_provider import sign
from tests.integration.helpers import API, bearer, grant_role, signed_in

WEBHOOK_SECRET = "whsec_test_not_real"

# (plan code, provider, kind, interval, duration days, currency, amount in minor units, gateway price id)
TEST_PRICES = [
    ("pro", "stripe", "recurring", "month", None, "USD", 1000, "price_pro_month"),
    ("premium", "stripe", "recurring", "month", None, "USD", 2000, "price_premium_month"),
    ("pro", "manual", "prepaid_pass", None, 30, "BDT", 50000, None),
    ("premium", "manual", "prepaid_pass", None, 30, "BDT", 90000, None),
]
INSTRUCTIONS = "Send the amount to the account shown on the pricing page, then enter the transaction ID."


async def seed_prices(engine) -> None:
    async with engine.begin() as conn:
        for code, provider, kind, interval, days, currency, amount, price_id in TEST_PRICES:
            plan_id = (
                await conn.execute(text("SELECT id FROM subscription_plans WHERE code = :c"), {"c": code})
            ).scalar_one()
            await conn.execute(
                text(
                    "INSERT INTO plan_prices (plan_id, provider, kind, interval, duration_days, currency, "
                    "amount_minor, provider_price_id) VALUES (:p, :pv, :k, :i, :d, :c, :a, :pp)"
                ),
                {
                    "p": plan_id,
                    "pv": provider,
                    "k": kind,
                    "i": interval,
                    "d": days,
                    "c": currency,
                    "a": amount,
                    "pp": price_id,
                },
            )


async def scalar(engine, sql: str, **params):
    async with engine.connect() as conn:
        return (await conn.execute(text(sql), params)).scalar_one_or_none()


async def user_with_role(client, emails, engine, email: str, role: str) -> str:
    token = await signed_in(client, emails, email)
    await grant_role(engine, email, role)
    return token


def stamp(clock, plus: int = 0) -> int:
    return int(clock().timestamp()) + plus


def sub_event(
    clock,
    uid,
    *,
    eid: str,
    status: str = "active",
    price: str | None = "price_pro_month",
    plus: int = 0,
    days: int = 30,
    cancel: bool = False,
    kind: str = "customer.subscription.updated",
    sub: str = "sub_1",
    user_in_metadata: bool = True,
) -> dict:
    created = stamp(clock, plus)
    return {
        "id": eid,
        "type": kind,
        "created": created,
        "data": {
            "object": {
                "id": sub,
                "customer": "cus_1",
                "status": status,
                "cancel_at_period_end": cancel,
                "metadata": {"user_id": str(uid)} if user_in_metadata else {},
                "current_period_start": created,
                "current_period_end": created + days * 86400,
                "items": {"data": [{"price": {"id": price}}]},
            }
        },
    }


def invoice_event(
    clock,
    *,
    eid: str,
    paid: bool = True,
    invoice: str = "in_1",
    sub: str = "sub_1",
    plus: int = 0,
    days: int = 30,
    amount: int = 1000,
) -> dict:
    created = stamp(clock, plus)
    return {
        "id": eid,
        "type": "invoice.paid" if paid else "invoice.payment_failed",
        "created": created,
        "data": {
            "object": {
                "id": invoice,
                "customer": "cus_1",
                "subscription": sub,
                "currency": "usd",
                "amount_paid": amount,
                "amount_due": amount,
                "hosted_invoice_url": f"https://invoice.stripe.com/i/{invoice}",
                "lines": {"data": [{"period": {"start": created, "end": created + days * 86400}}]},
            }
        },
    }


async def deliver(client, clock, event: dict, *, secret: str = WEBHOOK_SECRET, signature: str | None = None):
    """Post an event the way Stripe would: the raw body, signed at the moment of delivery."""
    raw = json.dumps(event).encode()
    header = signature if signature is not None else sign(secret, raw, clock())
    return await client.post(
        f"{API}/webhooks/stripe",
        content=raw,
        headers={"stripe-signature": header, "content-type": "application/json"},
    )


async def get(client, token: str, path: str):
    return await client.get(f"{API}{path}", headers=bearer(token))


async def post(client, token: str, path: str, body: dict | None = None):
    return await client.post(f"{API}{path}", json=body, headers=bearer(token))


async def put(client, token: str, path: str, body: dict):
    return await client.put(f"{API}{path}", json=body, headers=bearer(token))


async def plan_code(client, token: str) -> str:
    r = await get(client, token, "/users/me/plan")
    assert r.status_code == 200, r.text
    return r.json()["plan_code"]


async def set_instructions(client, admin_token: str) -> None:
    r = await put(client, admin_token, "/admin/system/manual-payment-instructions", {"text": INSTRUCTIONS})
    assert r.status_code == 200, r.text


async def run_sweep(app_state) -> int:
    from app.services.subscription_service import SubscriptionService

    async with app_state.session_factory() as db:
        return await SubscriptionService(
            db, settings=app_state.settings, stripe=None, clock=app_state.clock
        ).sweep()


def days(n: int) -> timedelta:
    return timedelta(days=n)
