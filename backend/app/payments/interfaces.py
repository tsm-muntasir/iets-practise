"""Payment provider interface and the normalised events every gateway is turned into.

Subscription business logic (app/core/subscription.py, app/services/subscription_service.py) depends on these
types only, so adding or replacing a gateway touches no business rules. See docs/PAYMENTS.md.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol


class PaymentEventType(StrEnum):
    CHECKOUT_COMPLETED = "checkout_completed"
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
class PaymentEvent:
    """One thing that happened at the gateway. Fields a gateway cannot supply are None."""

    provider: str
    event_id: str  # unique per provider: the idempotency key
    type: PaymentEventType
    occurred_at: datetime
    user_id: str | None = None  # our user id, carried by the checkout so it cannot be forged by a redirect
    provider_customer_id: str | None = None
    provider_subscription_id: str | None = None
    provider_price_id: str | None = None
    provider_payment_id: str | None = None
    amount_minor: int | None = None
    currency: str | None = None
    invoice_url: str | None = None
    period_start: datetime | None = None
    period_end: datetime | None = None
    cancel_at_period_end: bool | None = None
    provider_status: str | None = None  # the gateway's own status word, mapped by the state machine
    failure_reason: str | None = None


class PaymentSignatureError(Exception):
    """A webhook failed signature or timestamp verification and must be rejected."""


class PaymentProviderError(Exception):
    """The gateway could not do what was asked. The message is safe to log, never to show to a learner."""

    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class PaymentProvider(Protocol):
    code: str
    capabilities: PaymentCapabilities

    async def create_checkout(
        self,
        *,
        user_id: str,
        email: str | None,
        provider_price_id: str,
        success_url: str,
        cancel_url: str,
        idempotency_key: str,
    ) -> CheckoutSession: ...

    def parse_webhook(
        self, headers: Mapping[str, str], raw_body: bytes, now: datetime
    ) -> PaymentEvent | None:
        """Verify the signature on the raw body, then normalise. None for events we do not act on.

        Raise PaymentSignatureError if the signature or its timestamp is not valid.
        """
        ...

    async def cancel_at_period_end(self, provider_subscription_id: str) -> None: ...

    async def create_portal_session(self, provider_customer_id: str, return_url: str) -> str: ...
