"""Check that a quote really appears in a transcript. Pure Python.

The evaluator must cite the learner's own words. Models sometimes paraphrase or invent a quote, so each
quote is checked against the transcript before it is shown. The comparison ignores case, punctuation and
spacing, because speech recognition punctuation is not what the model sees or reproduces exactly.
"""

import re

_NON_WORD = re.compile(r"[^a-z0-9']+")


def normalise(text: str) -> str:
    # Curly apostrophes and dashes would otherwise make identical words look different.
    cleaned = (
        text.lower()
        .replace("\u2019", "'")
        .replace("\u2018", "'")
        .replace("\u2013", " ")
        .replace("\u2014", " ")
    )
    return _NON_WORD.sub(" ", cleaned).strip()


def quote_in_transcript(quote: str, transcript: str, *, min_words: int = 3) -> bool:
    """True if the whole quote, as a run of words, occurs in the transcript.

    Quotes shorter than `min_words` words are rejected: a single common word proves nothing.
    """
    q = normalise(quote)
    if len(q.split()) < min_words:
        return False
    # Pad with spaces so a quote matches whole words only ("he" must not match inside "the").
    return f" {q} " in f" {normalise(transcript)} "
