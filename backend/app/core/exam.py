"""IELTS Speaking exam state machine. Pure Python, no I/O, so every timing rule is testable.

The SERVER owns time. A test stores its phase and the instant that phase ends. Clients only display
a countdown. Nothing here trusts a client clock, a client-supplied duration, or a client-supplied
phase.

Phases
    part1          interview questions, one at a time
    part2_prep     cue card shown, 60 s to prepare (the learner may start early)
    part2_speaking up to 120 s to speak
    part3          discussion questions linked to the Part 2 topic
    processing     answers are being transcribed and evaluated
    completed | failed | abandoned   (terminal)

A turn is one question and its answer. A turn that is not answered by its deadline plus a small
grace window is recorded as skipped, and the test moves on. Deadlines are applied lazily whenever a
test is read or answered (`settle`), and by a periodic sweep for tests nobody is looking at.
"""

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import StrEnum


class Phase(StrEnum):
    CREATED = "created"
    PART1 = "part1"
    PART2_PREP = "part2_prep"
    PART2_SPEAKING = "part2_speaking"
    PART3 = "part3"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    ABANDONED = "abandoned"


TERMINAL = frozenset({Phase.COMPLETED, Phase.FAILED, Phase.ABANDONED})
IN_PROGRESS = frozenset({Phase.PART1, Phase.PART2_PREP, Phase.PART2_SPEAKING, Phase.PART3})


@dataclass(frozen=True)
class ExamConfig:
    part1_questions: int = 8
    part3_questions: int = 5
    part1_answer_seconds: int = 60
    part3_answer_seconds: int = 90
    part2_prep_seconds: int = 60
    part2_speak_seconds: int = 120
    # Network and upload time. Audio that finishes recording by the deadline may arrive a little later.
    grace_seconds: int = 15
    # A learner doing nothing for this long has gone. The test is abandoned, not scored as silence.
    idle_abandon_minutes: int = 10

    def answer_seconds(self, part: int) -> int:
        return {1: self.part1_answer_seconds, 3: self.part3_answer_seconds}[part]


class TurnStatus(StrEnum):
    ASKED = "asked"  # waiting for the learner
    ANSWERED = "answered"  # audio accepted
    SKIPPED = "skipped"  # deadline passed with no audio


@dataclass(frozen=True)
class Turn:
    seq: int
    part: int  # 1, 2 or 3
    status: TurnStatus
    asked_at: datetime
    # Last moment audio for this turn is accepted (deadline plus grace).
    accept_until: datetime


@dataclass(frozen=True)
class ExamState:
    phase: Phase
    phase_started_at: datetime | None
    # When the learner's time for this phase ends. Used for the countdown.
    phase_deadline_at: datetime | None
    last_activity_at: datetime
    part1_done: int = 0
    part3_done: int = 0
    current_turn: Turn | None = None
    events: tuple[str, ...] = field(default_factory=tuple)


class ExamError(Exception):
    """A request the exam rules do not allow. `code` is stable for the API."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _secs(n: int) -> timedelta:
    return timedelta(seconds=n)


def _turn(seq: int, part: int, now: datetime, limit: int, cfg: ExamConfig) -> Turn:
    return Turn(seq, part, TurnStatus.ASKED, now, now + _secs(limit + cfg.grace_seconds))


def start(now: datetime, cfg: ExamConfig) -> ExamState:
    """First question of Part 1 is asked straight away."""
    return ExamState(
        phase=Phase.PART1,
        phase_started_at=now,
        phase_deadline_at=now + _secs(cfg.part1_answer_seconds),
        last_activity_at=now,
        current_turn=_turn(1, 1, now, cfg.part1_answer_seconds, cfg),
        events=("started",),
    )


def _after_answer_or_skip(state: ExamState, now: datetime, cfg: ExamConfig, status: TurnStatus) -> ExamState:
    """The current turn is finished (answered or skipped). Ask the next question or change phase."""
    turn = state.current_turn
    assert turn is not None
    event = "answered" if status is TurnStatus.ANSWERED else "skipped"
    seq = turn.seq + 1
    # Only something the learner did counts as activity. A deadline passing by itself does not, or a
    # learner who walked away would never be seen as idle.
    active = now if status is TurnStatus.ANSWERED else state.last_activity_at

    if turn.part == 1:
        done = state.part1_done + 1
        if done < cfg.part1_questions:
            return replace(
                state,
                part1_done=done,
                last_activity_at=active,
                phase_started_at=now,
                phase_deadline_at=now + _secs(cfg.part1_answer_seconds),
                current_turn=_turn(seq, 1, now, cfg.part1_answer_seconds, cfg),
                events=(event, "next_question"),
            )
        # Part 1 finished: show the cue card and start the preparation clock.
        return replace(
            state,
            phase=Phase.PART2_PREP,
            part1_done=done,
            last_activity_at=active,
            phase_started_at=now,
            phase_deadline_at=now + _secs(cfg.part2_prep_seconds),
            current_turn=None,
            events=(event, "part2_prep"),
        )

    if turn.part == 2:
        return replace(
            state,
            phase=Phase.PART3,
            last_activity_at=active,
            phase_started_at=now,
            phase_deadline_at=now + _secs(cfg.part3_answer_seconds),
            current_turn=_turn(seq, 3, now, cfg.part3_answer_seconds, cfg),
            events=(event, "part3"),
        )

    done = state.part3_done + 1
    if done < cfg.part3_questions:
        return replace(
            state,
            part3_done=done,
            last_activity_at=active,
            phase_started_at=now,
            phase_deadline_at=now + _secs(cfg.part3_answer_seconds),
            current_turn=_turn(seq, 3, now, cfg.part3_answer_seconds, cfg),
            events=(event, "next_question"),
        )
    return replace(
        state,
        phase=Phase.PROCESSING,
        part3_done=done,
        last_activity_at=active,
        phase_started_at=now,
        phase_deadline_at=None,
        current_turn=None,
        events=(event, "processing"),
    )


def begin_speaking(state: ExamState, now: datetime, cfg: ExamConfig, *, by_learner: bool = True) -> ExamState:
    """End preparation (early, or because the clock ran out) and start the Part 2 speaking turn.

    Preparation may be ended early, but only after it has started. The speaking clock starts now.
    """
    if state.phase is not Phase.PART2_PREP:
        raise ExamError("wrong_phase", "You can only start speaking after the preparation time begins.")
    seq = state.part1_done + 1
    return replace(
        state,
        phase=Phase.PART2_SPEAKING,
        last_activity_at=now if by_learner else state.last_activity_at,
        phase_started_at=now,
        phase_deadline_at=now + _secs(cfg.part2_speak_seconds),
        current_turn=_turn(seq, 2, now, cfg.part2_speak_seconds, cfg),
        events=("part2_speaking",),
    )


def answer(state: ExamState, turn_seq: int, now: datetime, cfg: ExamConfig) -> ExamState:
    """Audio for `turn_seq` has arrived. Valid only for the current turn, and only before its accept time."""
    turn = state.current_turn
    if state.phase in TERMINAL or state.phase is Phase.PROCESSING:
        raise ExamError("test_finished", "This test is no longer taking answers.")
    if turn is None or state.phase not in (Phase.PART1, Phase.PART2_SPEAKING, Phase.PART3):
        raise ExamError("no_open_question", "There is no question waiting for an answer.")
    if turn_seq != turn.seq:
        raise ExamError("wrong_turn", "That question is not the current one.")
    if turn.status is not TurnStatus.ASKED:
        raise ExamError("already_answered", "That question already has an answer.")
    if now > turn.accept_until:
        raise ExamError("too_late", "Time for that question has run out.")
    return _after_answer_or_skip(state, now, cfg, TurnStatus.ANSWERED)


@dataclass(frozen=True)
class Step:
    """One automatic transition. `finished` is the turn that ended in this step, if any."""

    state: ExamState
    finished: Turn | None = None
    finished_status: TurnStatus | None = None


def settle_steps(state: ExamState, now: datetime, cfg: ExamConfig) -> list[Step]:
    """Every deadline that has passed, as the ordered transitions that follow from it.

    A long gap can cross several deadlines (a learner who closed the tab skips many questions), and each
    skipped question must be recorded, so the steps are returned and not only the final state.
    """
    steps: list[Step] = []
    for _ in range(64):  # a bound, not an expected count: a whole test has about 15 steps
        if state.phase in TERMINAL or state.phase is Phase.PROCESSING or state.phase is Phase.CREATED:
            break
        turn = state.current_turn
        if now - state.last_activity_at > timedelta(minutes=cfg.idle_abandon_minutes):
            state = replace(
                state, phase=Phase.ABANDONED, phase_deadline_at=None, current_turn=None, events=("abandoned",)
            )
            open_turn = turn if turn is not None and turn.status is TurnStatus.ASKED else None
            steps.append(Step(state, open_turn, TurnStatus.SKIPPED if open_turn else None))
            break
        if state.phase is Phase.PART2_PREP:
            if state.phase_deadline_at is not None and now >= state.phase_deadline_at:
                # Preparation ended on its own, so the speaking clock starts when it ended.
                state = begin_speaking(state, state.phase_deadline_at, cfg, by_learner=False)
                steps.append(Step(state))
                continue
            break
        if turn is not None and turn.status is TurnStatus.ASKED and now > turn.accept_until:
            state = _after_answer_or_skip(state, turn.accept_until, cfg, TurnStatus.SKIPPED)
            steps.append(Step(state, turn, TurnStatus.SKIPPED))
            continue
        break
    return steps


def settle(state: ExamState, now: datetime, cfg: ExamConfig) -> ExamState:
    """Apply every deadline that has passed, and return the state as it should be right now.

    Safe to call at any time and any number of times. This is what makes the timer server-authoritative:
    a client that goes silent, closes the tab or edits its clock still gets the test moved on.
    """
    steps = settle_steps(state, now, cfg)
    return steps[-1].state if steps else state


def abandon(state: ExamState, now: datetime) -> Step:
    """The learner leaves the test. There is no score, and the allowance is not given back."""
    if state.phase in TERMINAL or state.phase is Phase.PROCESSING:
        raise ExamError("test_finished", "This test has already finished.")
    turn = state.current_turn
    open_turn = turn if turn is not None and turn.status is TurnStatus.ASKED else None
    ended = replace(
        state,
        phase=Phase.ABANDONED,
        phase_started_at=now,
        phase_deadline_at=None,
        current_turn=None,
        events=("abandoned",),
    )
    return Step(ended, open_turn, TurnStatus.SKIPPED if open_turn else None)


def seconds_left(state: ExamState, now: datetime) -> int | None:
    """Whole seconds until this phase's time ends, never negative. None if there is no clock."""
    if state.phase_deadline_at is None:
        return None
    return max(0, int((state.phase_deadline_at - now).total_seconds()))


def progress(state: ExamState, cfg: ExamConfig) -> dict[str, int]:
    """Counts only. Never the text of questions the learner has not reached."""
    return {
        "part1_total": cfg.part1_questions,
        "part1_done": state.part1_done,
        "part3_total": cfg.part3_questions,
        "part3_done": state.part3_done,
    }
