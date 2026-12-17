"""AI speaking tutor. Every route is scoped to the signed-in learner."""

import uuid

from fastapi import APIRouter, Request, Response

from app.api.deps import CurrentUser, State, TutorSvc, VerifiedUser
from app.api.v1.ielts import _read_capped
from app.core.tutor import MAX_TEXT_CHARS, MAX_USER_TURNS, MODES
from app.schemas.tutor import (
    ModeOut,
    ModesResponse,
    StartTutorRequest,
    TextTurnRequest,
    TurnResponse,
    TutorReportResponse,
    TutorSessionList,
    TutorSessionView,
    TutorStatus,
)

router = APIRouter(prefix="/tutor", tags=["tutor"])


@router.get("/status", response_model=TutorStatus)
async def status(_: CurrentUser, tutor: TutorSvc) -> TutorStatus:
    """What works now: typing needs the AI model, speaking needs speech recognition, listening a voice."""
    return TutorStatus(**tutor.capabilities(), max_turns=MAX_USER_TURNS, max_text_chars=MAX_TEXT_CHARS)


@router.get("/modes", response_model=ModesResponse)
async def modes(_: CurrentUser) -> ModesResponse:
    return ModesResponse(modes=[ModeOut(id=m.id, label=m.label, description=m.description) for m in MODES])


@router.post("/sessions", response_model=TutorSessionView, status_code=201)
async def start_session(body: StartTutorRequest, user: VerifiedUser, tutor: TutorSvc) -> TutorSessionView:
    view = await tutor.start_session(
        user.id,
        mode=body.mode,
        topic=body.topic,
        feedback_mode=body.feedback_mode,
        level=body.level,
        accent=body.accent,
    )
    return TutorSessionView.model_validate(view)


@router.get("/sessions", response_model=TutorSessionList)
async def list_sessions(user: CurrentUser, tutor: TutorSvc) -> TutorSessionList:
    return TutorSessionList(
        sessions=[TutorSessionView.model_validate(s) for s in await tutor.list_sessions(user.id)]
    )


@router.get("/sessions/{session_id}", response_model=TutorSessionView)
async def get_session(session_id: uuid.UUID, user: CurrentUser, tutor: TutorSvc) -> TutorSessionView:
    return TutorSessionView.model_validate(await tutor.get_session(user.id, session_id))


@router.delete("/sessions/{session_id}", status_code=204)
async def delete_session(session_id: uuid.UUID, user: CurrentUser, tutor: TutorSvc) -> Response:
    """Delete the whole conversation: messages, transcripts and feedback."""
    await tutor.delete_session(user.id, session_id)
    return Response(status_code=204)


@router.post("/sessions/{session_id}/turns/text", response_model=TurnResponse)
async def send_text(
    session_id: uuid.UUID, body: TextTurnRequest, user: VerifiedUser, tutor: TutorSvc
) -> TurnResponse:
    return TurnResponse.model_validate(await tutor.send_text(user.id, session_id, body.text))


@router.put("/sessions/{session_id}/turns/audio", response_model=TurnResponse)
async def send_audio(
    session_id: uuid.UUID, request: Request, user: VerifiedUser, tutor: TutorSvc, state: State
) -> TurnResponse:
    """Send what the learner said as the raw request body, with its audio `Content-Type`."""
    data = await _read_capped(request, state.settings.max_audio_bytes)
    view = await tutor.send_audio(user.id, session_id, data, request.headers.get("content-type"))
    return TurnResponse.model_validate(view)


@router.post("/sessions/{session_id}/end", response_model=TutorSessionView)
async def end_session(session_id: uuid.UUID, user: CurrentUser, tutor: TutorSvc) -> TutorSessionView:
    """End the conversation. After a few turns, written feedback is prepared in the background."""
    return TutorSessionView.model_validate(await tutor.end_session(user.id, session_id))


@router.get("/sessions/{session_id}/report", response_model=TutorReportResponse)
async def get_report(session_id: uuid.UUID, user: CurrentUser, tutor: TutorSvc) -> TutorReportResponse:
    return TutorReportResponse.model_validate(await tutor.get_report(user.id, session_id))


@router.get("/sessions/{session_id}/messages/{seq}/speech")
async def get_speech(session_id: uuid.UUID, seq: int, user: CurrentUser, tutor: TutorSvc) -> Response:
    """The tutor's reply read aloud. The voice is not labelled British or American."""
    data, mime = await tutor.speech(user.id, session_id, seq)
    return Response(
        content=data,
        media_type=mime,
        headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"},
    )
