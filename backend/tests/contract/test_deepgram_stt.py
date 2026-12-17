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
from app.speech.deepgram_stt import DeepgramSTT  # noqa: E402
from app.speech.interfaces import AudioInput  # noqa: E402

URL = "https://api.deepgram.com/v1/listen"
KEY = "dg-test-SECRET-key"
AUDIO = AudioInput(data=b"RIFFfake", mime_type="audio/wav", duration_ms=3000)

REPLY = {
    "results": {
        "channels": [
            {
                "alternatives": [
                    {
                        "transcript": "I like the market.",
                        "confidence": 0.93,
                        "words": [
                            {
                                "word": "i",
                                "punctuated_word": "I",
                                "start": 0.1,
                                "end": 0.3,
                                "confidence": 0.9,
                            },
                            {"word": "like", "start": 0.4, "end": 0.7, "confidence": 0.95},
                            {"word": "the", "start": 0.7, "end": 0.8, "confidence": 0.99},
                            {"word": "market", "punctuated_word": "market.", "start": 0.9, "end": 1.4},
                        ],
                    }
                ]
            }
        ]
    }
}


def make(http: httpx.AsyncClient) -> DeepgramSTT:
    return DeepgramSTT(api_key=KEY, model="model-x", http=http)


@respx.mock
async def test_a_reply_is_turned_into_a_transcript_with_millisecond_word_timings():
    route = respx.post(URL).respond(200, json=REPLY)
    async with httpx.AsyncClient() as http:
        result = await make(http).transcribe(AUDIO, language_hint="en-GB")
    assert result.text == "I like the market." and result.provider == "deepgram" and result.model == "model-x"
    assert result.mean_confidence == 0.93 and result.language == "en-GB"
    assert [(w.word, w.start_ms, w.end_ms) for w in result.words][:2] == [("I", 100, 300), ("like", 400, 700)]
    assert result.words[3].confidence is None  # missing confidence stays missing, it is not invented
    request = route.calls.last.request
    assert (
        request.headers["authorization"] == f"Token {KEY}" and request.headers["content-type"] == "audio/wav"
    )
    assert request.content == AUDIO.data
    assert request.url.params["model"] == "model-x" and request.url.params["language"] == "en-GB"


@respx.mock
async def test_silence_is_an_empty_transcript_and_not_an_error():
    respx.post(URL).respond(
        200,
        json={
            "results": {"channels": [{"alternatives": [{"transcript": "", "confidence": 0.0, "words": []}]}]}
        },
    )
    async with httpx.AsyncClient() as http:
        result = await make(http).transcribe(AUDIO, language_hint=None)
    assert result.text == "" and result.words == () and result.language == "en"


@respx.mock
@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, ProviderAuthError),
        (403, ProviderAuthError),
        (402, ProviderQuotaExhausted),
        (429, ProviderRateLimited),
        (500, ProviderUnavailable),
        (503, ProviderUnavailable),
        (400, ProviderBadRequest),
        (413, ProviderBadRequest),
    ],
)
async def test_http_statuses_become_normalised_errors_that_never_echo_the_vendor_body(status, error):
    respx.post(URL).respond(status, text=f"vendor says {KEY} is wrong")
    async with httpx.AsyncClient() as http:
        with pytest.raises(error) as caught:
            await make(http).transcribe(AUDIO, language_hint=None)
    assert KEY not in str(caught.value)


@respx.mock
async def test_network_problems_are_normalised():
    respx.post(URL).mock(side_effect=httpx.ReadTimeout("slow"))
    async with httpx.AsyncClient() as http:
        with pytest.raises(ProviderTimeout):
            await make(http).transcribe(AUDIO, language_hint=None)
    respx.post(URL).mock(side_effect=httpx.ConnectError("down"))
    async with httpx.AsyncClient() as http:
        with pytest.raises(ProviderUnavailable):
            await make(http).transcribe(AUDIO, language_hint=None)


@respx.mock
async def test_a_reply_in_an_unexpected_shape_is_an_error_and_not_an_empty_transcript():
    respx.post(URL).respond(200, json={"something": "else"})
    async with httpx.AsyncClient() as http:
        with pytest.raises(ProviderUnavailable):
            await make(http).transcribe(AUDIO, language_hint=None)
