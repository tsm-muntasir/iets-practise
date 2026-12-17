"""A scriptable LLM provider for tests. Each call pops the next item: text to return, or an exception to raise."""

from app.ai.interfaces import LLMRequest, RawCompletion, Usage


class FakeLLM:
    def __init__(
        self,
        *script: str | Exception,
        name: str = "fake",
        model: str = "fake-model",
        usage: Usage | None = None,
    ):
        self.name = name
        self.model = model
        self._script = list(script)
        self._usage = usage or Usage(10, 5)
        self.requests: list[LLMRequest] = []

    async def generate(self, request: LLMRequest) -> RawCompletion:
        self.requests.append(request)
        if not self._script:
            raise AssertionError("FakeLLM was called more times than scripted")
        item = self._script.pop(0)
        if isinstance(item, Exception):
            raise item
        return RawCompletion(
            text=item,
            usage=self._usage,
            provider=self.name,
            model=self.model,
            latency_ms=7,
            finish_reason="stop",
        )

    def script(self, *items: str | Exception) -> "FakeLLM":
        self._script = list(items)
        return self

    @property
    def calls(self) -> int:
        return len(self.requests)


# ---- speech and time ---------------------------------------------------------------------------
import io  # noqa: E402
import struct  # noqa: E402
import wave  # noqa: E402
from datetime import UTC, datetime, timedelta  # noqa: E402

from app.speech.interfaces import (  # noqa: E402
    AudioInput,
    AudioOutput,
    Locale,
    STTCapabilities,
    Transcript,
    WordTiming,
)

DEFAULT_ANSWER = (
    "I usually go to the market on Saturdays because it is cheaper and the people are friendly there "
    "and I like to talk with them about the food"
)


class FakeSTT:
    """Returns a scripted transcript for each call. Each item is the text, or an exception to raise."""

    name = "fake-stt"
    capabilities = STTCapabilities(word_timestamps=True, punctuation=True, streaming=False, language_id=False)

    def __init__(self, *script: str | Exception, default: str | Exception = DEFAULT_ANSWER) -> None:
        self._script = list(script)
        self.default = default
        self.calls: list[AudioInput] = []
        self.hints: list[Locale | None] = []

    async def transcribe(self, audio: AudioInput, *, language_hint: Locale | None) -> Transcript:
        self.calls.append(audio)
        self.hints.append(language_hint)
        item = self._script.pop(0) if self._script else self.default
        if isinstance(item, Exception):
            raise item
        words = tuple(WordTiming(w, i * 400, i * 400 + 300, 0.95) for i, w in enumerate(item.split()))
        return Transcript(
            text=item,
            words=words,
            language=language_hint or "en",
            provider=self.name,
            model="fake-stt-model",
            mean_confidence=0.95,
        )


class FakeClock:
    """A clock tests can move. Starts at the real time, so database defaults and tokens stay consistent."""

    def __init__(self) -> None:
        self.now = datetime.now(UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


def make_wav(seconds: float = 3.0, rate: int = 8000) -> bytes:
    """A real PCM WAV file of silence plus a quiet tone, so the server's own duration check has bytes to read."""
    frames = int(seconds * rate)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", 800 if (i // 20) % 2 else -800) for i in range(frames)))
    return buffer.getvalue()


class FakeTTS:
    """Returns fixed audio bytes, or raises. Records what it was asked to say."""

    name = "fake-tts"

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[tuple[str, str, str]] = []

    async def synthesize(self, text: str, *, voice: str, locale: Locale) -> AudioOutput:
        self.calls.append((text, voice, locale))
        if self.error is not None:
            raise self.error
        return AudioOutput(data=b"ID3fake-speech", mime_type="audio/mpeg", voice=voice or "default")
