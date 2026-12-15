"""Normalised provider errors. Implementations translate vendor errors into these."""


class ProviderError(Exception):
    """Base class. `retryable` tells the resilience layer whether another attempt may succeed."""

    code = "provider_error"
    retryable = False

    def __init__(self, message: str = "", *, provider: str = "", retry_after: float | None = None) -> None:
        super().__init__(message or self.code)
        self.provider = provider
        self.retry_after = retry_after


class ProviderNotConfigured(ProviderError):
    code = "provider_not_configured"


class ProviderAuthError(ProviderError):
    code = "provider_auth_error"


class ProviderBadRequest(ProviderError):
    code = "provider_bad_request"


class ProviderTimeout(ProviderError):
    code = "provider_timeout"
    retryable = True


class ProviderRateLimited(ProviderError):
    code = "provider_rate_limited"
    retryable = True


class ProviderUnavailable(ProviderError):
    code = "provider_unavailable"
    retryable = True


class ProviderCircuitOpen(ProviderUnavailable):
    """Raised without calling the provider while its circuit breaker is open."""

    code = "provider_circuit_open"
    retryable = False


class AIOutputInvalid(ProviderError):
    """The model returned output that failed schema validation after the repair attempt."""

    code = "ai_output_invalid"
