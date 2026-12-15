import logging

from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app.api.deps import State

router = APIRouter(prefix="/health", tags=["health"])
log = logging.getLogger(__name__)


@router.get("/live")
async def live() -> dict[str, str]:
    """Process is up. Does not touch dependencies."""
    return {"status": "ok"}


@router.get("/ready")
async def ready(response: Response, state: State) -> dict[str, object]:
    """Dependencies are reachable. Used by Compose and uptime monitoring."""
    checks: dict[str, str] = {}
    try:
        async with state.session_factory() as session:
            await session.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        log.exception("readiness: database check failed")
        checks["database"] = "error"
    try:
        await state.kv.set("health:probe", "1", 5)
        await state.kv.pop("health:probe")
        checks["redis"] = "ok"
    except Exception:
        log.exception("readiness: redis check failed")
        checks["redis"] = "error"
    healthy = all(v == "ok" for v in checks.values())
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "ok" if healthy else "degraded", "checks": checks}
