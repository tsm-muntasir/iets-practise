"""Admin endpoints. Every route is guarded at the router level by a database-backed permission.

Phase 1 ships only two read-only routes. They are real (they read real data), and they let
the RBAC tests prove that ordinary users and anonymous callers are refused. The rest of the
admin API is built in Phase 9.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import Db, State, require_permission
from app.core.provider_status import evaluate_all
from app.repositories.users import UserRepository
from app.schemas.common import Page
from app.schemas.users import AdminUserOut

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get(
    "/users",
    response_model=Page[AdminUserOut],
    dependencies=[Depends(require_permission("admin:users:read"))],
)
async def list_users(
    db: Db,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: Annotated[str | None, Query(pattern="^(active|suspended|pending_deletion)$")] = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[AdminUserOut]:
    rows, total = await UserRepository(db).search(
        q=q.strip() if q else None, status=status, limit=page_size, offset=(page - 1) * page_size
    )
    items = [
        AdminUserOut(
            id=u.id,
            email=u.email,
            full_name=p.full_name if p else None,
            status=u.status,
            email_verified=u.email_verified_at is not None,
            last_login_at=u.last_login_at,
            created_at=u.created_at,
        )
        for u, p in rows
    ]
    return Page[AdminUserOut](items=items, total=total, page=page, page_size=page_size)


@router.get("/system/providers", dependencies=[Depends(require_permission("admin:system:read"))])
async def provider_status(state: State) -> dict[str, list[dict[str, object]]]:
    statuses = evaluate_all(state.settings.provider_settings(), state.settings.app_env)
    return {"providers": [s.public_dict() for s in statuses.values()]}
