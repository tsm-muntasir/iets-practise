"""Build the configured LLM provider from settings. Nothing is guessed: an unconfigured provider is None."""

import httpx

from app.ai.interfaces import LLMProvider
from app.ai.providers.dev_fallback import DevFallbackLLM
from app.ai.providers.openai_llm import OpenAILLM
from app.ai.resilient import FallbackLLM, ResilientLLM
from app.core.config import Settings
from app.core.provider_status import Capability, ProviderStatus, evaluate_provider_status
from app.core.resilience import CircuitBreaker


def _build_one(provider: str, settings: Settings, http: httpx.AsyncClient) -> LLMProvider:
    if provider == "openai":
        # Presence of these was checked by evaluate_provider_status.
        assert settings.openai_api_key and settings.openai_model_fast and settings.openai_model_quality
        return OpenAILLM(
            api_key=settings.openai_api_key.get_secret_value(),
            model_fast=settings.openai_model_fast,
            model_quality=settings.openai_model_quality,
            http=http,
            timeout_seconds=settings.ai_timeout_seconds,
        )
    if provider == "dev-fallback":
        return DevFallbackLLM()
    raise ValueError(f"No LLM implementation for provider '{provider}'")


def _wrap(provider: LLMProvider, settings: Settings) -> LLMProvider:
    return ResilientLLM(
        provider,
        breaker=CircuitBreaker(provider.name, failure_threshold=5, cooldown_seconds=30),
        max_retries=settings.ai_max_retries,
    )


def llm_status(settings: Settings, override_provider: str | None = None) -> ProviderStatus:
    values = settings.provider_settings()
    if override_provider is not None:
        values = {**values, "LLM_PROVIDER": override_provider}
    return evaluate_provider_status(Capability.LLM, values, settings.app_env)


def build_llm(settings: Settings, http: httpx.AsyncClient) -> LLMProvider | None:
    """The primary provider (with retries and a circuit breaker), plus the fallback if one is configured."""
    primary_status = llm_status(settings)
    if not primary_status.usable:
        return None
    primary = _wrap(_build_one(primary_status.provider, settings, http), settings)

    fallback_name = settings.llm_fallback_provider.strip().lower()
    if fallback_name in ("", "none", primary_status.provider):
        return primary
    fallback_status = llm_status(settings, fallback_name)
    if not fallback_status.usable:
        return primary  # a bad fallback must not take the primary down
    return FallbackLLM(primary, _wrap(_build_one(fallback_status.provider, settings, http), settings))
