"""Stripe webhook verification and event normalisation, on signed fixtures written from Stripe's documented
shapes. These prove OUR handling. They are not proof that Stripe sends exactly this (docs/PAYMENTS.md)."""

import json
from datetime import UTC, datetime, timedelta

import pytest

pytest.importorskip("httpx")

from app.payments.interfaces import PaymentEventType as T  # noqa: E402
from app.payments.interfaces import PaymentSignatureError  # noqa: E402
from app.payments.stripe_provider import StripeProvider, normalise, sign, verify_signature  # noqa: E402

SECRET = "whsec_test_secret"
NOW = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)
CREATED = int(NOW.timestamp())


def body(event: dict) -> bytes:
    return json.dumps(event).encode()


def provider() -> StripeProvider:
    return StripeProvider(secret_key="sk_test_x", webhook_secret=SECRET, http=None)  # type: ignore[arg-type]


# ---- signature ---------------------------------------------------------------------------------------


def test_a_correct_signature_is_accepted():
    raw = b'{"id":"evt_1"}'
    verify_signature(SECRET, sign(SECRET, raw, NOW), raw, NOW)


@pytest.mark.parametrize(
    "header",
    [None, "", "garbage", "t=abc,v1=ff", "t=1700000000", "v1=ff", "t=,v1="],
)
def test_a_missing_or_malformed_header_is_refused(header):
    with pytest.raises(PaymentSignatureError):
        verify_signature(SECRET, header, b"{}", NOW)


def test_a_body_changed_after_signing_is_refused():
    header = sign(SECRET, b'{"amount":100}', NOW)
    with pytest.raises(PaymentSignatureError):
        verify_signature(SECRET, header, b'{"amount":1}', NOW)


def test_a_signature_made_with_another_secret_is_refused():
    with pytest.raises(PaymentSignatureError):
        verify_signature(SECRET, sign("whsec_other", b"{}", NOW), b"{}", NOW)


def test_an_old_signature_is_refused_so_a_captured_request_cannot_be_replayed_later():
    header = sign(SECRET, b"{}", NOW)
    verify_signature(SECRET, header, b"{}", NOW + timedelta(minutes=4))
    with pytest.raises(PaymentSignatureError):
        verify_signature(SECRET, header, b"{}", NOW + timedelta(minutes=6))


def test_a_future_dated_signature_is_refused_too():
    with pytest.raises(PaymentSignatureError):
        verify_signature(SECRET, sign(SECRET, b"{}", NOW + timedelta(minutes=10)), b"{}", NOW)


def test_any_one_of_several_v1_signatures_may_match():
    good = sign(SECRET, b"{}", NOW)
    stamp, _, digest = good.partition(",v1=")
    verify_signature(SECRET, f"{stamp},v1={'0' * 64},v1={digest}", b"{}", NOW)


def test_parse_webhook_checks_the_signature_before_reading_the_body():
    with pytest.raises(PaymentSignatureError):
        provider().parse_webhook({"Stripe-Signature": "t=1,v1=00"}, b"not json", NOW)


def test_a_signed_body_that_is_not_json_or_not_an_event_is_refused():
    for raw in (b"not json", b"[1, 2]"):
        with pytest.raises(PaymentSignatureError):
            provider().parse_webhook({"stripe-signature": sign(SECRET, raw, NOW)}, raw, NOW)


def test_header_names_are_matched_case_insensitively():
    raw = body({"id": "evt_1", "type": "ping", "created": CREATED})
    assert provider().parse_webhook({"STRIPE-SIGNATURE": sign(SECRET, raw, NOW)}, raw, NOW) is None


# ---- normalising ---------------------------------------------------------------------------------------


def subscription_event(kind="customer.subscription.updated", **over):
    obj = {
        "id": "sub_1",
        "customer": "cus_1",
        "status": "active",
        "cancel_at_period_end": False,
        "metadata": {"user_id": "11111111-1111-1111-1111-111111111111"},
        "current_period_start": CREATED,
        "current_period_end": CREATED + 30 * 86400,
        "items": {"data": [{"price": {"id": "price_pro_month"}}]},
        **over,
    }
    return {"id": "evt_sub", "type": kind, "created": CREATED, "data": {"object": obj}}


def test_a_subscription_update_carries_price_user_status_and_period():
    e = normalise(subscription_event())
    assert e is not None and e.type is T.SUBSCRIPTION_UPDATED
    assert (e.provider, e.event_id, e.provider_subscription_id) == ("stripe", "evt_sub", "sub_1")
    assert e.provider_price_id == "price_pro_month" and e.user_id.startswith("1111")
    assert e.provider_status == "active" and e.cancel_at_period_end is False
    assert e.period_end == datetime.fromtimestamp(CREATED + 30 * 86400, UTC)


def test_the_period_is_read_from_the_first_item_on_newer_api_versions():
    obj = subscription_event()["data"]["object"]
    del obj["current_period_start"], obj["current_period_end"]
    obj["items"]["data"][0].update(current_period_start=CREATED, current_period_end=CREATED + 86400)
    e = normalise(
        {"id": "evt", "type": "customer.subscription.created", "created": CREATED, "data": {"object": obj}}
    )
    assert e is not None and e.period_end == datetime.fromtimestamp(CREATED + 86400, UTC)


def test_a_deleted_subscription_is_a_cancellation():
    e = normalise(subscription_event("customer.subscription.deleted", status="canceled"))
    assert e is not None and e.type is T.SUBSCRIPTION_CANCELED


def invoice_event(kind="invoice.paid", **over):
    obj = {
        "id": "in_1",
        "customer": "cus_1",
        "subscription": "sub_1",
        "currency": "usd",
        "amount_paid": 999,
        "amount_due": 999,
        "hosted_invoice_url": "https://invoice.stripe.com/i/1",
        "lines": {"data": [{"period": {"start": CREATED, "end": CREATED + 30 * 86400}}]},
        **over,
    }
    return {"id": "evt_inv", "type": kind, "created": CREATED, "data": {"object": obj}}


def test_a_paid_invoice_is_a_successful_payment_with_amount_currency_and_link():
    e = normalise(invoice_event())
    assert e is not None and e.type is T.PAYMENT_SUCCEEDED
    assert (e.provider_payment_id, e.amount_minor, e.currency) == ("in_1", 999, "USD")
    assert e.invoice_url == "https://invoice.stripe.com/i/1" and e.provider_subscription_id == "sub_1"
    assert e.period_end == datetime.fromtimestamp(CREATED + 30 * 86400, UTC)


def test_a_failed_invoice_is_a_failed_payment_with_a_reason_that_is_ours_not_stripes():
    e = normalise(invoice_event("invoice.payment_failed", amount_due=1500))
    assert e is not None and e.type is T.PAYMENT_FAILED and e.amount_minor == 1500
    assert e.failure_reason and "declined" in e.failure_reason


def test_the_subscription_of_an_invoice_is_found_under_parent_on_newer_api_versions():
    obj = invoice_event()["data"]["object"]
    del obj["subscription"]
    obj["parent"] = {"subscription_details": {"subscription": "sub_new"}}
    e = normalise({"id": "evt", "type": "invoice.paid", "created": CREATED, "data": {"object": obj}})
    assert e is not None and e.provider_subscription_id == "sub_new"


def test_checkout_completed_is_read_only_for_subscriptions():
    session = {
        "mode": "subscription",
        "client_reference_id": "u-1",
        "customer": "cus_1",
        "subscription": "sub_1",
        "payment_status": "paid",
    }
    e = normalise(
        {"id": "evt_c", "type": "checkout.session.completed", "created": CREATED, "data": {"object": session}}
    )
    assert e is not None and e.type is T.CHECKOUT_COMPLETED and e.provider_status == "paid"
    assert e.user_id == "u-1" and e.provider_subscription_id == "sub_1"
    session["mode"] = "payment"
    assert (
        normalise(
            {
                "id": "evt_c",
                "type": "checkout.session.completed",
                "created": CREATED,
                "data": {"object": session},
            }
        )
        is None
    )


def test_refunds_and_disputes_are_recognised():
    refund = normalise(
        {
            "id": "e1",
            "type": "charge.refunded",
            "created": CREATED,
            "data": {"object": {"invoice": "in_1", "amount_refunded": 999, "currency": "usd"}},
        }
    )
    assert refund is not None and refund.type is T.REFUNDED and refund.provider_payment_id == "in_1"
    dispute = normalise(
        {
            "id": "e2",
            "type": "charge.dispute.created",
            "created": CREATED,
            "data": {"object": {"id": "dp_1", "amount": 999, "currency": "usd"}},
        }
    )
    assert dispute is not None and dispute.type is T.DISPUTE_OPENED


@pytest.mark.parametrize("kind", ["customer.created", "payment_intent.succeeded", "ping", ""])
def test_events_we_do_not_act_on_are_ignored(kind):
    assert normalise({"id": "evt_x", "type": kind, "created": CREATED, "data": {"object": {}}}) is None


def test_an_event_without_an_id_cannot_be_deduplicated_so_it_is_ignored():
    assert normalise({"type": "invoice.paid", "created": CREATED, "data": {"object": {}}}) is None
