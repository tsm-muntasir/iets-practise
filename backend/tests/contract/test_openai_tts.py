import json

import pytest

pytest.importorskip("httpx")
pytest.importorskip("respx")

import httpx  # noqa: E402
import respx  # noqa: E402

from app.core.provider_errors import (  # noqa: E402
    ProviderAuthError,
    ProviderBadRequest,
    ProviderQuotaExhausted,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
)
from app.speech.openai_tts import OpenAITTS  # noqa: E402

URL = "https://api.openai.com/v1/audio/speech"
KEY = "sk-test-SECRET-key"


def make(http: httpx.AsyncClient) -> OpenAITTS:
    return OpenAITTS(api_key=KEY, model="tts-model", default_voice="default-voice", http=http)


@respx.mock
async def test_the_reply_body_is_the_audio_and_the_request_names_model_voice_and_format():
    route = respx.post(URL).respond(200, content=b"ID3audio-bytes")
    async with httpx.AsyncClient() as http:
        out = await make(http).synthesize("  Hello there.  ", voice="nova-ish", locale="en-GB")
    assert out.data == b"ID3audio-bytes" and out.mime_type == "audio/mpeg" and out.voice == "nova-ish"
    request = route.calls.last.request
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert json.loads(request.content) == {
        "model": "tts-model",
        "input": "Hello there.",
        "voice": "nova-ish",
        "response_format": "mp3",
    }


@respx.mock
async def test_the_accent_of_the_voice_is_never_claimed():
    respx.post(URL).respond(200, content=b"x")
    async with httpx.AsyncClient() as http:
        out = await make(http).synthesize("Hi", voice="", locale="en-GB")
    assert out.verified_accent is None and out.voice == "default-voice"


@respx.mock
async def test_nothing_to_say_is_refused_without_calling_the_vendor():
    route = respx.post(URL).respond(200, content=b"x")
    async with httpx.AsyncClient() as http:
        with pytest.raises(ProviderBadRequest):
            await make(http).synthesize("   ", voice="v", locale="en-US")
    assert not route.called


@respx.mock
@pytest.mark.parametrize(
    ("status", "body", "error"),
    [
        (401, {}, ProviderAuthError),
        (403, {}, ProviderAuthError),
        (429, {"error": {"code": "insufficient_quota"}}, ProviderQuotaExhausted),
        (429, {"error": {"code": "rate_limit_exceeded"}}, ProviderRateLimited),
        (500, {}, ProviderUnavailable),
        (503, {}, ProviderUnavailable),
        (400, {}, ProviderBadRequest),
    ],
)
async def test_statuses_become_normalised_errors_without_vendor_text(status, body, error):
    respx.post(URL).respond(status, json={**body, "message": f"vendor says {KEY}"})
    async with httpx.AsyncClient() as http:
        with pytest.raises(error) as caught:
            await make(http).synthesize("Hello", voice="v", locale="en-GB")
    assert KEY not in str(caught.value)


@respx.mock
async def test_network_problems_and_an_empty_body_are_normalised():
    respx.post(URL).mock(side_effect=httpx.ReadTimeout("slow"))
    async with httpx.AsyncClient() as http:
        with pytest.raises(ProviderTimeout):
            await make(http).synthesize("Hello", voice="v", locale="en-GB")
    respx.post(URL).respond(200, content=b"")
    async with httpx.AsyncClient() as http:
        with pytest.raises(ProviderUnavailable):
            await make(http).synthesize("Hello", voice="v", locale="en-GB")
