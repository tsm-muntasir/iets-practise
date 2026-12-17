"""Deepgram speech-to-text for recorded audio (the pre-recorded `/v1/listen` endpoint), over httpx.

Written from Deepgram's documentation and NOT run against the live service: no key was available. What it
relies on (the first real run must confirm each point):
  - POST {base}/v1/listen?model=...&language=...&punctuate=true with the raw audio as the body, the
    audio's own Content-Type, and `Authorization: Token <key>`.
  - a JSON reply with results.channels[0].alternatives[0] holding `transcript`, `confidence` and
    `words`, each word having `word` (optionally `punctuated_word`), `start` and `end` in seconds,
    and `confidence`.
  - errors by HTTP status: 401 or 403 key, 400 bad audio or model, 413 too large, 429 rate limit,
    5xx upstream.
The model is configuration (`DEEPGRAM_MODEL`). None is hardcoded.
"""

import time
from typing import Any

import httpx

from app.core.provider_errors import (
    ProviderAuthError,
    ProviderBadRequest,
    ProviderQuotaExhausted,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
)
from app.speech.interfaces import AudioInput, Locale, STTCapabilities, Transcript, WordTiming

DEFAULT_BASE_URL = "https://api.deepgram.com"


class DeepgramSTT:
    name = "deepgram"
    capabilities = STTCapabilities(word_timestamps=True, punctuation=True, streaming=False, language_id=False)

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        http: httpx.AsyncClient,
        timeout_seconds: float = 60.0,
        base_url: str = DEFAULT_BASE_URL,
    ) -> None:
        self._key, self._model, self._http, self._timeout = api_key, model, http, timeout_seconds
        self._url = f"{base_url.rstrip('/')}/v1/listen"

    async def transcribe(self, audio: AudioInput, *, language_hint: Locale | None) -> Transcript:
        params = {
            "model": self._model,
            "punctuate": "true",
            "smart_format": "true",
            "language": language_hint or "en",
        }
        started = time.perf_counter()
        try:
            response = await self._http.post(
                self._url,
                params=params,
                content=audio.data,
                headers={"Authorization": f"Token {self._key}", "Content-Type": audio.mime_type},
                timeout=self._timeout,
            )
        except httpx.TimeoutException as exc:
            raise ProviderTimeout("Deepgram did not answer in time.", provider=self.name) from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailable(
                f"Deepgram could not be reached ({type(exc).__name__}).", provider=self.name
            ) from exc
        self._check_status(response)
        return self._parse(response, params["language"], int((time.perf_counter() - started) * 1000))

    def _check_status(self, response: httpx.Response) -> None:
        status = response.status_code
        if status < 400:
            return
        if status in (401, 403):
            raise ProviderAuthError("Deepgram rejected the API key or its permissions.", provider=self.name)
        if status == 402:
            raise ProviderQuotaExhausted("The Deepgram account is out of credit.", provider=self.name)
        if status == 429:
            raise ProviderRateLimited(
                "Deepgram is rate limiting requests.", provider=self.name, retry_after=_retry_after(response)
            )
        if status in (408, 409) or status >= 500:
            raise ProviderUnavailable(f"Deepgram had a problem (HTTP {status}).", provider=self.name)
        # 400, 413, 415, 422: the audio or the model name is the problem. Retrying the same thing cannot help.
        raise ProviderBadRequest(f"Deepgram rejected the request (HTTP {status}).", provider=self.name)

    def _parse(self, response: httpx.Response, language: str, _latency_ms: int) -> Transcript:
        try:
            body: dict[str, Any] = response.json()
            alternative = body["results"]["channels"][0]["alternatives"][0]
            text = str(alternative.get("transcript") or "").strip()
            raw_words = alternative.get("words") or []
            words = tuple(
                WordTiming(
                    word=str(w.get("punctuated_word") or w["word"]),
                    start_ms=int(round(float(w["start"]) * 1000)),
                    end_ms=int(round(float(w["end"]) * 1000)),
                    confidence=float(w["confidence"]) if w.get("confidence") is not None else None,
                )
                for w in raw_words
            )
            confidence = alternative.get("confidence")
            mean = float(confidence) if confidence is not None else None
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            raise ProviderUnavailable(
                "Deepgram returned a reply in an unexpected format.", provider=self.name
            ) from exc
        return Transcript(
            text=text,
            words=words,
            language=language,
            provider=self.name,
            model=self._model,
            mean_confidence=mean,
        )


def _retry_after(response: httpx.Response) -> float | None:
    try:
        value = float(response.headers.get("retry-after", ""))
    except ValueError:
        return None
    return value if value >= 0 else None
