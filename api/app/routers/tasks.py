from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.deps import (
    CurrentUser,
    get_current_user,
    get_visible_user_ids,
    require_active_user,
    require_permission,
)
from app.db import get_supabase
from app.schemas.domain import TaskCreateRequest, TaskResponse, TaskUpdateRequest
from app.services.audit import write_audit_log

router = APIRouter(prefix="/tasks", tags=["tasks"])


def _must_belong_to_org(user: CurrentUser) -> UUID:
    if not user.org_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your account is not associated with an organization",
        )
    return user.org_id


def _validate_org_scoped_reference(table: str, obj_id: str, org_id: str, error_message: str) -> None:
    supabase = get_supabase()
    row = (
        supabase.table(table)
        .select("id")
        .eq("id", obj_id)
        .eq("org_id", org_id)
        .maybe_single()
        .execute()
        .data
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error_message)


@router.get(
    "",
    response_model=list[TaskResponse],
    dependencies=[Depends(require_active_user)],
)
def list_tasks(
    scope: str = Query(default="mine"),
    user: CurrentUser = Depends(get_current_user),
) -> list[TaskResponse]:
    if scope not in {"mine", "team"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid scope")
    org_id = _must_belong_to_org(user)
    supabase = get_supabase()
    query = supabase.table("tasks").select("*").eq("org_id", str(org_id))

    if scope == "mine":
        rows = query.eq("assignee_id", str(user.user_id)).execute().data or []
        return [TaskResponse(**row) for row in rows]

    if "task.view_team" not in user.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing required permission: task.view_team")
    visible_ids = get_visible_user_ids(user)
    rows = query.execute().data or []
    filtered = [row for row in rows if row.get("assignee_id") in visible_ids]
    return [TaskResponse(**row) for row in filtered]


@router.post(
    "",
    response_model=TaskResponse,
    dependencies=[Depends(require_permission("task.assign")), Depends(require_active_user)],
)
def create_task(
    payload: TaskCreateRequest,
    user: CurrentUser = Depends(get_current_user),
) -> TaskResponse:
    org_id = _must_belong_to_org(user)
    visible_ids = get_visible_user_ids(user)
    assignee_id = str(payload.assignee_id)

    if user.role_name != "admin":
        if assignee_id == str(user.user_id):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Tasks must be assigned down hierarchy")
        if assignee_id not in visible_ids:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Assignee is outside your hierarchy")

    _validate_org_scoped_reference(
        table="profiles",
        obj_id=assignee_id,
        org_id=str(org_id),
        error_message="Assignee does not belong to your organization",
    )
    if payload.related_assumption_id:
        _validate_org_scoped_reference(
            table="assumptions",
            obj_id=str(payload.related_assumption_id),
            org_id=str(org_id),
            error_message="Assumption does not belong to your organization",
        )
    if payload.related_decision_id:
        _validate_org_scoped_reference(
            table="decisions",
            obj_id=str(payload.related_decision_id),
            org_id=str(org_id),
            error_message="Decision does not belong to your organization",
        )

    supabase = get_supabase()
    created = (
        supabase.table("tasks")
        .insert(
            {
                "org_id": str(org_id),
                "title": payload.title,
                "description": payload.description,
                "type": payload.type,
                "assignee_id": assignee_id,
                "assigned_by": str(user.user_id),
                "related_assumption_id": str(payload.related_assumption_id) if payload.related_assumption_id else None,
                "related_decision_id": str(payload.related_decision_id) if payload.related_decision_id else None,
                "priority": payload.priority,
                "due_on": payload.due_on.isoformat() if payload.due_on else None,
            }
        )
        .execute()
        .data
    )
    if not created:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Task creation failed")
    task = created[0]
    supabase.table("notifications").insert(
        {
            "user_id": assignee_id,
            "title": payload.title,
            "body": payload.description or "A new task was assigned to you.",
            "link": "/tasks",
        }
    ).execute()
    write_audit_log(
        supabase,
        org_id=org_id,
        actor_id=user.user_id,
        action="task.created",
        entity_type="task",
        entity_id=UUID(task["id"]),
        metadata={"assignee_id": assignee_id, "type": payload.type},
    )
    return TaskResponse(**task)


@router.patch(
    "/{task_id}",
    response_model=TaskResponse,
    dependencies=[Depends(require_active_user)],
)
def update_task(
    task_id: UUID,
    payload: TaskUpdateRequest,
    user: CurrentUser = Depends(get_current_user),
) -> TaskResponse:
    org_id = _must_belong_to_org(user)
    supabase = get_supabase()
    task = (
        supabase.table("tasks")
        .select("*")
        .eq("id", str(task_id))
        .eq("org_id", str(org_id))
        .maybe_single()
        .execute()
        .data
    )
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    visible_ids = get_visible_user_ids(user)
    assignee_id = task.get("assignee_id")
    can_manage_team = "task.view_team" in user.permissions and assignee_id in visible_ids
    is_assignee = assignee_id == str(user.user_id)
    is_assigner = task.get("assigned_by") == str(user.user_id)
    if not (is_assignee or is_assigner or can_manage_team):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Task is outside your scope")

    updates: dict[str, Any] = {}
    if payload.title is not None:
        updates["title"] = payload.title
    if payload.description is not None:
        updates["description"] = payload.description
    if payload.priority is not None:
        updates["priority"] = payload.priority
    if payload.status is not None:
        updates["status"] = payload.status
        if payload.status == "done":
            updates["completed_at"] = datetime.now(timezone.utc).isoformat()
    if payload.due_on is not None:
        updates["due_on"] = payload.due_on.isoformat()

    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No changes provided")

    updated = (
        supabase.table("tasks")
        .update(updates)
        .eq("id", str(task_id))
        .eq("org_id", str(org_id))
        .execute()
        .data
    )
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    return TaskResponse(**updated[0])
