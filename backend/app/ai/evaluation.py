"""IELTS Speaking evaluation: the report schema, the prompt, and the checks that run on the reply.

What the model does: judges fluency and coherence, vocabulary, and grammar, from the transcript and the
measured signals, and writes feedback. What it does not do: score pronunciation (that needs acoustic
analysis, see docs/ARCHITECTURE.md section 7), or decide the overall band (code does).

Every quote the model cites is checked against what the learner actually said. Quotes that were not said
are dropped, and a criterion left with too little verified evidence causes one retry. A second failure
rejects the evaluation. Nothing unverified is shown to the learner.

The band descriptions in the prompt are short paraphrases written for this product, not the official
IELTS descriptors, and they have not been calibrated against human raters.
"""

import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.ai.gateway import AIGateway
from app.ai.library import REGISTRY
from app.ai.prompts import PromptSpec
from app.core.evaluation_rules import (
    MIN_EVIDENCE_PER_CRITERION,
    PRONUNCIATION_NOT_ASSESSED,
    RUBRIC_VERSION,
    SCORING_METHOD,
    ReportWarning,
    verify_quotes,
)
from app.core.scoring_labels import SCORE_LABEL
from app.core.text_match import quote_in_transcript

CRITERION_FIELDS = ("fluency_coherence", "lexical_resource", "grammar_range_accuracy")


class Evidence(BaseModel):
    quote: str = Field(min_length=3, max_length=300)
    comment: str = Field(min_length=3, max_length=300)


class CriterionAssessment(BaseModel):
    band: float = Field(ge=0, le=9)
    summary: str = Field(min_length=10, max_length=600)
    evidence: list[Evidence] = Field(min_length=MIN_EVIDENCE_PER_CRITERION, max_length=6)
    confidence: Literal["low", "medium", "high"]

    @field_validator("band")
    @classmethod
    def _half_band(cls, value: float) -> float:
        if (value * 2) != int(value * 2):
            raise ValueError("a band must be a whole or half number such as 6 or 6.5")
        return value


class LanguageIssue(BaseModel):
    said: str = Field(min_length=2, max_length=300)
    better: str = Field(min_length=2, max_length=300)
    explanation: str = Field(min_length=5, max_length=300)


class GrammarIssue(LanguageIssue):
    category: Literal[
        "subject_verb_agreement",
        "tense",
        "article",
        "preposition",
        "sentence_structure",
        "word_order",
        "verb_form",
        "complex_sentence",
        "other",
    ] = "other"


class Priority(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    why: str = Field(min_length=5, max_length=300)
    how_to_practise: str = Field(min_length=5, max_length=300)


class EvaluationReport(BaseModel):
    fluency_coherence: CriterionAssessment
    lexical_resource: CriterionAssessment
    grammar_range_accuracy: CriterionAssessment
    grammar_issues: list[GrammarIssue] = Field(max_length=8)
    vocabulary_issues: list[LanguageIssue] = Field(max_length=8)
    strengths: list[str] = Field(min_length=1, max_length=5)
    weaknesses: list[str] = Field(min_length=1, max_length=5)
    priorities: list[Priority] = Field(min_length=3, max_length=3)
    model_answer: str = Field(min_length=20, max_length=1800)
    practice_assignment: str = Field(min_length=10, max_length=600)

    @field_validator("strengths", "weaknesses")
    @classmethod
    def _short_items(cls, items: list[str]) -> list[str]:
        for item in items:
            if not 3 <= len(item) <= 240:
                raise ValueError("each item must be between 3 and 240 characters")
        return items


SYSTEM = """You are an experienced IELTS Speaking examiner writing practice feedback for a learner.
You judge only what the transcript shows. The transcript comes from speech recognition, so ignore spelling,
punctuation and capitalisation, and do not penalise a word that is probably a recognition error.

Score three criteria in half-band steps from 0 to 9. Do NOT score pronunciation and do not comment on
accent, because you cannot hear the audio.

Fluency and coherence. Around band 5: keeps going but with frequent hesitation, repetition or self-correction,
and ideas are simple and loosely linked. Around band 6: willing to speak at length, with some loss of flow
and uneven linking. Around band 7: speaks at length without much effort, hesitation is mostly about ideas
and not words, and a range of linking is used flexibly. Around band 8: fluent, hesitation is rare and
natural, and ideas are well developed and relevant.

Lexical resource. Around band 5: manages familiar topics with limited vocabulary, often repeating words, and
struggles when paraphrasing. Around band 6: enough vocabulary to discuss topics, with some imprecise or
wrong word choices. Around band 7: flexible vocabulary, some less common and idiomatic items used with
awareness of style and collocation, with occasional slips. Around band 8: wide, precise vocabulary used
naturally, with only rare inappropriate choices.

Grammatical range and accuracy. Around band 5: basic sentences are mostly right, complex structures are
attempted with frequent errors that can cause difficulty. Around band 6: a mix of simple and complex
structures, with errors that rarely block meaning. Around band 7: a range of complex structures with
reasonable flexibility, frequent error-free sentences, and some persisting errors. Around band 8: a wide range
of structures used flexibly, most sentences error-free, and only occasional unsystematic mistakes.

Rules.
1. Every piece of evidence must be a quote copied word for word from the learner's own answers, at least
   three words long. Never quote the examiner's questions. Never invent or tidy up a quote.
2. Give at least two quotes for each criterion, each with a short comment saying what it shows.
3. Use the measured signals as facts. If a signal is null it was not measured, so do not guess it. Speech
   recognition often drops fillers and repairs repetition, so filler and repetition counts are minimums.
4. Grammar and vocabulary issues must quote what the learner actually said, with a corrected version.
   Each grammar issue also names its `category`.
5. Be specific and kind. Name exactly three priorities, most useful first, each with a way to practise.
6. The model answer is an example Part 2 answer on the cue card topic, at a level one band above the
   learner's, in natural spoken English. It is a guide to structure and vocabulary, not a script.
7. If the evidence is thin, say so in the summary and set confidence to low."""

USER = """Measured signals for this test (trusted, computed by the application):
{signals}

The test transcript, in order. Lines starting with EXAMINER are the questions. Lines starting with LEARNER
are the answers to assess.
{transcript}

{retry_note}Write the evaluation now."""

SPEC = REGISTRY.register(
    PromptSpec(
        id="ielts.speaking_evaluation",
        version=2,
        system=SYSTEM,
        user=USER,
        output_model=EvaluationReport,
        tier="quality",
        max_tokens=4000,
        untrusted=frozenset({"transcript"}),
        max_chars=40_000,
        dev_example=None,  # a canned report would carry invented quotes and bands, so there is none
    )
)
PROMPT_VERSION = f"{SPEC.id}@v{SPEC.version}"


class EvaluationRejected(Exception):
    """The model's reply could not be made trustworthy. `code` is stored on the test."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class TurnText:
    seq: int
    part: int
    question: str
    answer: str


def render_transcript(turns: Sequence[TurnText]) -> str:
    lines: list[str] = []
    current_part = 0
    for t in turns:
        if t.part != current_part:
            lines.append(f"--- Part {t.part} ---")
            current_part = t.part
        lines.append(f"EXAMINER: {t.question}")
        lines.append(f"LEARNER: {t.answer.strip() or '(no answer)'}")
    return "\n".join(lines)


def learner_text(turns: Sequence[TurnText]) -> str:
    return "\n".join(t.answer for t in turns)


@dataclass(frozen=True)
class CheckedReport:
    report: EvaluationReport
    quotes_dropped: int
    insufficient: dict[str, list[str]]  # criterion -> quotes that were not found


def check_report(report: EvaluationReport, learner: str) -> CheckedReport:
    """Drop every quote the learner did not say.

    `insufficient` names the criteria left with too little verified evidence.
    """
    dropped = 0
    insufficient: dict[str, list[str]] = {}
    updates: dict[str, Any] = {}
    for name in CRITERION_FIELDS:
        assessment: CriterionAssessment = getattr(report, name)
        found, missing = verify_quotes([e.quote for e in assessment.evidence], learner)
        dropped += len(missing)
        kept = [e for e in assessment.evidence if e.quote in found]
        if len(kept) < MIN_EVIDENCE_PER_CRITERION:
            insufficient[name] = missing
        # model_copy skips validation on purpose: fewer items than the schema minimum is the point here.
        updates[name] = assessment.model_copy(update={"evidence": kept})
    for name in ("grammar_issues", "vocabulary_issues"):
        issues: list[LanguageIssue] = getattr(report, name)
        kept_issues = [i for i in issues if quote_in_transcript(i.said, learner, min_words=1)]
        dropped += len(issues) - len(kept_issues)
        updates[name] = kept_issues
    return CheckedReport(report.model_copy(update=updates), dropped, insufficient)


@dataclass(frozen=True)
class Evaluated:
    report: EvaluationReport
    quotes_dropped: int
    provider: str
    model: str
    is_dev_fallback: bool
    attempts: int


def _retry_note(insufficient: dict[str, list[str]]) -> str:
    parts = []
    for criterion, quotes in insufficient.items():
        shown = "; ".join(f'"{q[:80]}"'.replace("\n", " ") for q in quotes[:3]) or "none were usable"
        parts.append(f"{criterion}: not found in the learner's answers: {shown}")
    return (
        "Your previous reply cited quotes that the learner did not say. Fix this. "
        "Copy each quote exactly from a LEARNER line, with at least three words.\n"
        + "\n".join(parts)
        + "\n\n"
    )


async def evaluate(
    gateway: AIGateway,
    *,
    user_id: uuid.UUID,
    test_id: str,
    turns: Sequence[TurnText],
    signals: dict[str, Any],
) -> Evaluated:
    """Run the evaluation, verify the quotes, retry once if the evidence did not check out."""
    transcript = render_transcript(turns)
    learner = learner_text(turns)
    signals_json = json.dumps(signals, ensure_ascii=False, sort_keys=True)
    note = ""
    calls = 0
    for attempt in (1, 2):
        result = await gateway.run(
            SPEC,
            {"signals": signals_json, "transcript": transcript, "retry_note": note},
            feature="ielts_evaluation",
            user_id=user_id,
            source_id=f"{test_id}:{attempt}",
        )
        calls += result.attempts
        assert isinstance(result.value, EvaluationReport)
        checked = check_report(result.value, learner)
        if not checked.insufficient:
            return Evaluated(
                checked.report,
                checked.quotes_dropped,
                result.provider,
                result.model,
                result.is_dev_fallback,
                calls,
            )
        note = _retry_note(checked.insufficient)
    raise EvaluationRejected(
        "evidence_unverifiable",
        "The evaluation could not be backed by what the learner said, so no score was produced.",
    )


def build_report_json(
    evaluated: Evaluated,
    *,
    overall: tuple[float | None, str],
    warnings: Sequence[ReportWarning],
) -> dict[str, Any]:
    """The stored and returned report. Pronunciation is present and explicitly not assessed."""
    r = evaluated.report
    criteria: dict[str, Any] = {}
    for name in CRITERION_FIELDS:
        a: CriterionAssessment = getattr(r, name)
        criteria[name] = {
            "status": "assessed",
            "band": a.band,
            "summary": a.summary,
            "confidence": a.confidence,
            "evidence": [e.model_dump() for e in a.evidence],
        }
    criteria["pronunciation"] = dict(PRONUNCIATION_NOT_ASSESSED)
    band, basis = overall
    return {
        "score_label": SCORE_LABEL,
        "rubric_version": RUBRIC_VERSION,
        "scoring_method": SCORING_METHOD,
        "overall": {"band": band, "basis": basis},
        "criteria": criteria,
        "grammar_issues": [i.model_dump() for i in r.grammar_issues],
        "vocabulary_issues": [i.model_dump() for i in r.vocabulary_issues],
        "strengths": list(r.strengths),
        "weaknesses": list(r.weaknesses),
        "priorities": [p.model_dump() for p in r.priorities],
        "model_answer": r.model_answer,
        "practice_assignment": r.practice_assignment,
        "warnings": [w.as_dict() for w in warnings],
        "quotes_dropped": evaluated.quotes_dropped,
    }
