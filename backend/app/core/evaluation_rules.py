"""Rules around an evaluation that are not the language model's job. Pure Python.

The model judges language. Code decides whether there is enough speech to judge, checks that the
evidence the model cites really was said, assembles the overall band from the criteria that were
assessed, and says plainly where the result is less reliable.

The thresholds are provisional engineering choices. They have not been calibrated against human raters
(docs/CALIBRATION.md), and the report says so.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from app.core.scoring_labels import overall_band
from app.core.speech_signals import TimedWord
from app.core.text_match import quote_in_transcript

RUBRIC_VERSION = "speakmaster-speaking-rubric-v1"
SCORING_METHOD = "llm_rubric_v1+signals_v1"  # no pronunciation scoring: see PRONUNCIATION_NOT_ASSESSED
CRITERIA_ORDER = ("fluency_coherence", "lexical_resource", "grammar_range_accuracy", "pronunciation")

# Below this there is too little speech for any band to mean something.
MIN_TOTAL_WORDS = 100
MIN_ANSWERED_TURNS = 3
# Below this there is enough to score but the estimate rests on little evidence.
SHORT_SAMPLE_WORDS = 250
LOW_MEAN_CONFIDENCE = 0.75
LOW_CONFIDENCE_SHARE = 0.20
MIN_EVIDENCE_PER_CRITERION = 2

PRONUNCIATION_NOT_ASSESSED = {
    "status": "not_assessed",
    "band": None,
    "reason": (
        "Pronunciation needs acoustic analysis of the audio, and that is not switched on yet. "
        "The overall estimate uses the other three criteria."
    ),
}


def combine_timed_words(per_turn: Sequence[Sequence[TimedWord]]) -> list[TimedWord]:
    """Join the words of several answers into one timeline.

    Each answer's clock starts at zero, and the gap between two answers is the examiner talking, not the
    learner pausing. So each answer is placed directly after the previous one, which keeps cross-answer
    silence out of the pause measures.
    """
    combined: list[TimedWord] = []
    offset = 0
    for words in per_turn:
        if not words:
            continue
        first = min(w.start_ms for w in words)
        last = max(w.end_ms for w in words)
        for w in words:
            combined.append(
                TimedWord(w.word, w.start_ms - first + offset, w.end_ms - first + offset, w.confidence)
            )
        offset += last - first
    return combined


def insufficient_speech(total_words: int, answered_turns: int) -> str | None:
    """A reason code when there is too little speech to evaluate, otherwise None."""
    if answered_turns < MIN_ANSWERED_TURNS:
        return "too_few_answers"
    if total_words < MIN_TOTAL_WORDS:
        return "too_little_speech"
    return None


def verify_quotes(quotes: Sequence[str], learner_text: str) -> tuple[list[str], list[str]]:
    """Split quotes into (found, not_found). A quote counts only if the learner said it."""
    found: list[str] = []
    missing: list[str] = []
    for quote in quotes:
        (found if quote_in_transcript(quote, learner_text) else missing).append(quote)
    return found, missing


@dataclass(frozen=True)
class ReportWarning:
    code: str
    message: str

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message}


def reliability_warnings(
    *,
    mean_confidence: float | None,
    low_confidence_fraction: float | None,
    has_word_timings: bool,
    answered_turns: int,
    total_turns: int,
    total_words: int,
) -> list[ReportWarning]:
    out: list[ReportWarning] = []
    if (mean_confidence is not None and mean_confidence < LOW_MEAN_CONFIDENCE) or (
        low_confidence_fraction is not None and low_confidence_fraction > LOW_CONFIDENCE_SHARE
    ):
        out.append(
            ReportWarning(
                "low_transcript_confidence",
                "The speech recogniser was unsure about many of your words. Errors it made can lower "
                "the language scores, so treat them with extra care.",
            )
        )
    if not has_word_timings:
        out.append(
            ReportWarning(
                "no_word_timings",
                "Word timings were not available, so pauses and speaking rate were not measured.",
            )
        )
    if answered_turns < total_turns:
        out.append(
            ReportWarning(
                "unanswered_questions",
                f"You answered {answered_turns} of {total_turns} questions. "
                "The estimate is based on what you said.",
            )
        )
    if total_words < SHORT_SAMPLE_WORDS:
        out.append(
            ReportWarning(
                "short_sample",
                "This was a short speaking sample, so the estimate rests on little evidence.",
            )
        )
    out.append(
        ReportWarning(
            "pronunciation_not_assessed",
            str(PRONUNCIATION_NOT_ASSESSED["reason"]),
        )
    )
    out.append(
        ReportWarning(
            "not_calibrated",
            "These bands have not yet been checked against ratings by qualified IELTS examiners.",
        )
    )
    return out


def assemble_overall(bands: dict[str, float | None]) -> tuple[float | None, str]:
    """Overall band from the criteria that were assessed, and which of the four it rests on."""
    return overall_band([bands.get(c) for c in CRITERIA_ORDER])
