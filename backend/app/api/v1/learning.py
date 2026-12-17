"""Vocabulary notebook, grammar coach and today's practice. Every route is scoped to the signed-in learner."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import CurrentUser, GrammarSvc, PracticeSvc, VerifiedUser, VocabularySvc
from app.schemas.learning import (
    AddWordRequest,
    CreateExerciseRequest,
    DueList,
    EditWordRequest,
    ExerciseScore,
    ExerciseSetOut,
    MistakeList,
    PatternList,
    Quiz,
    QuizAnswerRequest,
    QuizAnswerResult,
    ReviewRequest,
    SubmitExerciseRequest,
    Suggestion,
    SuggestRequest,
    TodayOut,
    WordList,
    WordOut,
)

vocabulary = APIRouter(prefix="/vocabulary", tags=["vocabulary"])
grammar = APIRouter(prefix="/grammar", tags=["grammar"])
practice = APIRouter(prefix="/practice", tags=["practice"])


# ---- vocabulary ----------------------------------------------------------------------------------
@vocabulary.get("/words", response_model=WordList)
async def list_words(
    user: CurrentUser,
    svc: VocabularySvc,
    status: Annotated[str | None, Query(pattern="^(new|learning|learned)$")] = None,
) -> WordList:
    return WordList.model_validate(await svc.list_items(user.id, status=status))


@vocabulary.post("/words", response_model=WordOut, status_code=201)
async def add_word(body: AddWordRequest, user: CurrentUser, svc: VocabularySvc) -> WordOut:
    return WordOut.model_validate(
        await svc.add(
            user.id, word=body.word, definition=body.definition, example=body.example, source=body.source
        )
    )


@vocabulary.patch("/words/{word_id}", response_model=WordOut)
async def edit_word(
    word_id: uuid.UUID, body: EditWordRequest, user: CurrentUser, svc: VocabularySvc
) -> WordOut:
    return WordOut.model_validate(
        await svc.update(user.id, word_id, definition=body.definition, example=body.example)
    )


@vocabulary.delete("/words/{word_id}", status_code=204)
async def delete_word(word_id: uuid.UUID, user: CurrentUser, svc: VocabularySvc) -> Response:
    await svc.delete(user.id, word_id)
    return Response(status_code=204)


@vocabulary.get("/review", response_model=DueList)
async def words_due(user: CurrentUser, svc: VocabularySvc) -> DueList:
    """Words due for review now, oldest first."""
    return DueList.model_validate(await svc.due(user.id))


@vocabulary.post("/words/{word_id}/review", response_model=WordOut)
async def review_word(
    word_id: uuid.UUID, body: ReviewRequest, user: CurrentUser, svc: VocabularySvc
) -> WordOut:
    """Record how well the learner remembered the word, from 0 (not at all) to 5 (perfectly)."""
    return WordOut.model_validate(await svc.review(user.id, word_id, body.quality))


@vocabulary.get("/quiz", response_model=Quiz)
async def quiz(user: CurrentUser, svc: VocabularySvc) -> Quiz:
    return Quiz.model_validate(await svc.quiz(user.id))


@vocabulary.post("/quiz/answer", response_model=QuizAnswerResult)
async def answer_quiz(body: QuizAnswerRequest, user: CurrentUser, svc: VocabularySvc) -> QuizAnswerResult:
    return QuizAnswerResult.model_validate(await svc.answer_quiz(user.id, body.item_id, body.chosen_id))


@vocabulary.post("/suggest", response_model=Suggestion)
async def suggest(body: SuggestRequest, user: VerifiedUser, svc: VocabularySvc) -> Suggestion:
    """An AI-written meaning and example for a word. Takes one AI text request."""
    return Suggestion.model_validate(await svc.suggest(user.id, body.word))


# ---- grammar -------------------------------------------------------------------------------------
@grammar.get("/patterns", response_model=PatternList)
async def patterns(user: CurrentUser, svc: GrammarSvc) -> PatternList:
    return PatternList.model_validate(await svc.patterns(user.id))


@grammar.get("/mistakes", response_model=MistakeList)
async def mistakes(user: CurrentUser, svc: GrammarSvc, category: str | None = None) -> MistakeList:
    return MistakeList.model_validate(await svc.mistakes(user.id, category))


@grammar.post("/exercises", response_model=ExerciseSetOut, status_code=201)
async def create_exercises(
    body: CreateExerciseRequest, user: VerifiedUser, svc: GrammarSvc
) -> ExerciseSetOut:
    """Five multiple-choice questions built from the learner's own mistakes. Takes one AI text request."""
    return ExerciseSetOut.model_validate(await svc.create_exercises(user.id, body.category))


@grammar.post("/exercises/{set_id}/submit", response_model=ExerciseScore)
async def submit_exercises(
    set_id: uuid.UUID, body: SubmitExerciseRequest, user: CurrentUser, svc: GrammarSvc
) -> ExerciseScore:
    return ExerciseScore.model_validate(await svc.submit(user.id, set_id, body.answers))


# ---- daily practice ------------------------------------------------------------------------------
@practice.get("/today", response_model=TodayOut)
async def today(user: CurrentUser, svc: PracticeSvc) -> TodayOut:
    """The streak and a short plan for today, each task with the fact that put it there."""
    return TodayOut.model_validate(await svc.today(user.id))
