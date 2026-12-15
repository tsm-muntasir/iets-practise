"""Consistent error type and response shape.

Every error response is `{"error": {"code", "message", "details", "request_id"}}`.
"""

from typing import Any

from app.core.logging import request_id_var


class AppError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code:
            self.code = code
        if status_code:
            self.status_code = status_code
        self.details = details or {}
        self.headers = headers or {}


class Unauthorized(AppError):
    status_code = 401
    code = "unauthorized"


class Forbidden(AppError):
    status_code = 403
    code = "forbidden"


class NotFound(AppError):
    status_code = 404
    code = "not_found"


class Conflict(AppError):
    status_code = 409
    code = "conflict"


class TooManyRequests(AppError):
    status_code = 429
    code = "rate_limited"


def error_body(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
            "request_id": request_id_var.get(),
        }
    }


def map_provider_error(exc: Exception) -> tuple[int, str, str]:
    """(HTTP status, code, user-safe message) for a provider failure. Imported lazily to avoid a cycle."""
    from app.core import provider_errors as pe

    if isinstance(exc, pe.ProviderNotConfigured):
        return 503, "ai_not_configured", "This feature is not available yet."
    if isinstance(exc, pe.AIRefusal):
        return 422, "ai_refused", "The AI could not help with that request."
    if isinstance(exc, pe.AIOutputInvalid | pe.AIOutputTruncated):
        return 502, "ai_output_invalid", "The AI gave an unusable answer. Please try again."
    if isinstance(exc, pe.ProviderBadRequest):
        return 502, "ai_error", "The AI service had a problem. Please try again later."
    # Unavailable, timeout, rate limited, circuit open, auth error and out-of-credit all look the same to a
    # learner: try again later. Operators see the real reason in the usage log and provider status.
    return 503, "ai_unavailable", "The AI service is busy or unavailable. Please try again in a moment."
