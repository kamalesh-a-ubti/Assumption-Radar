from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.deps import CurrentUser, get_current_user, require_active_user
from app.db import get_supabase
from app.schemas.domain import NotificationResponse

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get(
    "",
    response_model=list[NotificationResponse],
    dependencies=[Depends(require_active_user)],
)
def list_notifications(user: CurrentUser = Depends(get_current_user)) -> list[NotificationResponse]:
    rows = (
        get_supabase()
        .table("notifications")
        .select("*")
        .eq("user_id", str(user.user_id))
        .execute()
        .data
        or []
    )
    return [NotificationResponse(**row) for row in rows]


@router.patch(
    "/{notification_id}/read",
    response_model=NotificationResponse,
    dependencies=[Depends(require_active_user)],
)
def mark_notification_read(
    notification_id: UUID,
    user: CurrentUser = Depends(get_current_user),
) -> NotificationResponse:
    supabase = get_supabase()
    existing = (
        supabase.table("notifications")
        .select("*")
        .eq("id", str(notification_id))
        .eq("user_id", str(user.user_id))
        .maybe_single()
        .execute()
        .data
    )
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    updated = (
        supabase.table("notifications")
        .update({"read": True})
        .eq("id", str(notification_id))
        .eq("user_id", str(user.user_id))
        .execute()
        .data
    )
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    return NotificationResponse(**updated[0])
