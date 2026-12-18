"""Card billing: webhooks are the only thing that changes a plan, and they are verified, idempotent and
tolerant of arriving late or out of order. Stripe itself is a stand-in (see StripeAPI in conftest)."""

import json
from datetime import timedelta

import pytest
from sqlalchemy import text

from app.payments.stripe_provider import sign
from tests.integration.helpers import API, signed_in, user_id
from tests.integration.payments_helpers import (
    WEBHOOK_SECRET,
    deliver,
    get,
    invoice_event,
    plan_code,
    post,
    run_sweep,
    scalar,
    seed_prices,
    sub_event,
)

pytestmark = pytest.mark.db


async def learner(client, emails, engine, email="a@example.com"):
    await seed_prices(engine)
    token = await signed_in(client, emails, email)
    return token, await user_id(engine, email)


async def subscribe(client, clock, uid, **over):
    r = await deliver(client, clock, sub_event(clock, uid, eid=over.pop("eid", "evt_sub_1"), **over))
    assert r.status_code == 200, r.text
    return r


async def sub_row(engine, column: str):
    return await scalar(engine, f"SELECT {column} FROM subscriptions LIMIT 1")


# ---- off by default -----------------------------------------------------------------------------------


async def test_everything_is_off_until_payments_are_configured(client, emails, engine, clock):
    token, uid = await learner(client, emails, engine)
    assert (await client.get(f"{API}/plans")).json()["payments_enabled"] is False
    current = (await get(client, token, "/subscriptions/current")).json()
    assert current["payments_enabled"] is False and current["card_payments_available"] is False
    assert current["manual_payments_available"] is False and current["subscription"] is None
    r = await post(client, token, "/subscriptions/checkout", {"plan_code": "pro", "interval": "month"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "payments_unavailable"
    assert (await deliver(client, clock, sub_event(clock, uid, eid="e"))).status_code == 503
    assert await plan_code(client, token) == "free"


async def test_the_status_page_needs_a_login(client):
    for path in ("/subscriptions/current", "/subscriptions/payments"):
        assert (await client.get(f"{API}{path}")).status_code == 401
    assert (await client.post(f"{API}/subscriptions/checkout", json={})).status_code == 401


# ---- the webhook rejects what it cannot trust -----------------------------------------------------------


async def test_a_webhook_without_a_valid_signature_changes_nothing(
    client, emails, engine, clock, payments_on
):
    token, uid = await learner(client, emails, engine)
    event = sub_event(clock, uid, eid="evt_forged")
    for signature in (None, "", "garbage", "t=1,v1=00"):
        raw_bad = await deliver(client, clock, event, signature=signature if signature is not None else "")
        assert raw_bad.status_code == 400 and raw_bad.json()["error"]["code"] == "invalid_signature"
    wrong_secret = await deliver(client, clock, event, secret="whsec_somebody_else")
    assert wrong_secret.status_code == 400
    assert await scalar(engine, "SELECT count(*) FROM webhook_events") == 0
    assert await scalar(engine, "SELECT count(*) FROM subscriptions") == 0
    assert await plan_code(client, token) == "free"


async def test_a_webhook_with_no_signature_header_at_all_is_refused(
    client, emails, engine, clock, payments_on
):
    r = await client.post(f"{API}/webhooks/stripe", json={"id": "evt_x", "type": "invoice.paid"})
    assert r.status_code == 400


async def test_a_captured_request_cannot_be_replayed_after_the_tolerance_window(
    client, emails, engine, clock, payments_on
):
    token, uid = await learner(client, emails, engine)
    event = sub_event(clock, uid, eid="evt_old")
    raw = json.dumps(event).encode()
    old = sign(WEBHOOK_SECRET, raw, clock() - timedelta(minutes=10))
    assert (await deliver(client, clock, event, signature=old)).status_code == 400
    assert await plan_code(client, token) == "free"


async def test_a_body_changed_after_signing_is_refused(client, emails, engine, clock, payments_on):
    token, uid = await learner(client, emails, engine)
    original = sub_event(clock, uid, eid="evt_t", price="price_pro_month")
    header = sign(WEBHOOK_SECRET, json.dumps(original).encode(), clock())
    tampered = sub_event(clock, uid, eid="evt_t", price="price_premium_month")
    r = await client.post(
        f"{API}/webhooks/stripe",
        content=json.dumps(tampered).encode(),
        headers={"stripe-signature": header, "content-type": "application/json"},
    )
    assert r.status_code == 400
    assert await plan_code(client, token) == "free"


async def test_events_we_do_not_act_on_are_acknowledged_and_ignored(
    client, emails, engine, clock, payments_on
):
    await learner(client, emails, engine)
    r = await deliver(
        client, clock, {"id": "evt_other", "type": "customer.created", "created": 1, "data": {}}
    )
    assert r.status_code == 200 and r.json() == {"status": "ignored"}
    assert await scalar(engine, "SELECT count(*) FROM webhook_events") == 0


async def test_the_webhook_is_rate_limited_per_sender(
    client, emails, engine, clock, payments_on, test_settings
):
    test_settings.rl_webhook_ip = (2, 60)
    results = [
        (await deliver(client, clock, sub_event(clock, "x", eid=f"e{i}"), signature="bad")).status_code
        for i in range(4)
    ]
    assert results[:2] == [400, 400] and results[2:] == [429, 429]


# ---- a verified event grants the plan --------------------------------------------------------------------


async def test_a_verified_subscription_event_grants_the_plan_and_is_recorded(
    client, emails, engine, clock, payments_on
):
    token, uid = await learner(client, emails, engine)
    assert await plan_code(client, token) == "free"
    r = await subscribe(client, clock, uid)
    assert r.json() == {"status": "subscription_created"}
    assert await plan_code(client, token) == "pro"
    current = (await get(client, token, "/subscriptions/current")).json()
    sub = current["subscription"]
    assert sub["status"] == "active" and sub["plan_code"] == "pro" and sub["grants_access"] is True
    assert sub["kind"] == "recurring" and sub["provider"] == "stripe" and sub["cancel_at_period_end"] is False
    assert (
        await scalar(engine, "SELECT status FROM webhook_events WHERE event_id = 'evt_sub_1'") == "processed"
    )
    stored = await scalar(engine, "SELECT payload::text FROM webhook_events WHERE event_id = 'evt_sub_1'")
    assert "a@example.com" not in stored  # only the normalised event is kept


async def test_the_same_event_delivered_twice_is_applied_once(client, emails, engine, clock, payments_on):
    token, uid = await learner(client, emails, engine)
    await subscribe(client, clock, uid)
    again = await deliver(client, clock, sub_event(clock, uid, eid="evt_sub_1"))
    assert again.status_code == 200 and again.json() == {"status": "duplicate"}
    assert await scalar(engine, "SELECT count(*) FROM subscriptions") == 1
    assert await scalar(engine, "SELECT count(*) FROM webhook_events") == 1
    paid = invoice_event(clock, eid="evt_inv_1")
    assert (await deliver(client, clock, paid)).json() == {"status": "payment_succeeded"}
    assert (await deliver(client, clock, paid)).json() == {"status": "duplicate"}
    assert await scalar(engine, "SELECT count(*) FROM payments") == 1


async def test_a_subscription_event_for_an_unknown_price_is_kept_for_an_admin_not_guessed_at(
    client, emails, engine, clock, payments_on
):
    token, uid = await learner(client, emails, engine)
    r = await deliver(client, clock, sub_event(clock, uid, eid="evt_p", price="price_nobody_knows"))
    assert r.status_code == 200 and r.json() == {"status": "unknown_price"}  # 200: a retry cannot fix it
    assert await scalar(engine, "SELECT status FROM webhook_events WHERE event_id = 'evt_p'") == "failed"
    assert "price_nobody_knows" in await scalar(engine, "SELECT error FROM webhook_events")
    assert await scalar(engine, "SELECT count(*) FROM subscriptions") == 0
    assert await plan_code(client, token) == "free"


@pytest.mark.parametrize("metadata", ["missing", "not-a-uuid", "no-such-user"])
async def test_a_subscription_that_does_not_name_a_real_user_is_not_recorded(
    client, emails, engine, clock, payments_on, metadata
):
    await learner(client, emails, engine)
    event = sub_event(clock, "x", eid="evt_u", user_in_metadata=metadata != "missing")
    if metadata == "not-a-uuid":
        event["data"]["object"]["metadata"]["user_id"] = "not-a-uuid"
    if metadata == "no-such-user":
        event["data"]["object"]["metadata"]["user_id"] = "00000000-0000-0000-0000-000000000000"
    r = await deliver(client, clock, event)
    assert r.status_code == 200 and r.json()["status"] == "unknown_user"
    assert await scalar(engine, "SELECT count(*) FROM subscriptions") == 0
    assert await scalar(engine, "SELECT status FROM webhook_events") == "failed"


# ---- payments and renewals --------------------------------------------------------------------------------


async def test_a_paid_invoice_is_recorded_with_its_link_and_a_renewal_moves_the_period_forward(
    client, emails, engine, clock, payments_on
):
    token, uid = await learner(client, emails, engine)
    await subscribe(client, clock, uid)
    first_end = await sub_row(engine, "current_period_end")
    await deliver(client, clock, invoice_event(clock, eid="evt_i1", invoice="in_1"))
    clock.advance(30 * 86400)
    renewal = invoice_event(clock, eid="evt_i2", invoice="in_2")
    assert (await deliver(client, clock, renewal)).status_code == 200
    assert await sub_row(engine, "current_period_end") > first_end
    assert await plan_code(client, token) == "pro"
    history = (await get(client, token, "/subscriptions/payments")).json()
    assert [p["status"] for p in history] == ["succeeded", "succeeded"]
    assert history[0]["invoice_url"] == "https://invoice.stripe.com/i/in_2"
    assert history[0]["amount_minor"] == 1000 and history[0]["currency"] == "USD"
    assert history[0]["plan_code"] == "pro" and history[0]["transaction_id"] is None


async def test_a_payment_that_arrives_before_its_subscription_is_retried_then_applied(
    client, emails, engine, clock, payments_on
):
    token, uid = await learner(client, emails, engine)
    paid = invoice_event(clock, eid="evt_early")
    early = await deliver(client, clock, paid)
    assert early.status_code == 500 and early.json()["error"]["code"] == "webhook_retry"  # Stripe will retry
    assert await scalar(engine, "SELECT status FROM webhook_events WHERE event_id = 'evt_early'") == "failed"
    assert await scalar(engine, "SELECT count(*) FROM payments") == 0
    await subscribe(client, clock, uid)
    retried = await deliver(client, clock, paid)  # the same event, delivered again
    assert retried.status_code == 200 and retried.json() == {"status": "payment_succeeded"}
    assert (
        await scalar(engine, "SELECT status FROM webhook_events WHERE event_id = 'evt_early'") == "processed"
    )
    assert await scalar(engine, "SELECT count(*) FROM payments") == 1
    assert await plan_code(client, token) == "pro"


async def test_a_checkout_event_with_no_subscription_yet_is_retried_too(
    client, emails, engine, clock, payments_on
):
    token, uid = await learner(client, emails, engine)
    event = {
        "id": "evt_co",
        "type": "checkout.session.completed",
        "created": clock().timestamp(),
        "data": {
            "object": {
                "mode": "subscription",
                "client_reference_id": str(uid),
                "customer": "cus_1",
                "subscription": "sub_1",
                "payment_status": "paid",
            }
        },
    }
    assert (await deliver(client, clock, event)).status_code == 500
    assert await plan_code(client, token) == "free"  # a completed checkout alone grants nothing


async def test_an_older_event_cannot_undo_a_newer_one(client, emails, engine, clock, payments_on):
    token, uid = await learner(client, emails, engine)
    await subscribe(client, clock, uid, eid="evt_new", plus=100)
    stale = sub_event(clock, uid, eid="evt_old", status="past_due", plus=0)
    assert (await deliver(client, clock, stale)).status_code == 200
    assert await sub_row(engine, "status") == "active"
    late_failure = invoice_event(clock, eid="evt_late_fail", paid=False, plus=10)
    await deliver(client, clock, late_failure)
    assert await sub_row(engine, "status") == "active"
    assert await plan_code(client, token) == "pro"


async def test_a_late_event_for_an_old_period_cannot_shorten_what_was_paid_for(
    client, emails, engine, clock, payments_on
):
    token, uid = await learner(client, emails, engine)
    await subscribe(client, clock, uid, eid="evt_a", days=60, plus=50)
    before = await sub_row(engine, "current_period_end")
    await deliver(client, clock, sub_event(clock, uid, eid="evt_b", days=30, plus=0))
    assert await sub_row(engine, "current_period_end") == before


# ---- failed payments and the grace period --------------------------------------------------------------


async def test_a_failed_payment_keeps_the_plan_during_grace_then_removes_it_until_paid(
    client, emails, engine, clock, payments_on
):
    token, uid = await learner(client, emails, engine)
    await subscribe(client, clock, uid)
    await deliver(client, clock, invoice_event(clock, eid="evt_f", paid=False, invoice="in_f", plus=60))
    assert await sub_row(engine, "status") == "past_due"
    current = (await get(client, token, "/subscriptions/current")).json()["subscription"]
    assert current["status"] == "past_due" and current["grace_until"] is not None
    assert current["grants_access"] is True and await plan_code(client, token) == "pro"
    failed = (await get(client, token, "/subscriptions/payments")).json()[0]
    assert failed["status"] == "failed" and failed["failure_reason"]

    clock.advance(6 * 86400)  # grace is five days
    assert await plan_code(client, token) == "free"
    assert (await get(client, token, "/subscriptions/current")).json()["subscription"][
        "grants_access"
    ] is False

    await deliver(client, clock, invoice_event(clock, eid="evt_ok", invoice="in_f"))  # the retry succeeds
    assert await sub_row(engine, "status") == "active"
    assert await plan_code(client, token) == "pro"
    assert [p["status"] for p in (await get(client, token, "/subscriptions/payments")).json()] == [
        "succeeded"
    ]


async def test_a_late_failure_notice_cannot_turn_a_paid_invoice_back_into_failed(
    client, emails, engine, clock, payments_on
):
    token, uid = await learner(client, emails, engine)
    await subscribe(client, clock, uid)
    await deliver(client, clock, invoice_event(clock, eid="evt_ok", invoice="in_x", plus=30))
    await deliver(client, clock, invoice_event(clock, eid="evt_bad", paid=False, invoice="in_x", plus=0))
    assert (
        await scalar(engine, "SELECT status FROM payments WHERE provider_payment_id = 'in_x'") == "succeeded"
    )


# ---- cancelling, ending and the sweep -------------------------------------------------------------------


async def test_cancelling_keeps_access_until_the_period_ends_and_asks_stripe_to_stop_renewing(
    client, emails, engine, clock, payments_on
):
    token, uid = await learner(client, emails, engine)
    await subscribe(client, clock, uid)
    r = await post(client, token, "/subscriptions/cancel")
    assert r.status_code == 200
    assert payments_on.requests[-1].url.path == "/v1/subscriptions/sub_1"
    assert payments_on.form() == {"cancel_at_period_end": "true"}
    sub = (await get(client, token, "/subscriptions/current")).json()["subscription"]
    assert sub["cancel_at_period_end"] is True and await plan_code(client, token) == "pro"
    assert (
        await scalar(engine, "SELECT count(*) FROM audit_logs WHERE action = 'subscription.cancel_requested'")
        == 1
    )


async def test_a_canceled_subscription_ends_through_the_sweep_and_the_learner_can_subscribe_again(
    client, emails, engine, clock, payments_on, app_state
):
    token, uid = await learner(client, emails, engine)
    await subscribe(client, clock, uid, cancel=True)
    assert await run_sweep(app_state) == 0  # still inside the paid period
    clock.advance(31 * 86400)
    assert await plan_code(client, token) == "free"  # access stopped at the end of the period
    assert await run_sweep(app_state) == 1
    assert await sub_row(engine, "status") == "expired"
    assert await run_sweep(app_state) == 0  # nothing left to do
    again = await post(client, token, "/subscriptions/checkout", {"plan_code": "pro", "interval": "month"})
    assert again.status_code == 200


async def test_a_renewing_subscription_past_its_period_end_is_not_closed_by_the_sweep(
    client, emails, engine, clock, payments_on, app_state
):
    token, uid = await learner(client, emails, engine)
    await subscribe(client, clock, uid)
    clock.advance(32 * 86400)  # the renewal payment has not arrived yet
    assert await run_sweep(app_state) == 0
    assert await sub_row(engine, "status") == "active"
    assert await plan_code(client, token) == "free"  # but access follows the period end
    await deliver(client, clock, invoice_event(clock, eid="evt_late_renewal", invoice="in_late"))
    assert await plan_code(client, token) == "pro"


async def test_the_gateway_ending_a_subscription_removes_the_plan(client, emails, engine, clock, payments_on):
    token, uid = await learner(client, emails, engine)
    await subscribe(client, clock, uid)
    await deliver(
        client,
        clock,
        sub_event(
            clock, uid, eid="evt_del", kind="customer.subscription.deleted", status="canceled", plus=60
        ),
    )
    assert await sub_row(engine, "status") == "expired" and await plan_code(client, token) == "free"
    # a late "paid" event cannot bring an ended subscription back
    await deliver(client, clock, invoice_event(clock, eid="evt_after", invoice="in_after", plus=120))
    assert await sub_row(engine, "status") == "expired"


async def test_moving_to_another_price_in_the_billing_portal_changes_the_plan(
    client, emails, engine, clock, payments_on
):
    token, uid = await learner(client, emails, engine)
    await subscribe(client, clock, uid)
    await deliver(client, clock, sub_event(clock, uid, eid="evt_up", price="price_premium_month", plus=60))
    assert await plan_code(client, token) == "premium"


async def test_a_plan_change_to_a_price_we_do_not_know_keeps_the_plan_and_flags_the_event(
    client, emails, engine, clock, payments_on
):
    token, uid = await learner(client, emails, engine)
    await subscribe(client, clock, uid)
    await deliver(client, clock, sub_event(clock, uid, eid="evt_x", price="price_mystery", plus=60))
    assert await plan_code(client, token) == "pro"
    assert await scalar(engine, "SELECT status FROM webhook_events WHERE event_id = 'evt_x'") == "failed"


async def test_a_card_subscription_cannot_start_while_the_learner_holds_a_live_one(
    client, emails, engine, clock, payments_on
):
    token, uid = await learner(client, emails, engine)
    await subscribe(client, clock, uid)
    other = await deliver(client, clock, sub_event(clock, uid, eid="evt_two", sub="sub_2", plus=10))
    assert other.status_code == 200 and other.json()["status"] == "conflict"
    assert await scalar(engine, "SELECT count(*) FROM subscriptions") == 1
    assert await scalar(engine, "SELECT status FROM webhook_events WHERE event_id = 'evt_two'") == "failed"


# ---- refunds and disputes ---------------------------------------------------------------------------------


async def test_a_refund_is_recorded_but_does_not_remove_access_by_itself(
    client, emails, engine, clock, payments_on
):
    token, uid = await learner(client, emails, engine)
    await subscribe(client, clock, uid)
    await deliver(client, clock, invoice_event(clock, eid="evt_i", invoice="in_r"))
    refund = {
        "id": "evt_ref",
        "type": "charge.refunded",
        "created": stamp_now(clock),
        "data": {"object": {"invoice": "in_r", "amount_refunded": 400, "currency": "usd"}},
    }
    await deliver(client, clock, refund)
    assert (
        await scalar(engine, "SELECT status FROM payments WHERE provider_payment_id = 'in_r'") == "succeeded"
    )
    assert (
        await scalar(engine, "SELECT count(*) FROM audit_logs WHERE action = 'payment.partially_refunded'")
        == 1
    )
    refund["id"], refund["data"]["object"]["amount_refunded"] = "evt_ref2", 1000
    await deliver(client, clock, refund)
    assert (
        await scalar(engine, "SELECT status FROM payments WHERE provider_payment_id = 'in_r'") == "refunded"
    )
    assert await scalar(engine, "SELECT count(*) FROM audit_logs WHERE action = 'payment.refunded'") == 1
    assert await plan_code(client, token) == "pro"


async def test_a_dispute_is_written_to_the_audit_log_for_a_person_to_handle(
    client, emails, engine, clock, payments_on
):
    await learner(client, emails, engine)
    dispute = {
        "id": "evt_dp",
        "type": "charge.dispute.created",
        "created": stamp_now(clock),
        "data": {"object": {"id": "dp_1", "amount": 1000, "currency": "usd"}},
    }
    assert (await deliver(client, clock, dispute)).json() == {"status": "dispute_recorded"}
    assert (
        await scalar(engine, "SELECT count(*) FROM audit_logs WHERE action = 'payment.dispute_opened'") == 1
    )


def stamp_now(clock) -> int:
    return int(clock().timestamp())


# ---- starting a payment ---------------------------------------------------------------------------------------


async def test_checkout_sends_our_user_and_price_and_returns_the_hosted_page_without_granting_anything(
    client, emails, engine, clock, payments_on
):
    token, uid = await learner(client, emails, engine)
    r = await post(client, token, "/subscriptions/checkout", {"plan_code": "pro", "interval": "month"})
    assert r.status_code == 200 and r.json() == {"url": "https://checkout.stripe.com/c/pay/cs_1"}
    sent = payments_on.form()
    assert sent["line_items[0][price]"] == "price_pro_month" and sent["client_reference_id"] == str(uid)
    assert sent["subscription_data[metadata][user_id]"] == str(uid)
    assert sent["success_url"].endswith("/app/subscription?checkout=success")
    assert await plan_code(client, token) == "free"  # coming back from checkout does not change the plan
    assert await scalar(engine, "SELECT count(*) FROM subscriptions") == 0


async def test_checkout_refuses_what_is_not_for_sale(client, emails, engine, clock, payments_on):
    token, uid = await learner(client, emails, engine)
    missing = await post(client, token, "/subscriptions/checkout", {"plan_code": "free", "interval": "month"})
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "price_not_found"
    yearly = await post(client, token, "/subscriptions/checkout", {"plan_code": "pro", "interval": "year"})
    assert yearly.status_code == 404
    bad = await post(client, token, "/subscriptions/checkout", {"plan_code": "pro", "interval": "week"})
    assert bad.status_code == 422
    assert payments_on.requests == []


async def test_a_learner_who_already_subscribes_is_sent_to_manage_it_not_to_pay_twice(
    client, emails, engine, clock, payments_on
):
    token, uid = await learner(client, emails, engine)
    await subscribe(client, clock, uid)
    r = await post(client, token, "/subscriptions/checkout", {"plan_code": "premium", "interval": "month"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "already_subscribed"


async def test_checkout_needs_a_verified_email(client, emails, engine, clock, payments_on):
    token, uid = await learner(client, emails, engine)
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE users SET email_verified_at = NULL"))
    r = await post(client, token, "/subscriptions/checkout", {"plan_code": "pro", "interval": "month"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "email_not_verified"
    assert payments_on.requests == []


async def test_a_stripe_failure_gives_a_plain_message_and_no_vendor_detail(
    client, emails, engine, clock, payments_on
):
    token, uid = await learner(client, emails, engine)
    payments_on.fail = True
    r = await post(client, token, "/subscriptions/checkout", {"plan_code": "pro", "interval": "month"})
    assert r.status_code == 502 and r.json()["error"]["code"] == "payment_provider_error"
    assert "boom" not in r.text and "internal" not in r.text


async def test_the_billing_portal_needs_an_existing_card_subscription(
    client, emails, engine, clock, payments_on, test_settings
):
    token, uid = await learner(client, emails, engine)
    none_yet = await post(client, token, "/subscriptions/portal")
    assert none_yet.status_code == 404 and none_yet.json()["error"]["code"] == "no_billing_account"
    await subscribe(client, clock, uid)
    r = await post(client, token, "/subscriptions/portal")
    assert r.status_code == 200 and r.json() == {"url": "https://billing.stripe.com/p/session/s_1"}
    assert payments_on.form() == {
        "customer": "cus_1",
        "return_url": test_settings.frontend_url.rstrip("/") + "/app/subscription",
    }


async def test_cancel_with_nothing_to_cancel_is_a_clear_error(client, emails, engine, clock, payments_on):
    token, uid = await learner(client, emails, engine)
    r = await post(client, token, "/subscriptions/cancel")
    assert r.status_code == 404 and r.json()["error"]["code"] == "no_subscription"


async def test_one_learner_cannot_see_or_cancel_another_learners_subscription(
    client, emails, engine, clock, payments_on
):
    token_a, uid_a = await learner(client, emails, engine, "a@example.com")
    token_b = await signed_in(client, emails, "b@example.com")
    await subscribe(client, clock, uid_a)
    await deliver(client, clock, invoice_event(clock, eid="evt_pay"))
    assert (await get(client, token_b, "/subscriptions/current")).json()["subscription"] is None
    assert (await get(client, token_b, "/subscriptions/payments")).json() == []
    assert (await post(client, token_b, "/subscriptions/cancel")).status_code == 404
    assert await plan_code(client, token_b) == "free"
    assert await plan_code(client, token_a) == "pro"
