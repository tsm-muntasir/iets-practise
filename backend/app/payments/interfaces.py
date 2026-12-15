"""Payment provider interface. See docs/PAYMENTS.md.

Only the contract exists. No gateway is integrated: Stripe arrives in Phase 8, and a Bangladesh
gateway is not chosen until merchant eligibility and commercial terms are confirmed. Subscription
business logic depends on these types only, so adding or replacing a gateway touches no business
rules.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol


class PaymentEventType(StrEnum):
    PAYMENT_SUCCEEDED = "payment_succeeded"
    PAYMENT_FAILED = "payment_failed"
    SUBSCRIPTION_UPDATED = "subscription_updated"
    SUBSCRIPTION_CANCELED = "subscription_canceled"
    REFUNDED = "refunded"
    DISPUTE_OPENED = "dispute_opened"


@dataclass(frozen=True)
class PaymentCapabilities:
    """What a gateway can really do. Never assume recurring billing, especially for local gateways."""

    recurring: bool
    webhooks: bool
    needs_server_validation: bool  # redirect and callback are untrusted until the API confirms
    refunds: bool
    customer_portal: bool


@dataclass(frozen=True)
class CheckoutSession:
    provider: str
    redirect_url: str
    provider_reference: str


@dataclass(frozen=True)
class VerifiedPayment:
    provider: str
    provider_payment_id: str
    amount_minor: int
    currency: str
    paid_at: datetime


@dataclass(frozen=True)
class PaymentEvent:
    provider: str
    event_id: str  # unique per provider, used for idempotency
    type: PaymentEventType
    provider_subscription_id: str | None
    provider_payment_id: str | None
    amount_minor: int | None
    currency: str | None
    period_end: datetime | None
    occurred_at: datetime


class PaymentSignatureError(Exception):
    """A webhook failed signature or timestamp verification and must be rejected."""


class PaymentProvider(Protocol):
    code: str
    capabilities: PaymentCapabilities

    async def create_checkout(
        self, *, user_id: str, plan_price_id: str, success_url: str, cancel_url: str, idempotency_key: str
    ) -> CheckoutSession: ...

    async def verify_payment(self, reference: str) -> VerifiedPayment:
        """Ask the gateway directly. Used where the redirect or callback cannot be trusted alone."""
        ...

    def parse_webhook(self, headers: Mapping[str, str], raw_body: bytes) -> PaymentEvent:
        """Verify the signature on the raw body, then normalise. Raise PaymentSignatureError if invalid."""
        ...

    async def cancel(self, provider_subscription_id: str) -> None: ...

    async def create_portal_session(self, provider_customer_id: str) -> str | None: ...
