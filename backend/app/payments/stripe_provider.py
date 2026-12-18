"""Stripe, over its HTTP API with httpx, and its signed webhooks.

Written from Stripe's documented behaviour and NOT run against Stripe: no keys were available. What it
relies on (docs/PAYMENTS.md lists each as [Verify]):

  - Webhook signature: header `Stripe-Signature: t=<unix time>,v1=<hex>[,v1=<hex>]`, where v1 is
    HMAC-SHA256 of `<t>.<raw body>` with the endpoint secret. A timestamp too far from now is refused.
  - Events: checkout.session.completed, customer.subscription.updated / .deleted, invoice.paid,
    invoice.payment_failed, charge.refunded, charge.dispute.created. The current period of a subscription is
    read from the subscription itself or, on newer API versions, from its first item.
  - Requests: form-encoded POSTs to /v1/checkout/sessions, /v1/billing_portal/sessions and
    /v1/subscriptions/{id}, with `Authorization: Bearer <secret key>` and an `Idempotency-Key`.

Card details never reach this server: the learner pays on Stripe's hosted page.
"""

import hashlib
import hmac
import json
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

import httpx

from app.payments.interfaces import (
    CheckoutSession,
    PaymentCapabilities,
    PaymentEvent,
    PaymentEventType,
    PaymentProviderError,
    PaymentSignatureError,
)

API = "https://api.stripe.com"
TOLERANCE_SECONDS = 300


def verify_signature(secret: str, header: str | None, raw_body: bytes, now: datetime) -> None:
    """Raise PaymentSignatureError unless the header is a valid, recent signature of this exact body."""
    if not header:
        raise PaymentSignatureError("missing signature header")
    timestamp: int | None = None
    candidates: list[str] = []
    for part in header.split(","):
        key, _, value = part.strip().partition("=")
        if key == "t" and value.isdigit():
            timestamp = int(value)
        elif key == "v1" and value:
            candidates.append(value)
    if timestamp is None or not candidates:
        raise PaymentSignatureError("malformed signature header")
    if abs(now.timestamp() - timestamp) > TOLERANCE_SECONDS:
        raise PaymentSignatureError("signature timestamp outside the allowed window")
    expected = hmac.new(secret.encode(), f"{timestamp}.".encode() + raw_body, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, c) for c in candidates):
        raise PaymentSignatureError("signature does not match")


def sign(secret: str, raw_body: bytes, at: datetime) -> str:
    """The header Stripe would send. Used by tests and by nothing else."""
    stamp = int(at.timestamp())
    digest = hmac.new(secret.encode(), f"{stamp}.".encode() + raw_body, hashlib.sha256).hexdigest()
    return f"t={stamp},v1={digest}"


def _at(value: Any) -> datetime | None:
    return datetime.fromtimestamp(int(value), UTC) if isinstance(value, int | float) else None


def _first_item(obj: Mapping[str, Any]) -> Mapping[str, Any]:
    items = (obj.get("items") or {}).get("data") or []
    return items[0] if items and isinstance(items[0], Mapping) else {}


def _subscription_of_invoice(obj: Mapping[str, Any]) -> str | None:
    direct = obj.get("subscription")
    if isinstance(direct, str):
        return direct
    parent = ((obj.get("parent") or {}).get("subscription_details") or {}).get("subscription")
    return parent if isinstance(parent, str) else None


def _period_of_invoice(obj: Mapping[str, Any]) -> tuple[datetime | None, datetime | None]:
    lines = (obj.get("lines") or {}).get("data") or []
    period = (lines[0].get("period") if lines and isinstance(lines[0], Mapping) else None) or {}
    return _at(period.get("start")), _at(period.get("end"))


def normalise(event: Mapping[str, Any]) -> PaymentEvent | None:
    """A Stripe event as one of ours, or None if it is not something we act on."""
    kind = str(event.get("type", ""))
    obj: Mapping[str, Any] = (event.get("data") or {}).get("object") or {}
    base: dict[str, Any] = {
        "provider": "stripe",
        "event_id": str(event.get("id", "")),
        "occurred_at": _at(event.get("created")) or datetime.now(UTC),
    }
    if not base["event_id"]:
        return None

    if kind == "checkout.session.completed":
        if obj.get("mode") != "subscription":
            return None
        return PaymentEvent(
            type=PaymentEventType.CHECKOUT_COMPLETED,
            user_id=obj.get("client_reference_id"),
            provider_customer_id=obj.get("customer"),
            provider_subscription_id=obj.get("subscription"),
            provider_status=obj.get("payment_status"),
            **base,
        )
    if kind in (
        "customer.subscription.created",
        "customer.subscription.updated",
        "customer.subscription.deleted",
    ):
        item = _first_item(obj)
        price = (item.get("price") or {}).get("id")
        start = obj.get("current_period_start") or item.get("current_period_start")
        end = obj.get("current_period_end") or item.get("current_period_end")
        deleted = kind.endswith("deleted")
        return PaymentEvent(
            type=PaymentEventType.SUBSCRIPTION_CANCELED if deleted else PaymentEventType.SUBSCRIPTION_UPDATED,
            user_id=(obj.get("metadata") or {}).get("user_id"),
            provider_customer_id=obj.get("customer"),
            provider_subscription_id=obj.get("id"),
            provider_price_id=price,
            period_start=_at(start),
            period_end=_at(end),
            cancel_at_period_end=bool(obj.get("cancel_at_period_end")),
            provider_status=obj.get("status"),
            **base,
        )
    if kind in ("invoice.paid", "invoice.payment_failed"):
        start, end = _period_of_invoice(obj)
        paid = kind == "invoice.paid"
        return PaymentEvent(
            type=PaymentEventType.PAYMENT_SUCCEEDED if paid else PaymentEventType.PAYMENT_FAILED,
            provider_customer_id=obj.get("customer"),
            provider_subscription_id=_subscription_of_invoice(obj),
            provider_payment_id=obj.get("id"),
            amount_minor=obj.get("amount_paid") if paid else obj.get("amount_due"),
            currency=str(obj.get("currency", "")).upper() or None,
            invoice_url=obj.get("hosted_invoice_url"),
            period_start=start,
            period_end=end,
            failure_reason=None if paid else "The payment was declined or could not be completed.",
            **base,
        )
    if kind == "charge.refunded":
        return PaymentEvent(
            type=PaymentEventType.REFUNDED,
            provider_customer_id=obj.get("customer"),
            provider_payment_id=obj.get("invoice"),
            amount_minor=obj.get("amount_refunded"),
            currency=str(obj.get("currency", "")).upper() or None,
            **base,
        )
    if kind == "charge.dispute.created":
        return PaymentEvent(
            type=PaymentEventType.DISPUTE_OPENED,
            provider_payment_id=obj.get("id"),
            amount_minor=obj.get("amount"),
            currency=str(obj.get("currency", "")).upper() or None,
            **base,
        )
    return None


class StripeProvider:
    code = "stripe"
    capabilities = PaymentCapabilities(
        recurring=True, webhooks=True, needs_server_validation=False, refunds=True, customer_portal=True
    )

    def __init__(
        self,
        *,
        secret_key: str,
        webhook_secret: str,
        http: httpx.AsyncClient,
        timeout_seconds: float = 20.0,
        base_url: str = API,
    ) -> None:
        self._key, self._webhook_secret, self._http = secret_key, webhook_secret, http
        self._timeout, self._base = timeout_seconds, base_url.rstrip("/")

    async def _post(
        self, path: str, data: dict[str, str], idempotency_key: str | None = None
    ) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {self._key}"}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        try:
            response = await self._http.post(
                f"{self._base}{path}", data=data, headers=headers, timeout=self._timeout
            )
        except httpx.HTTPError as exc:
            raise PaymentProviderError(f"Stripe could not be reached ({type(exc).__name__})") from exc
        if response.status_code >= 400:
            # Never copy Stripe's message onward: it can echo what we sent.
            raise PaymentProviderError(
                f"Stripe rejected the request (HTTP {response.status_code})", status=response.status_code
            )
        try:
            body = response.json()
        except ValueError as exc:
            raise PaymentProviderError("Stripe returned a reply that is not JSON") from exc
        if not isinstance(body, dict):
            raise PaymentProviderError("Stripe returned an unexpected reply")
        return body

    async def create_checkout(
        self,
        *,
        user_id: str,
        email: str | None,
        provider_price_id: str,
        success_url: str,
        cancel_url: str,
        idempotency_key: str,
    ) -> CheckoutSession:
        data = {
            "mode": "subscription",
            "line_items[0][price]": provider_price_id,
            "line_items[0][quantity]": "1",
            "success_url": success_url,
            "cancel_url": cancel_url,
            "client_reference_id": user_id,
            "subscription_data[metadata][user_id]": user_id,
        }
        if email:
            data["customer_email"] = email
        body = await self._post("/v1/checkout/sessions", data, idempotency_key)
        url, session_id = body.get("url"), body.get("id")
        if not isinstance(url, str) or not url.startswith("https://") or not isinstance(session_id, str):
            raise PaymentProviderError("Stripe did not return a checkout address")
        return CheckoutSession("stripe", url, session_id)

    def parse_webhook(
        self, headers: Mapping[str, str], raw_body: bytes, now: datetime
    ) -> PaymentEvent | None:
        lowered = {k.lower(): v for k, v in headers.items()}
        verify_signature(self._webhook_secret, lowered.get("stripe-signature"), raw_body, now)
        try:
            event = json.loads(raw_body)
        except ValueError as exc:
            raise PaymentSignatureError("body is not JSON") from exc
        if not isinstance(event, dict):
            raise PaymentSignatureError("body is not an event")
        return normalise(event)

    async def cancel_at_period_end(self, provider_subscription_id: str) -> None:
        await self._post(f"/v1/subscriptions/{provider_subscription_id}", {"cancel_at_period_end": "true"})

    async def create_portal_session(self, provider_customer_id: str, return_url: str) -> str:
        body = await self._post(
            "/v1/billing_portal/sessions", {"customer": provider_customer_id, "return_url": return_url}
        )
        url = body.get("url")
        if not isinstance(url, str) or not url.startswith("https://"):
            raise PaymentProviderError("Stripe did not return a portal address")
        return url
