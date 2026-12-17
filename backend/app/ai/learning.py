"""Prompts for the vocabulary builder and the grammar coach.

What the learner typed (a word) and what they said (their mistakes) is untrusted and fenced as data. The
definitions and exercises are written by the model and are shown with an "AI-generated" label, because
they have not been checked by a person. Exercises are validated in code: the blank must be there, the
options must differ, and exactly one answer must be marked.
"""

import uuid
from collections.abc import Sequence

from pydantic import BaseModel, Field, field_validator, model_validator

from app.ai.gateway import AIGateway
from app.ai.library import REGISTRY
from app.ai.prompts import PromptSpec
from app.core.grammar import CATEGORY_LABELS
from app.core.quota import Feature
from app.core.tutor import level_guidance

BLANK = "____"
EXERCISES_PER_SET = 5
OPTIONS_PER_ITEM = 3


class WordEntry(BaseModel):
    is_english_word: bool
    definition: str = Field(max_length=300)
    example: str = Field(max_length=300)


class ExerciseItem(BaseModel):
    sentence: str = Field(min_length=8, max_length=300)
    options: list[str] = Field(min_length=OPTIONS_PER_ITEM, max_length=OPTIONS_PER_ITEM)
    correct_index: int = Field(ge=0, le=OPTIONS_PER_ITEM - 1)
    explanation: str = Field(min_length=5, max_length=300)

    @field_validator("sentence")
    @classmethod
    def _has_one_blank(cls, value: str) -> str:
        if value.count(BLANK) != 1:
            raise ValueError(f"the sentence must contain exactly one blank written as {BLANK}")
        return value

    @model_validator(mode="after")
    def _options_differ(self) -> "ExerciseItem":
        cleaned = [o.strip().lower() for o in self.options]
        if len(set(cleaned)) != len(cleaned) or any(not o for o in cleaned):
            raise ValueError("the options must be different and not empty")
        return self


class ExerciseSet(BaseModel):
    items: list[ExerciseItem] = Field(min_length=EXERCISES_PER_SET, max_length=EXERCISES_PER_SET)


DEFINE = REGISTRY.register(
    PromptSpec(
        id="vocab.define",
        version=1,
        system=(
            "You write short dictionary entries for English learners. Use only common words in the "
            "definition, at the learner's level. Give one natural example sentence that uses the word. If "
            "the text is not a real English word or phrase, set is_english_word to false and leave the "
            "other fields empty."
        ),
        user="""Learner level: {level}. {level_guidance}
The word or phrase:
{word}

Write the entry.""",
        output_model=WordEntry,
        tier="fast",
        max_tokens=300,
        untrusted=frozenset({"word"}),
        max_chars=200,
    )
)

EXERCISES = REGISTRY.register(
    PromptSpec(
        id="grammar.exercises",
        version=1,
        system=(
            "You write short multiple-choice grammar exercises for an English learner, based on mistakes "
            "they really made. Each exercise is one sentence with a single blank written as ____ and "
            "exactly three options, one of them correct. The wrong options should be the kind of mistake "
            "the learner makes. Use new sentences, not the learner's own, on everyday topics at the "
            "learner's level. Give a short explanation of why the right option is right."
        ),
        user="""Kind of mistake to practise: {category}
Learner level: {level}. {level_guidance}
Examples of this learner's mistakes, each as "said -> better":
{examples}

Write exactly five exercises.""",
        output_model=ExerciseSet,
        tier="fast",
        max_tokens=1500,
        untrusted=frozenset({"examples"}),
        max_chars=6000,
    )
)


async def define_word(
    gateway: AIGateway, *, user_id: uuid.UUID, level: str, word: str, source_id: str
) -> WordEntry:
    result = await gateway.run(
        DEFINE,
        {"level": level, "level_guidance": level_guidance(level), "word": word},
        feature="vocab_define",
        user_id=user_id,
        charge=Feature.AI_TEXT_REQUESTS,
        source_id=source_id,
    )
    value = result.value
    assert isinstance(value, WordEntry)
    return value


async def make_exercises(
    gateway: AIGateway,
    *,
    user_id: uuid.UUID,
    category: str,
    level: str,
    examples: Sequence[tuple[str, str]],
    source_id: str,
) -> ExerciseSet:
    lines = "\n".join(f"{said} -> {better}" for said, better in examples)
    result = await gateway.run(
        EXERCISES,
        {
            "category": CATEGORY_LABELS[category],
            "level": level,
            "level_guidance": level_guidance(level),
            "examples": lines,
        },
        feature="grammar_exercises",
        user_id=user_id,
        charge=Feature.AI_TEXT_REQUESTS,
        source_id=source_id,
    )
    value = result.value
    assert isinstance(value, ExerciseSet)
    return value
