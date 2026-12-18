"""Build the configured payment providers. Nothing is guessed: an unconfigured provider is None."""

import httpx

from app.core.config import Settings
from app.payments.stripe_provider import StripeProvider


def build_stripe(settings: Settings, http: httpx.AsyncClient) -> StripeProvider | None:
    """Stripe, only when payments are switched on and both secrets are set."""
    if not settings.payments_enabled or not settings.stripe_secret_key or not settings.stripe_webhook_secret:
        return None
    return StripeProvider(
        secret_key=settings.stripe_secret_key.get_secret_value(),
        webhook_secret=settings.stripe_webhook_secret.get_secret_value(),
        http=http,
    )
