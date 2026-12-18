"""The Stripe HTTP client against a mocked Stripe. Proves what we send and how replies and errors are handled.
It does not prove Stripe accepts these requests: no real Stripe call has been made (docs/PAYMENTS.md)."""

from urllib.parse import parse_qs

import pytest

pytest.importorskip("httpx")
pytest.importorskip("respx")

import httpx  # noqa: E402
import respx  # noqa: E402

from app.payments.interfaces import PaymentProviderError  # noqa: E402
from app.payments.stripe_provider import StripeProvider  # noqa: E402

KEY = "sk_test_SECRET-key"
BASE = "https://api.stripe.com"


def make(http: httpx.AsyncClient) -> StripeProvider:
    return StripeProvider(secret_key=KEY, webhook_secret="whsec_x", http=http)


def form(request: httpx.Request) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(request.content.decode()).items()}


async def start(http, **over):
    args = {
        "user_id": "user-1",
        "email": "a@example.com",
        "provider_price_id": "price_1",
        "success_url": "https://app.test/ok",
        "cancel_url": "https://app.test/no",
        "idempotency_key": "key-1",
        **over,
    }
    return await make(http).create_checkout(**args)


@respx.mock
async def test_checkout_asks_for_a_subscription_and_tags_it_with_our_user_id():
    route = respx.post(f"{BASE}/v1/checkout/sessions").respond(
        200, json={"id": "cs_1", "url": "https://checkout.stripe.com/c/pay/cs_1"}
    )
    async with httpx.AsyncClient() as http:
        session = await start(http)
    assert (
        session.redirect_url == "https://checkout.stripe.com/c/pay/cs_1"
        and session.provider_reference == "cs_1"
    )
    request = route.calls.last.request
    sent = form(request)
    assert (
        request.headers["authorization"] == f"Bearer {KEY}" and request.headers["idempotency-key"] == "key-1"
    )
    assert sent["mode"] == "subscription" and sent["line_items[0][price]"] == "price_1"
    assert (
        sent["client_reference_id"] == "user-1" and sent["subscription_data[metadata][user_id]"] == "user-1"
    )
    assert sent["customer_email"] == "a@example.com"
    assert sent["success_url"] == "https://app.test/ok" and sent["cancel_url"] == "https://app.test/no"


@respx.mock
async def test_checkout_without_an_email_does_not_send_one():
    route = respx.post(f"{BASE}/v1/checkout/sessions").respond(
        200, json={"id": "cs_1", "url": "https://x.test/c"}
    )
    async with httpx.AsyncClient() as http:
        await start(http, email=None)
    assert "customer_email" not in form(route.calls.last.request)


@respx.mock
@pytest.mark.parametrize(
    "reply",
    [{"id": "cs_1"}, {"id": "cs_1", "url": "http://insecure.test/c"}, {"url": "https://ok.test/c"}, []],
)
async def test_a_checkout_reply_without_a_safe_https_address_is_refused(reply):
    respx.post(f"{BASE}/v1/checkout/sessions").respond(200, json=reply)
    async with httpx.AsyncClient() as http:
        with pytest.raises(PaymentProviderError):
            await start(http)


@respx.mock
async def test_an_error_reply_becomes_a_provider_error_that_does_not_repeat_stripes_message():
    respx.post(f"{BASE}/v1/checkout/sessions").respond(
        400, json={"error": {"message": f"No such price: price_1 (key {KEY})"}}
    )
    async with httpx.AsyncClient() as http:
        with pytest.raises(PaymentProviderError) as caught:
            await start(http)
    assert caught.value.status == 400
    assert "price_1" not in str(caught.value) and KEY not in str(caught.value)


@respx.mock
async def test_a_network_failure_and_a_non_json_reply_are_provider_errors():
    respx.post(f"{BASE}/v1/checkout/sessions").mock(side_effect=httpx.ConnectTimeout("slow"))
    async with httpx.AsyncClient() as http:
        with pytest.raises(PaymentProviderError):
            await start(http)
    respx.post(f"{BASE}/v1/checkout/sessions").respond(200, content=b"<html>")
    async with httpx.AsyncClient() as http:
        with pytest.raises(PaymentProviderError):
            await start(http)


@respx.mock
async def test_cancel_sets_cancel_at_period_end_and_nothing_else():
    route = respx.post(f"{BASE}/v1/subscriptions/sub_1").respond(200, json={"id": "sub_1"})
    async with httpx.AsyncClient() as http:
        await make(http).cancel_at_period_end("sub_1")
    assert form(route.calls.last.request) == {"cancel_at_period_end": "true"}


@respx.mock
async def test_the_portal_session_is_made_for_the_customer_and_returns_to_us():
    route = respx.post(f"{BASE}/v1/billing_portal/sessions").respond(
        200, json={"url": "https://billing.stripe.com/p/session/x"}
    )
    async with httpx.AsyncClient() as http:
        url = await make(http).create_portal_session("cus_1", "https://app.test/back")
    assert url == "https://billing.stripe.com/p/session/x"
    assert form(route.calls.last.request) == {"customer": "cus_1", "return_url": "https://app.test/back"}
