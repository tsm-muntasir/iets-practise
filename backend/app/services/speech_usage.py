"""Usage rows for speech providers, so speech is visible next to language-model calls.

Cost is left unknown (NULL): the price table covers tokens only, and no speech price has been entered.
A row is written in its own session, so a failure in the caller's transaction cannot erase the record that a
paid call happened. Bookkeeping never breaks the learner's request.
"""

import logging
import uuid
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.logging import request_id_var
from app.models.ai_ops import AiUsageLog

log = logging.getLogger(__name__)


async def log_speech_usage(
    factory: async_sessionmaker[AsyncSession],
    *,
    capability: Literal["stt", "tts"],
    feature: str,
    provider: str,
    model: str | None,
    user_id: uuid.UUID | None,
    audio_seconds: int | None = None,
    characters: int | None = None,
    latency_ms: int = 0,
    error_code: str | None = None,
) -> None:
    try:
        async with factory() as db:
            db.add(
                AiUsageLog(
                    user_id=user_id,
                    feature=feature,
                    capability=capability,
                    provider=provider,
                    model=model,
                    audio_seconds=audio_seconds,
                    characters=characters,
                    latency_ms=latency_ms,
                    status="ok" if error_code is None else "error",
                    error_code=error_code[:60] if error_code else None,
                    request_id=request_id_var.get(),
                )
            )
            await db.commit()
    except Exception:
        log.exception("could not write a speech usage row", extra={"feature": feature})
