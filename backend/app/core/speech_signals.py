"""Measured signals from a transcript. Pure Python.

These are MEASUREMENTS, not scores. They are given to the evaluator as facts, so that fluency and
vocabulary judgements rest on something countable instead of only on how a transcript reads.

Limits worth knowing:
  - Pauses and speaking rate need word timestamps. Without them those fields are None, never estimated.
  - Speech recognition often drops fillers ("um") and silently fixes repetitions, so filler and
    repetition counts are lower bounds.
  - The syntax measures are heuristics (sentence length, subordinating words). They do not parse grammar.
  - None of this measures pronunciation.
"""

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

SHORT_PAUSE_MS = 500
LONG_PAUSE_MS = 1500
LOW_CONFIDENCE = 0.6
MATTR_WINDOW = 50

FILLERS = frozenset({"um", "uh", "er", "erm", "ah", "hmm", "mm", "uhm", "eh"})
_STOPWORD_TEXT = """
a an the and or but so if of to in on at by for with from as is are was were be been being am do does did
have has had i you he she it we they me him her us them my your his its our their this that these those
not no yes very just really also then than there here what when where who how why which can could will
would should may might must about into over up down out off too more most much many some any
"""
_SUBORDINATOR_TEXT = """
because although though while whereas since unless until whenever wherever whether if which who whom
whose that when where after before once
"""
STOPWORDS = frozenset(_STOPWORD_TEXT.split())
SUBORDINATORS = frozenset(_SUBORDINATOR_TEXT.split())
_WORD = re.compile(r"[a-zA-Z]+(?:'[a-zA-Z]+)?")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class TimedWord:
    word: str
    start_ms: int
    end_ms: int
    confidence: float | None = None


def tokenize(text: str) -> list[str]:
    return [m.group(0).lower() for m in _WORD.finditer(text)]


def _round(value: float, places: int = 2) -> float:
    return round(value, places)


def fluency_signals(words: Sequence[TimedWord]) -> dict[str, float | int | None]:
    """Speaking rate, pauses, fillers, repetition and confidence from timed words."""
    empty: dict[str, float | int | None] = {
        "word_count": 0,
        "speaking_span_seconds": None,
        "words_per_minute": None,
        "pause_count": None,
        "long_pause_count": None,
        "mean_pause_seconds": None,
        "max_pause_seconds": None,
        "pause_ratio": None,
        "mean_words_between_pauses": None,
        "filler_count": 0,
        "fillers_per_100_words": None,
        "immediate_repetitions": 0,
        "mean_confidence": None,
        "low_confidence_fraction": None,
    }
    spoken = [w for w in words if w.word.strip()]
    if not spoken:
        return empty

    ordered = sorted(spoken, key=lambda w: (w.start_ms, w.end_ms))
    tokens = [t for w in ordered for t in tokenize(w.word)]
    count = len(tokens)
    out = dict(empty)
    out["word_count"] = count

    fillers = sum(1 for t in tokens if t in FILLERS)
    out["filler_count"] = fillers
    out["fillers_per_100_words"] = _round(100 * fillers / count) if count else None
    out["immediate_repetitions"] = sum(
        1 for a, b in zip(tokens, tokens[1:], strict=False) if a == b and a not in FILLERS
    )

    confidences = [w.confidence for w in ordered if w.confidence is not None]
    if confidences:
        out["mean_confidence"] = _round(sum(confidences) / len(confidences), 3)
        out["low_confidence_fraction"] = _round(
            sum(1 for c in confidences if c < LOW_CONFIDENCE) / len(confidences), 3
        )

    span_ms = ordered[-1].end_ms - ordered[0].start_ms
    if span_ms <= 0:
        return out  # all words at one instant: timestamps are unusable, so no timing measures
    out["speaking_span_seconds"] = _round(span_ms / 1000)
    out["words_per_minute"] = _round(count / (span_ms / 60000), 1)

    # A gap is silence between the end of one word and the start of the next. Overlap counts as no gap.
    gaps = [max(0, b.start_ms - a.end_ms) for a, b in zip(ordered, ordered[1:], strict=False)]
    pauses = [g for g in gaps if g >= SHORT_PAUSE_MS]
    out["pause_count"] = len(pauses)
    out["long_pause_count"] = sum(1 for g in pauses if g >= LONG_PAUSE_MS)
    out["mean_pause_seconds"] = _round(sum(pauses) / len(pauses) / 1000) if pauses else 0.0
    out["max_pause_seconds"] = _round(max(pauses) / 1000) if pauses else 0.0
    out["pause_ratio"] = _round(sum(pauses) / span_ms, 3)
    out["mean_words_between_pauses"] = _round(count / (len(pauses) + 1), 1)
    return out


def lexical_signals(text: str) -> dict[str, float | int | bool | list[str] | None]:
    """Vocabulary variety that is not distorted by how long the answer is."""
    tokens = tokenize(text)
    n = len(tokens)
    content = [t for t in tokens if t not in STOPWORDS and t not in FILLERS and len(t) > 2]
    repeated = [w for w, c in Counter(content).most_common(8) if c >= 3]
    result: dict[str, float | int | bool | list[str] | None] = {
        "token_count": n,
        "unique_words": len(set(tokens)),
        "mattr": None,
        "mattr_reliable": False,
        "most_repeated_content_words": repeated,
    }
    if n == 0:
        return result
    if n < MATTR_WINDOW:
        result["mattr"] = _round(
            len(set(tokens)) / n, 3
        )  # plain type-token ratio, and it falls as answers get longer
        return result
    # Moving-average type-token ratio: the mean variety of every 50-word window, comparable across lengths.
    windows = [len(set(tokens[i : i + MATTR_WINDOW])) / MATTR_WINDOW for i in range(n - MATTR_WINDOW + 1)]
    result["mattr"] = _round(sum(windows) / len(windows), 3)
    result["mattr_reliable"] = True
    return result


def syntax_signals(text: str) -> dict[str, float | int | None]:
    """Sentence length and subordination as a rough indicator of structural range. Heuristic only."""
    sentences = [s.strip() for s in _SENTENCE_END.split(text.strip()) if s.strip()]
    lengths = [len(tokenize(s)) for s in sentences]
    lengths = [n for n in lengths if n > 0]
    if not lengths:
        return {
            "sentence_count": 0,
            "mean_sentence_words": None,
            "max_sentence_words": None,
            "share_sentences_15_plus_words": None,
            "subordinators_per_sentence": None,
        }
    tokens = tokenize(text)
    subordinators = sum(1 for t in tokens if t in SUBORDINATORS)
    return {
        "sentence_count": len(lengths),
        "mean_sentence_words": _round(sum(lengths) / len(lengths), 1),
        "max_sentence_words": max(lengths),
        "share_sentences_15_plus_words": _round(sum(1 for n in lengths if n >= 15) / len(lengths), 2),
        "subordinators_per_sentence": _round(subordinators / len(lengths), 2),
    }
