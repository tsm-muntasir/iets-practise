"""OpenAI text-to-speech, over the `/audio/speech` HTTP endpoint with httpx.

Written from OpenAI's documented behaviour and NOT run against the live API: no key was available. What it
relies on (the first real run must confirm each point):
  - POST {base}/audio/speech with JSON {model, input, voice, response_format} and `Authorization: Bearer`.
  - a successful reply whose body is the audio itself, in the requested format.
  - errors by HTTP status, with 429 told apart (too fast, or out of credit) by `error.code`.

The model and the voice are configuration (`OPENAI_TTS_MODEL`, `OPENAI_TTS_VOICE`). None is hardcoded.
Accent: OpenAI does not label its voices as British or American in a way that can be relied on, so
`verified_accent` is always None, and the interface forbids calling this audio British or American.
"""

import httpx

from app.ai.providers.openai_llm import _QUOTA_MARKERS, DEFAULT_BASE_URL, _error_fields, _retry_after
from app.core.provider_errors import (
    ProviderAuthError,
    ProviderBadRequest,
    ProviderQuotaExhausted,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
)
from app.speech.interfaces import AudioOutput, Locale

AUDIO_FORMAT = "mp3"
MAX_INPUT_CHARS = 4000


class OpenAITTS:
    name = "openai-tts"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        default_voice: str,
        http: httpx.AsyncClient,
        timeout_seconds: float = 30.0,
        base_url: str = DEFAULT_BASE_URL,
    ) -> None:
        self._key, self._model, self._voice, self._http = api_key, model, default_voice, http
        self._timeout = timeout_seconds
        self._url = f"{base_url.rstrip('/')}/audio/speech"

    async def synthesize(self, text: str, *, voice: str, locale: Locale) -> AudioOutput:
        spoken = text.strip()[:MAX_INPUT_CHARS]
        if not spoken:
            raise ProviderBadRequest("There is nothing to say.", provider=self.name)
        chosen = voice or self._voice
        try:
            response = await self._http.post(
                self._url,
                json={
                    "model": self._model,
                    "input": spoken,
                    "voice": chosen,
                    "response_format": AUDIO_FORMAT,
                },
                headers={"Authorization": f"Bearer {self._key}"},
                timeout=self._timeout,
            )
        except httpx.TimeoutException as exc:
            raise ProviderTimeout("OpenAI speech did not answer in time.", provider=self.name) from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailable(
                f"OpenAI speech could not be reached ({type(exc).__name__}).", provider=self.name
            ) from exc
        self._check(response)
        if not response.content:
            raise ProviderUnavailable("OpenAI speech returned no audio.", provider=self.name)
        return AudioOutput(data=response.content, mime_type="audio/mpeg", voice=chosen, verified_accent=None)

    def _check(self, response: httpx.Response) -> None:
        status = response.status_code
        if status < 400:
            return
        code, kind = _error_fields(response)
        if status in (401, 403):
            raise ProviderAuthError("OpenAI rejected the API key or its permissions.", provider=self.name)
        if status == 429:
            if any(marker in (code, kind) for marker in _QUOTA_MARKERS):
                raise ProviderQuotaExhausted("The OpenAI account is out of credit.", provider=self.name)
            raise ProviderRateLimited(
                "OpenAI is rate limiting requests.", provider=self.name, retry_after=_retry_after(response)
            )
        if status in (408, 409, 425) or status >= 500:
            raise ProviderUnavailable(f"OpenAI speech had a problem (HTTP {status}).", provider=self.name)
        raise ProviderBadRequest(f"OpenAI speech rejected the request (HTTP {status}).", provider=self.name)
