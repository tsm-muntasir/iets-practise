"""Speech provider interfaces: STT, TTS and pronunciation assessment."""

from dataclasses import dataclass, field
from typing import Literal, Protocol

Locale = Literal["en-GB", "en-US"]


@dataclass(frozen=True)
class AudioInput:
    data: bytes
    mime_type: str
    duration_ms: int  # measured by the server, not supplied by the client


@dataclass(frozen=True)
class AudioOutput:
    data: bytes
    mime_type: str
    voice: str
    # Accent of the voice if it has been verified. None means "not verified" and the UI must
    # not label the audio as British or American.
    verified_accent: Locale | None = None


@dataclass(frozen=True)
class WordTiming:
    word: str
    start_ms: int
    end_ms: int
    confidence: float | None = None


@dataclass(frozen=True)
class Transcript:
    text: str
    words: tuple[WordTiming, ...]
    language: str
    provider: str
    model: str
    mean_confidence: float | None = None


@dataclass(frozen=True)
class STTCapabilities:
    word_timestamps: bool
    punctuation: bool
    streaming: bool
    language_id: bool


class SpeechToTextProvider(Protocol):
    name: str
    capabilities: STTCapabilities

    async def transcribe(self, audio: AudioInput, *, language_hint: Locale | None) -> Transcript: ...


class TextToSpeechProvider(Protocol):
    name: str

    async def synthesize(self, text: str, *, voice: str, locale: Locale) -> AudioOutput: ...


@dataclass(frozen=True)
class PronunciationCapabilities:
    """What the provider really supports for a locale. Declared from verified results."""

    level: Literal["phoneme", "word", "none"]
    prosody: bool = False
    unscripted: bool = False


@dataclass(frozen=True)
class PhonemeResult:
    phoneme: str
    accuracy: float  # 0-100


@dataclass(frozen=True)
class WordPronunciation:
    word: str
    accuracy: float  # 0-100
    error_type: str | None = None
    phonemes: tuple[PhonemeResult, ...] = ()


@dataclass(frozen=True)
class PronunciationResult:
    requested_accent: Locale
    assessed_locale: Locale  # what the provider actually assessed, may differ from requested
    capability_level: Literal["phoneme", "word", "none"]
    accuracy: float | None
    fluency: float | None
    completeness: float | None
    prosody: float | None
    words: tuple[WordPronunciation, ...] = field(default_factory=tuple)
    provider: str = ""


class PronunciationAssessmentProvider(Protocol):
    name: str

    def capabilities(self, locale: Locale) -> PronunciationCapabilities: ...

    async def assess(
        self, audio: AudioInput, *, reference_text: str | None, requested_accent: Locale
    ) -> PronunciationResult:
        """Assess with the best locale available for `requested_accent`.

        If only a different locale supports phoneme data, the implementation may return phoneme
        results from that locale, and must set `assessed_locale` accordingly. It must never
        report phoneme data as belonging to the requested accent when it does not.
        """
        ...
