"""Manual prepaid passes (Bangladesh): a learner pays outside the app, an administrator checks and approves.
Nothing a learner sends grants access. Only the approval does."""

from datetime import timedelta

import pytest

from tests.integration.helpers import API, signed_in, user_id
from tests.integration.payments_helpers import (
    INSTRUCTIONS,
    deliver,
    get,
    plan_code,
    post,
    run_sweep,
    scalar,
    seed_prices,
    set_instructions,
    sub_event,
    user_with_role,
)

pytestmark = pytest.mark.db


async def setup(client, emails, engine, *, instructions=True):
    await seed_prices(engine)
    admin = await user_with_role(client, emails, engine, "admin@example.com", "admin")
    if instructions:
        await set_instructions(client, admin)
    token = await signed_in(client, emails, "a@example.com")
    return admin, token, await user_id(engine, "a@example.com")


async def order(client, token, plan="pro", days=30):
    return await post(
        client, token, "/subscriptions/manual-orders", {"plan_code": plan, "duration_days": days}
    )


async def submit(client, token, order_id, txn="TXN12345A"):
    return await post(
        client, token, f"/subscriptions/manual-orders/{order_id}/submit", {"transaction_id": txn}
    )


async def approve(client, admin, payment_id):
    return await post(client, admin, f"/admin/payments/{payment_id}/approve")


async def paid_pass(client, admin, token, txn="TXN12345A", plan="pro"):
    """Order, submit and approve. Returns the payment id."""
    created = await order(client, token, plan)
    assert created.status_code == 201, created.text
    pid = created.json()["id"]
    assert (await submit(client, token, pid, txn)).status_code == 200
    assert (await approve(client, admin, pid)).status_code == 200
    return pid


# ---- availability ---------------------------------------------------------------------------------------


async def test_manual_orders_are_refused_while_payments_are_off(client, emails, engine):
    admin, token, uid = await setup(client, emails, engine)  # instructions and prices exist, payments are off
    r = await order(client, token)
    assert r.status_code == 503 and r.json()["error"]["code"] == "payments_unavailable"
    current = (await get(client, token, "/subscriptions/current")).json()
    assert current["manual_payments_available"] is False and current["manual_payment_instructions"] is None


async def test_manual_orders_are_refused_until_the_owner_has_written_the_instructions(
    client, emails, engine, payments_on
):
    admin, token, uid = await setup(client, emails, engine, instructions=False)
    r = await order(client, token)
    assert r.status_code == 503
    current = (await get(client, token, "/subscriptions/current")).json()
    assert current["manual_payments_available"] is False and current["manual_payment_instructions"] is None


async def test_the_pass_must_exist_as_a_price(client, emails, engine, payments_on):
    admin, token, uid = await setup(client, emails, engine)
    assert (await order(client, token, "pro", 7)).status_code == 404  # no 7-day price was set
    assert (await order(client, token, "free", 30)).status_code == 404
    assert (await order(client, token, "pro", 0)).status_code == 422


# ---- the happy path -------------------------------------------------------------------------------------


async def test_a_pass_is_granted_only_when_an_administrator_approves_it(
    client, emails, engine, clock, payments_on
):
    admin, token, uid = await setup(client, emails, engine)
    current = (await get(client, token, "/subscriptions/current")).json()
    assert (
        current["manual_payments_available"] is True
        and current["manual_payment_instructions"] == INSTRUCTIONS
    )

    created = await order(client, token)
    assert created.status_code == 201
    body = created.json()
    assert (
        body["status"] == "pending" and body["reference"].startswith("SM-") and len(body["reference"]) == 11
    )
    assert (body["amount_minor"], body["currency"], body["duration_days"]) == (50000, "BDT", 30)
    assert (await get(client, token, "/subscriptions/current")).json()["open_manual_order"]["id"] == body[
        "id"
    ]

    sent = await submit(client, token, body["id"], " trx-8n7a6d5ee7m ")
    assert sent.status_code == 200
    assert sent.json()["status"] == "pending_review" and sent.json()["transaction_id"] == "TRX-8N7A6D5EE7M"
    assert await plan_code(client, token) == "free"  # a claim is not a payment

    queue = (await get(client, admin, "/admin/payments?status=pending_review")).json()
    assert queue["total"] == 1
    row = queue["items"][0]
    assert row["user_email"] == "a@example.com" and row["transaction_id"] == "TRX-8N7A6D5EE7M"
    assert row["reference"] == body["reference"] and row["plan_code"] == "pro" and row["duration_days"] == 30

    assert (await approve(client, token, body["id"])).status_code == 403  # a learner cannot approve
    assert await plan_code(client, token) == "free"

    done = await approve(client, admin, body["id"])
    assert done.status_code == 200 and done.json()["status"] == "succeeded"
    assert await plan_code(client, token) == "pro"
    end = await scalar(engine, "SELECT current_period_end FROM subscriptions")
    assert end == clock.now + timedelta(days=30)
    sub = (await get(client, token, "/subscriptions/current")).json()
    assert sub["subscription"]["kind"] == "prepaid_pass" and sub["subscription"]["provider"] == "manual"
    assert sub["open_manual_order"] is None
    history = (await get(client, token, "/subscriptions/payments")).json()
    assert history[0]["status"] == "succeeded" and history[0]["paid_at"] and history[0]["plan_code"] == "pro"
    assert (
        await scalar(engine, "SELECT count(*) FROM audit_logs WHERE action = 'admin.payment_approved'") == 1
    )
    assert (await approve(client, admin, body["id"])).status_code == 409  # not twice


async def test_buying_the_same_tier_again_adds_days_to_the_end_of_the_current_pass(
    client, emails, engine, clock, payments_on
):
    admin, token, uid = await setup(client, emails, engine)
    await paid_pass(client, admin, token, "FIRST0001")
    first_end = await scalar(engine, "SELECT current_period_end FROM subscriptions")
    clock.advance(10 * 86400)
    await paid_pass(client, admin, token, "SECOND002")
    second_end = await scalar(engine, "SELECT current_period_end FROM subscriptions")
    assert second_end - first_end == timedelta(days=30)
    assert await scalar(engine, "SELECT count(*) FROM subscriptions") == 1
    assert await plan_code(client, token) == "pro"


async def test_a_different_tier_cannot_be_bought_while_a_pass_is_running(client, emails, engine, payments_on):
    admin, token, uid = await setup(client, emails, engine)
    await paid_pass(client, admin, token)
    r = await order(client, token, "premium")
    assert r.status_code == 409 and r.json()["error"]["code"] == "different_pass_active"


async def test_a_pass_ends_by_itself_and_the_learner_can_then_buy_any_tier(
    client, emails, engine, clock, payments_on, app_state
):
    admin, token, uid = await setup(client, emails, engine)
    await paid_pass(client, admin, token)
    clock.advance(31 * 86400)
    assert (
        await plan_code(client, token) == "free"
    )  # access stops at the end date without waiting for the sweep
    assert await run_sweep(app_state) == 1
    assert await scalar(engine, "SELECT status FROM subscriptions") == "expired"
    assert (await order(client, token, "premium")).status_code == 201


async def test_a_pass_cannot_be_canceled_because_it_ends_by_itself(client, emails, engine, payments_on):
    admin, token, uid = await setup(client, emails, engine)
    await paid_pass(client, admin, token)
    r = await post(client, token, "/subscriptions/cancel")
    assert r.status_code == 409 and r.json()["error"]["code"] == "pass_cannot_be_canceled"


# ---- one open order, reused ids, withdrawing ------------------------------------------------------------


async def test_only_one_order_can_be_open_at_a_time(client, emails, engine, payments_on):
    admin, token, uid = await setup(client, emails, engine)
    assert (await order(client, token)).status_code == 201
    again = await order(client, token, "premium")
    assert again.status_code == 409 and again.json()["error"]["code"] == "order_already_open"
    assert await scalar(engine, "SELECT count(*) FROM payments") == 1


async def test_a_transaction_id_can_be_used_once_across_all_learners(client, emails, engine, payments_on):
    admin, token_a, uid_a = await setup(client, emails, engine)
    token_b = await signed_in(client, emails, "b@example.com")
    order_a = (await order(client, token_a)).json()
    assert (await submit(client, token_a, order_a["id"], "SHARED-0001")).status_code == 200
    order_b = (await order(client, token_b)).json()
    clash = await submit(client, token_b, order_b["id"], "shared-0001")  # same id, different case
    assert clash.status_code == 409 and clash.json()["error"]["code"] == "transaction_already_used"
    assert (
        await scalar(engine, "SELECT status FROM payments WHERE id = CAST(:i AS uuid)", i=order_b["id"])
        == "pending"
    )
    assert (await submit(client, token_b, order_b["id"], "OTHER-0002")).status_code == 200


@pytest.mark.parametrize("bad", ["", "abc", "has space inside", "semi;colon", "x" * 61, "<script>"])
async def test_a_transaction_id_must_look_like_one(client, emails, engine, payments_on, bad):
    admin, token, uid = await setup(client, emails, engine)
    created = (await order(client, token)).json()
    assert (await submit(client, token, created["id"], bad)).status_code == 422
    assert await scalar(engine, "SELECT status FROM payments") == "pending"


async def test_an_order_belongs_to_one_learner(client, emails, engine, payments_on):
    admin, token_a, uid = await setup(client, emails, engine)
    token_b = await signed_in(client, emails, "b@example.com")
    created = (await order(client, token_a)).json()
    assert (await submit(client, token_b, created["id"])).status_code == 404
    assert (
        await post(client, token_b, f"/subscriptions/manual-orders/{created['id']}/withdraw")
    ).status_code == 404
    assert (await submit(client, token_a, "00000000-0000-0000-0000-000000000000")).status_code == 404


async def test_an_order_can_be_withdrawn_until_it_is_sent_for_review(client, emails, engine, payments_on):
    admin, token, uid = await setup(client, emails, engine)
    first = (await order(client, token)).json()
    assert (
        await post(client, token, f"/subscriptions/manual-orders/{first['id']}/withdraw")
    ).status_code == 200
    assert (await submit(client, token, first["id"])).status_code == 409  # closed
    second = (await order(client, token)).json()  # a new one is allowed
    await submit(client, token, second["id"], "TXN-OK-0003")
    sent = await post(client, token, f"/subscriptions/manual-orders/{second['id']}/withdraw")
    assert sent.status_code == 409 and sent.json()["error"]["code"] == "order_not_open"
    assert (await submit(client, token, second["id"], "TXN-OK-0004")).status_code == 409


# ---- rejecting, and what blocks approval -----------------------------------------------------------------


async def test_a_rejection_needs_a_reason_the_learner_can_read_and_leaves_them_free_to_try_again(
    client, emails, engine, payments_on
):
    admin, token, uid = await setup(client, emails, engine)
    created = (await order(client, token)).json()
    await submit(client, token, created["id"])
    assert (
        await post(client, admin, f"/admin/payments/{created['id']}/reject", {"note": "  "})
    ).status_code == 422
    assert (await post(client, admin, f"/admin/payments/{created['id']}/reject", {})).status_code == 422
    assert (
        await post(client, token, f"/admin/payments/{created['id']}/reject", {"note": "nope"})
    ).status_code == 403
    r = await post(
        client, admin, f"/admin/payments/{created['id']}/reject", {"note": "No payment found for this ID."}
    )
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    assert await plan_code(client, token) == "free"
    history = (await get(client, token, "/subscriptions/payments")).json()
    assert history[0]["status"] == "rejected" and history[0]["review_note"] == "No payment found for this ID."
    assert (
        await scalar(engine, "SELECT count(*) FROM audit_logs WHERE action = 'admin.payment_rejected'") == 1
    )
    assert (await approve(client, admin, created["id"])).status_code == 409  # rejected stays rejected
    assert (await order(client, token)).status_code == 201


async def test_an_order_that_was_never_submitted_cannot_be_approved(client, emails, engine, payments_on):
    admin, token, uid = await setup(client, emails, engine)
    created = (await order(client, token)).json()
    r = await approve(client, admin, created["id"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "payment_not_reviewable"
    assert await plan_code(client, token) == "free"


async def test_a_pass_cannot_be_ordered_or_approved_over_a_card_subscription(
    client, emails, engine, clock, payments_on
):
    admin, token, uid = await setup(client, emails, engine)
    created = (await order(client, token)).json()
    await submit(client, token, created["id"])
    await deliver(
        client, clock, sub_event(clock, uid, eid="evt_card")
    )  # a card subscription starts meanwhile
    blocked = await approve(client, admin, created["id"])
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "already_subscribed"
    assert await scalar(engine, "SELECT status FROM payments") == "pending_review"
    assert await plan_code(client, token) == "pro"
    await post(
        client, admin, f"/admin/payments/{created['id']}/reject", {"note": "Card subscription active."}
    )
    assert (await order(client, token)).status_code == 409


async def test_a_stripe_event_cannot_replace_a_running_pass(client, emails, engine, clock, payments_on):
    admin, token, uid = await setup(client, emails, engine)
    await paid_pass(client, admin, token)
    r = await deliver(client, clock, sub_event(clock, uid, eid="evt_card", price="price_premium_month"))
    assert r.json()["status"] == "conflict"
    assert await plan_code(client, token) == "pro"
    assert await scalar(engine, "SELECT provider FROM subscriptions") == "manual"


# ---- the admin screens ------------------------------------------------------------------------------------


async def test_the_admin_list_filters_and_pages(client, emails, engine, payments_on):
    admin, token, uid = await setup(client, emails, engine)
    await paid_pass(client, admin, token, "PAID-0001")
    second = (await order(client, token)).json()
    await submit(client, token, second["id"], "WAIT-0002")
    everything = (await get(client, admin, "/admin/payments")).json()
    assert everything["total"] == 2
    waiting = (await get(client, admin, "/admin/payments?status=pending_review&provider=manual")).json()
    assert [i["transaction_id"] for i in waiting["items"]] == ["WAIT-0002"]
    assert (await get(client, admin, "/admin/payments?status=bogus")).status_code == 422
    paged = (await get(client, admin, "/admin/payments?page=2&page_size=1")).json()
    assert paged["total"] == 2 and len(paged["items"]) == 1 and paged["page"] == 2


async def test_failed_gateway_events_are_listed_for_an_admin(client, emails, engine, clock, payments_on):
    admin, token, uid = await setup(client, emails, engine)
    await deliver(client, clock, sub_event(clock, uid, eid="evt_bad", price="price_unknown"))
    failed = (await get(client, admin, "/admin/payments/webhook-events?status=failed")).json()
    assert [e["event_id"] for e in failed] == ["evt_bad"] and "price_unknown" in failed[0]["error"]
    assert (await get(client, admin, "/admin/payments/webhook-events?status=processed")).json() == []


async def test_who_may_read_and_who_may_decide(client, emails, engine, payments_on):
    admin, token, uid = await setup(client, emails, engine)
    support = await user_with_role(client, emails, engine, "support@example.com", "support")
    created = (await order(client, token)).json()
    await submit(client, token, created["id"])
    listing, approving = "/admin/payments", f"/admin/payments/{created['id']}"
    for path in (listing, "/admin/payments/webhook-events", "/admin/system/manual-payment-instructions"):
        assert (await client.get(f"{API}{path}")).status_code == 401
        assert (await get(client, token, path)).status_code == 403  # an ordinary learner
        assert (await get(client, support, path)).status_code == 200  # support may read
    assert (await post(client, support, f"{approving}/approve")).status_code == 403  # but not decide
    assert (
        await post(client, support, f"{approving}/reject", {"note": "Not allowed here."})
    ).status_code == 403
    assert (await client.post(f"{API}{approving}/approve")).status_code == 401
    write = {"text": "Some new instructions for learners."}
    for who in (token, support):
        assert (
            await client.put(
                f"{API}/admin/system/manual-payment-instructions",
                json=write,
                headers={"Authorization": f"Bearer {who}"},
            )
        ).status_code == 403
    assert await scalar(engine, "SELECT status FROM payments") == "pending_review"


async def test_the_instructions_are_validated_stored_and_audited(client, emails, engine, payments_on):
    admin, token, uid = await setup(client, emails, engine, instructions=False)
    empty = await client.put(
        f"{API}/admin/system/manual-payment-instructions",
        json={"text": "short"},
        headers={"Authorization": f"Bearer {admin}"},
    )
    assert empty.status_code == 422
    assert (await get(client, admin, "/admin/system/manual-payment-instructions")).json() == {
        "text": None,
        "configured": False,
    }
    await set_instructions(client, admin)
    assert (await get(client, admin, "/admin/system/manual-payment-instructions")).json()[
        "configured"
    ] is True
    assert (
        await scalar(
            engine, "SELECT count(*) FROM audit_logs WHERE action = 'admin.payment_instructions_updated'"
        )
        == 1
    )
