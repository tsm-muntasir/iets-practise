import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.services.vocabulary_service import MAX_WORD_CHARS

CategoryId = Literal[
    "subject_verb_agreement",
    "tense",
    "article",
    "preposition",
    "sentence_structure",
    "word_order",
    "verb_form",
    "complex_sentence",
    "other",
]


# ---- vocabulary ----------------------------------------------------------------------------------
class AddWordRequest(BaseModel):
    word: str = Field(min_length=1, max_length=MAX_WORD_CHARS)
    definition: str | None = Field(default=None, max_length=400)
    example: str | None = Field(default=None, max_length=300)
    source: Literal["manual", "ai", "tutor", "mock_test"] = "manual"


class EditWordRequest(BaseModel):
    definition: str | None = Field(default=None, max_length=400)
    example: str | None = Field(default=None, max_length=300)


class WordOut(BaseModel):
    id: str
    word: str
    definition: str | None
    example: str | None
    source: str
    status: str
    interval_days: int
    repetitions: int
    lapses: int
    due_at: datetime
    last_reviewed_at: datetime | None
    created_at: datetime


class WordList(BaseModel):
    items: list[WordOut]
    due: int
    counts: dict[str, int]


class DueList(BaseModel):
    items: list[WordOut]
    total_due: int


class ReviewRequest(BaseModel):
    quality: int = Field(ge=0, le=5)


class SuggestRequest(BaseModel):
    word: str = Field(min_length=1, max_length=MAX_WORD_CHARS)


class Suggestion(BaseModel):
    word: str
    definition: str
    example: str
    ai_generated: bool


class QuizOption(BaseModel):
    id: str
    text: str


class QuizQuestion(BaseModel):
    item_id: str
    word: str
    options: list[QuizOption]


class Quiz(BaseModel):
    questions: list[QuizQuestion]


class QuizAnswerRequest(BaseModel):
    item_id: uuid.UUID
    chosen_id: uuid.UUID


class QuizAnswerResult(BaseModel):
    correct: bool
    correct_definition: str | None


# ---- grammar -------------------------------------------------------------------------------------
class ExampleOut(BaseModel):
    said: str
    better: str
    explanation: str


class PatternOut(BaseModel):
    category: str
    label: str
    count: int
    repeated: bool
    last_seen: datetime
    examples: list[ExampleOut]


class PatternList(BaseModel):
    total: int
    patterns: list[PatternOut]


class MistakeOut(BaseModel):
    category: str
    label: str
    said: str
    better: str
    explanation: str
    source: str
    created_at: datetime


class MistakeList(BaseModel):
    mistakes: list[MistakeOut]


class CreateExerciseRequest(BaseModel):
    category: CategoryId


class ExerciseQuestion(BaseModel):
    sentence: str
    options: list[str]


class ExerciseSetOut(BaseModel):
    id: str
    category: str
    label: str
    completed: bool
    items: list[ExerciseQuestion]
    ai_generated: bool


class SubmitExerciseRequest(BaseModel):
    answers: list[int] = Field(min_length=1, max_length=20)


class ExerciseResult(BaseModel):
    sentence: str
    options: list[str]
    chosen: int
    correct_index: int
    correct: bool
    explanation: str


class ExerciseScore(BaseModel):
    id: str
    score: int
    total: int
    results: list[ExerciseResult]


# ---- daily practice ------------------------------------------------------------------------------
class StreakOut(BaseModel):
    current: int
    longest: int
    active_today: bool
    days_this_week: int


class TaskOut(BaseModel):
    kind: str
    title: str
    reason: str
    minutes: int
    path: str
    done: bool
    suggested_mode: str | None


class TodayOut(BaseModel):
    date: date
    timezone: str
    streak: StreakOut
    tasks: list[TaskOut]
    minutes_left: int
    minutes_are_estimates: bool
