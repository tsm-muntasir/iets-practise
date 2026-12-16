import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai_ops import SystemSetting


class SettingsRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get(self, key: str) -> dict[str, Any] | None:
        row = await self.db.get(SystemSetting, key)
        return row.value if row else None

    async def put(self, key: str, value: dict[str, Any], updated_by: uuid.UUID | None) -> None:
        row = await self.db.get(SystemSetting, key)
        if row is None:
            self.db.add(SystemSetting(key=key, value=value, updated_by=updated_by))
        else:
            row.value = value
            row.updated_by = updated_by
