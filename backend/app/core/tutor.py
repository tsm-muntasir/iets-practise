"""Rules of the AI speaking tutor that need no network and no database. Pure Python.

The model writes the tutor's words. Code decides which conversation modes exist, what the tutor sees of
the history, when old turns are folded into a summary, which corrections may be shown, and what a turn
costs. Anything the model returns is checked here before a learner sees it.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

from app.core.text_match import quote_in_transcript

FEEDBACK_MODES = ("instant", "natural")
LEVELS = ("A1", "A2", "B1", "B2", "C1", "C2")
DEFAULT_LEVEL = "B1"

# Limits that bound what one session can cost. Provisional, and not tested against real use.
MAX_USER_TURNS = 40
MAX_TEXT_CHARS = 1000
MAX_TOPIC_CHARS = 120
MIN_USER_TURNS_FOR_REPORT = 3
IDLE_MINUTES = 30
MIN_AUDIO_MS = 500
MAX_TURN_AUDIO_SECONDS = 120
MAX_CORRECTIONS_PER_TURN = 3

# What the tutor is shown of the conversation.
RECENT_MESSAGES = 12
SUMMARISE_WHEN_UNSUMMARISED_OVER = 16
KEEP_RECENT_AFTER_SUMMARY = 8


@dataclass(frozen=True)
class Mode:
    id: str
    label: str
    description: str  # shown to the learner
    instruction: str  # given to the model


MODES: tuple[Mode, ...] = (
    Mode(
        "casual",
        "Casual chat",
        "Relaxed conversation about your interests.",
        "Have a relaxed, friendly chat about the learner's interests and daily life.",
    ),
    Mode(
        "daily",
        "Daily life",
        "Shops, appointments, directions and phone calls.",
        "Role-play everyday situations such as shopping, booking an appointment, asking for directions or "
        "making a phone call. Play the other person.",
    ),
    Mode(
        "academic",
        "Academic",
        "Study, research and seminar-style discussion.",
        "Discuss academic topics such as study habits, research and presentations, in a seminar style.",
    ),
    Mode(
        "business",
        "Business",
        "Meetings, negotiation and workplace small talk.",
        "Practise workplace English: meetings, updates, negotiation and small talk with colleagues.",
    ),
    Mode(
        "job_interview",
        "Job interview",
        "Practise answering an interviewer's questions.",
        "Play an interviewer for a job the learner names. Ask one interview question at a time.",
    ),
    Mode(
        "ielts",
        "IELTS-style",
        "Questions in the style of the IELTS Speaking test, without a score.",
        "Ask questions in the style of IELTS Speaking Parts 1 and 3. This is practice talk, not a "
        "scored test, so do not give a band score.",
    ),
    Mode(
        "travel",
        "Travel",
        "Planning trips, airports, hotels and sightseeing.",
        "Practise travel situations: trips, airports, hotels and sightseeing. Play the other person.",
    ),
    Mode(
        "debate",
        "Debate",
        "Give and defend opinions politely.",
        "Debate a topic politely. Take the opposite view from the learner so they must explain and defend "
        "their opinion, and never be rude or dismissive.",
    ),
    Mode(
        "storytelling",
        "Storytelling",
        "Tell stories and describe experiences.",
        "Help the learner tell stories and describe experiences. Ask what happened next and why.",
    ),
)
MODE_IDS = tuple(m.id for m in MODES)
_MODE_BY_ID = {m.id: m for m in MODES}

LEVEL_GUIDANCE = {
    "A1": "Use very short, simple sentences and only common words. Ask yes/no or one-word questions.",
    "A2": "Use short, simple sentences and common words. Avoid idioms. Ask simple, concrete questions.",
    "B1": "Use clear everyday English with simple linking words. Avoid rare words and most idioms.",
    "B2": "Use natural English with some less common words and occasional idioms. Ask open questions.",
    "C1": "Use fluent, natural English including idioms and nuance. Ask questions that need long answers.",
    "C2": "Use fully natural, sophisticated English. Challenge the learner with abstract, subtle questions.",
}


def mode_instruction(mode_id: str) -> str:
    return _MODE_BY_ID[mode_id].instruction


def level_guidance(level: str | None) -> str:
    return LEVEL_GUIDANCE.get(level or DEFAULT_LEVEL, LEVEL_GUIDANCE[DEFAULT_LEVEL])


def effective_level(level: str | None) -> str:
    return level if level in LEVELS else DEFAULT_LEVEL


@dataclass(frozen=True)
class Msg:
    seq: int
    role: str  # "user" or "assistant"
    content: str


def recent_history(messages: Sequence[Msg], summarized_through: int) -> list[Msg]:
    """The messages the tutor is shown word for word: not yet summarised, and at most the last few."""
    unsummarised = [m for m in messages if m.seq > summarized_through]
    return unsummarised[-RECENT_MESSAGES:]


def render_history(messages: Sequence[Msg], summary: str | None) -> str:
    lines: list[str] = []
    if summary:
        lines.append(f"Summary of the earlier conversation: {summary}")
    for m in messages:
        lines.append(f"{'LEARNER' if m.role == 'user' else 'TUTOR'}: {m.content}")
    return "\n".join(lines) if lines else "(The conversation has just started.)"


def plan_summary(messages: Sequence[Msg], summarized_through: int) -> tuple[list[Msg], int] | None:
    """The old messages to fold into the summary, and the new `summarized_through`. None if not needed yet."""
    unsummarised = [m for m in messages if m.seq > summarized_through]
    if len(unsummarised) <= SUMMARISE_WHEN_UNSUMMARISED_OVER:
        return None
    old = unsummarised[:-KEEP_RECENT_AFTER_SUMMARY]
    return old, old[-1].seq


@dataclass(frozen=True)
class RawCorrection:
    said: str
    better: str
    explanation: str
    category: str = "other"


def usable_corrections(
    corrections: Sequence[RawCorrection], learner_text: str, feedback_mode: str
) -> tuple[list[RawCorrection], int]:
    """Corrections that may be shown, and how many were dropped.

    In natural mode nothing is shown during the conversation (the report comes at the end). A correction
    must quote what the learner really said and must change something.
    """
    if feedback_mode != "instant":
        return [], len(corrections)
    kept: list[RawCorrection] = []
    for c in corrections:
        changes = c.said.strip().lower().rstrip(".!?") != c.better.strip().lower().rstrip(".!?")
        if changes and quote_in_transcript(c.said, learner_text, min_words=1) and c not in kept:
            kept.append(c)
    kept = kept[:MAX_CORRECTIONS_PER_TURN]
    return kept, len(corrections) - len(kept)


def speaking_seconds_for(duration_ms: int) -> int:
    """Seconds charged against the daily speaking allowance for one spoken turn. At least one."""
    return max(1, math.ceil(duration_ms / 1000))


def should_report(user_turns: int) -> bool:
    return user_turns >= MIN_USER_TURNS_FOR_REPORT
