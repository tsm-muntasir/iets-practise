"""Provider configuration status. Standard library only.

A provider is `configured` only when its credentials and every required model setting are
present. Nothing is defaulted to a guessed model name. Features that need an unconfigured
provider report the state instead of producing fabricated output.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum


class Capability(StrEnum):
    LLM = "llm"
    STT = "stt"
    TTS = "tts"
    PRONUNCIATION = "pronunciation"


class ProviderState(StrEnum):
    CONFIGURED = "configured"
    NOT_CONFIGURED = "not_configured"
    DISABLED = "disabled"  # selected provider is "none"
    DEV_FALLBACK = "dev_fallback"  # labelled development provider, refused outside development
    UNKNOWN_PROVIDER = "unknown_provider"


# provider code -> required setting names (as keys in the settings mapping)
REQUIRED_SETTINGS: dict[Capability, dict[str, tuple[str, ...]]] = {
    Capability.LLM: {"openai": ("OPENAI_API_KEY", "OPENAI_MODEL_FAST", "OPENAI_MODEL_QUALITY")},
    Capability.TTS: {"openai": ("OPENAI_API_KEY", "OPENAI_TTS_MODEL", "OPENAI_TTS_VOICE")},
    Capability.STT: {"deepgram": ("DEEPGRAM_API_KEY", "DEEPGRAM_MODEL")},
    Capability.PRONUNCIATION: {"azure": ("AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION")},
}

SELECTOR_SETTING: dict[Capability, str] = {
    Capability.LLM: "LLM_PROVIDER",
    Capability.STT: "STT_PROVIDER",
    Capability.TTS: "TTS_PROVIDER",
    Capability.PRONUNCIATION: "PRONUNCIATION_PROVIDER",
}

DEV_FALLBACK_CODE = "dev-fallback"
NON_PRODUCTION_ENVS = frozenset({"development", "test"})


@dataclass(frozen=True)
class ProviderStatus:
    capability: Capability
    provider: str
    state: ProviderState
    missing: tuple[str, ...] = field(default_factory=tuple)
    detail: str = ""

    @property
    def usable(self) -> bool:
        return self.state in (ProviderState.CONFIGURED, ProviderState.DEV_FALLBACK)

    def public_dict(self) -> dict[str, object]:
        """Safe for API output: names of missing settings are shown, values never are."""
        return {
            "capability": self.capability.value,
            "provider": self.provider,
            "state": self.state.value,
            "missing_settings": list(self.missing),
            "detail": self.detail,
        }


def evaluate_provider_status(
    capability: Capability, settings: Mapping[str, str | None], app_env: str
) -> ProviderStatus:
    provider = (settings.get(SELECTOR_SETTING[capability]) or "none").strip().lower()
    if provider in ("", "none"):
        return ProviderStatus(capability, "none", ProviderState.DISABLED, detail="No provider selected.")
    if provider == DEV_FALLBACK_CODE:
        if app_env not in NON_PRODUCTION_ENVS:
            return ProviderStatus(
                capability,
                provider,
                ProviderState.NOT_CONFIGURED,
                detail="The development fallback provider is refused in this environment.",
            )
        return ProviderStatus(
            capability,
            provider,
            ProviderState.DEV_FALLBACK,
            detail="Development fallback. Output is labelled and is not real provider output.",
        )
    required = REQUIRED_SETTINGS[capability].get(provider)
    if required is None:
        return ProviderStatus(
            capability,
            provider,
            ProviderState.UNKNOWN_PROVIDER,
            detail=f"'{provider}' is not a supported {capability.value} provider.",
        )
    missing = tuple(name for name in required if not (settings.get(name) or "").strip())
    if missing:
        return ProviderStatus(
            capability,
            provider,
            ProviderState.NOT_CONFIGURED,
            missing=missing,
            detail="Required settings are missing.",
        )
    return ProviderStatus(capability, provider, ProviderState.CONFIGURED)


def evaluate_all(settings: Mapping[str, str | None], app_env: str) -> dict[Capability, ProviderStatus]:
    return {cap: evaluate_provider_status(cap, settings, app_env) for cap in Capability}
