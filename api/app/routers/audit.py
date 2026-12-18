from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.deps import (
    CurrentUser,
    get_current_user,
    get_visible_user_ids,
    require_active_user,
    require_permission,
)
from app.db import get_supabase
from app.schemas.domain import AuditLogResponse

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get(
    "",
    response_model=list[AuditLogResponse],
    dependencies=[Depends(require_permission("audit.view")), Depends(require_active_user)],
)
def list_audit_logs(
    entity: str | None = Query(default=None),
    entity_id: UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    user: CurrentUser = Depends(get_current_user),
) -> list[AuditLogResponse]:
    if not user.org_id:
        return []

    supabase = get_supabase()
    query = supabase.table("audit_log").select("*").eq("org_id", str(user.org_id))
    if entity:
        query = query.eq("entity_type", entity)
    if entity_id:
        query = query.eq("entity_id", str(entity_id))

    rows = query.execute().data or []
    rows = rows[:limit]
    visible_user_ids = get_visible_user_ids(user)

    if "decision.view_all" not in user.permissions:
        rows = [row for row in rows if row.get("actor_id") in visible_user_ids or row.get("actor_id") is None]

    return [AuditLogResponse(**row) for row in rows]
