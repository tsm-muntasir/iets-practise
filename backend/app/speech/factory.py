"""Build the configured speech-to-text provider. Nothing is guessed: an unconfigured provider is None."""

import httpx

from app.core.config import Settings
from app.core.provider_status import Capability, evaluate_provider_status
from app.speech.deepgram_stt import DeepgramSTT
from app.speech.interfaces import SpeechToTextProvider


def build_stt(settings: Settings, http: httpx.AsyncClient) -> SpeechToTextProvider | None:
    status = evaluate_provider_status(Capability.STT, settings.provider_settings(), settings.app_env)
    if not status.usable:
        return None
    if status.provider == "deepgram":
        # Presence of these was checked by evaluate_provider_status.
        assert settings.deepgram_api_key and settings.deepgram_model
        return DeepgramSTT(
            api_key=settings.deepgram_api_key.get_secret_value(),
            model=settings.deepgram_model,
            http=http,
            timeout_seconds=max(settings.ai_timeout_seconds, 60.0),
        )
    return None  # there is no development stand-in for speech recognition: a canned transcript would be a lie
