"""What a background job needs, built from settings and closed afterwards."""

from dataclasses import dataclass

import httpx
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.ai.factory import build_llm
from app.ai.gateway import AIGateway
from app.core.config import Settings, get_settings
from app.core.db import create_engine, create_session_factory
from app.speech.factory import build_stt
from app.speech.interfaces import SpeechToTextProvider
from app.storage.factory import build_storage
from app.storage.interfaces import ObjectStorage


@dataclass
class JobContext:
    settings: Settings
    engine: AsyncEngine
    factory: async_sessionmaker[AsyncSession]
    http: httpx.AsyncClient
    gateway: AIGateway
    stt: SpeechToTextProvider | None
    storage: ObjectStorage | None

    async def close(self) -> None:
        await self.http.aclose()
        await self.engine.dispose()


def build_context() -> JobContext:
    settings = get_settings()
    engine = create_engine(settings.database_url)
    factory = create_session_factory(engine)
    http = httpx.AsyncClient()
    return JobContext(
        settings=settings,
        engine=engine,
        factory=factory,
        http=http,
        gateway=AIGateway(session_factory=factory, llm=build_llm(settings, http)),
        stt=build_stt(settings, http),
        storage=build_storage(settings),
    )
