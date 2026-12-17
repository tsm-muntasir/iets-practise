"""IELTS Speaking mock test. Every route is scoped to the signed-in learner."""

import uuid

from fastapi import APIRouter, Request, Response

from app.api.deps import CurrentUser, ExamSvc, State, VerifiedUser
from app.core.errors import AppError
from app.schemas.exam import (
    ExamStatus,
    MockTestListResponse,
    MockTestSummary,
    MockTestView,
    NotesRequest,
    ReportResponse,
    StartTestRequest,
)
from app.services.exam_service import MIN_AUDIO_MS

router = APIRouter(prefix="/ielts", tags=["ielts"])


async def _read_capped(request: Request, limit: int) -> bytes:
    """Read the request body, refusing early once it passes `limit` bytes."""
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > limit:
        raise AppError("The recording is too large.", code="audio_too_large", status_code=413)
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > limit:
            raise AppError("The recording is too large.", code="audio_too_large", status_code=413)
        chunks.append(chunk)
    return b"".join(chunks)


@router.get("/status", response_model=ExamStatus)
async def status(_: CurrentUser, exam: ExamSvc) -> ExamStatus:
    """Whether the mock test can be started, and which part of the set-up is missing if not."""
    missing = exam.missing_pieces()
    return ExamStatus(available=not missing, missing=missing, minimum_audio_ms=MIN_AUDIO_MS)


@router.post("/tests", response_model=MockTestView, status_code=201)
async def start_test(body: StartTestRequest, user: VerifiedUser, exam: ExamSvc) -> MockTestView:
    """Start a mock test. Takes one mock test from the allowance, and gives it back if the report fails."""
    return MockTestView.model_validate(await exam.start_test(user.id, body.module, body.accent))


@router.get("/tests", response_model=MockTestListResponse)
async def list_tests(user: CurrentUser, exam: ExamSvc) -> MockTestListResponse:
    return MockTestListResponse(
        tests=[MockTestSummary.model_validate(t) for t in await exam.list_tests(user.id)]
    )


@router.get("/tests/{test_id}", response_model=MockTestView)
async def get_test(test_id: uuid.UUID, user: CurrentUser, exam: ExamSvc) -> MockTestView:
    return MockTestView.model_validate(await exam.get_view(user.id, test_id))


@router.patch("/tests/{test_id}/notes", response_model=MockTestView)
async def save_notes(
    test_id: uuid.UUID, body: NotesRequest, user: CurrentUser, exam: ExamSvc
) -> MockTestView:
    return MockTestView.model_validate(await exam.save_notes(user.id, test_id, body.notes))


@router.post("/tests/{test_id}/speaking/start", response_model=MockTestView)
async def begin_speaking(test_id: uuid.UUID, user: CurrentUser, exam: ExamSvc) -> MockTestView:
    """End the preparation time early and start the Part 2 speaking clock."""
    return MockTestView.model_validate(await exam.begin_speaking(user.id, test_id))


@router.put("/tests/{test_id}/turns/{seq}/audio", response_model=MockTestView)
async def submit_answer(
    test_id: uuid.UUID, seq: int, request: Request, user: VerifiedUser, exam: ExamSvc, state: State
) -> MockTestView:
    """Send the recording for the current question as the raw request body, with its audio Content-Type."""
    data = await _read_capped(request, state.settings.max_audio_bytes)
    view = await exam.submit_answer(user.id, test_id, seq, data, request.headers.get("content-type"))
    return MockTestView.model_validate(view)


@router.post("/tests/{test_id}/leave", response_model=MockTestView)
async def leave_test(test_id: uuid.UUID, user: CurrentUser, exam: ExamSvc) -> MockTestView:
    """Stop the test. There is no score, and the allowance is not given back."""
    return MockTestView.model_validate(await exam.leave(user.id, test_id))


@router.get("/tests/{test_id}/report", response_model=ReportResponse)
async def get_report(test_id: uuid.UUID, user: CurrentUser, exam: ExamSvc) -> ReportResponse:
    return ReportResponse.model_validate(await exam.get_report(user.id, test_id))


@router.get("/tests/{test_id}/turns/{seq}/audio")
async def get_audio(test_id: uuid.UUID, seq: int, user: CurrentUser, exam: ExamSvc) -> Response:
    """The learner's own recording of one answer. Never served to anyone else."""
    data, mime = await exam.read_audio(user.id, test_id, seq)
    return Response(
        content=data,
        media_type=mime,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.delete("/tests/{test_id}/turns/{seq}/audio", status_code=204)
async def delete_audio(test_id: uuid.UUID, seq: int, user: CurrentUser, exam: ExamSvc) -> Response:
    """Delete the audio of one answer. The transcript and the report stay."""
    await exam.delete_audio(user.id, test_id, seq)
    return Response(status_code=204)
