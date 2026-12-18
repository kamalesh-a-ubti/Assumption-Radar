from __future__ import annotations

from datetime import datetime, timedelta, timezone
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
from app.schemas.domain import (
    AssumptionCheckRequest,
    AssumptionCheckResponse,
    AssumptionCreate,
    AssumptionFailRequest,
    AssumptionRestoreRequest,
    AssumptionResponse,
    AssumptionUpdate,
    ImpactResponse,
)
from app.services.audit import write_audit_log
from app.services.impact import fail_assumption_and_propagate, restore_assumption_and_recompute
from app.services.task_engine import create_assumption_check_task

router = APIRouter(prefix="/assumptions", tags=["assumptions"])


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


def _assumption_visible_to_user(assumption: dict[str, Any], user: CurrentUser, visible_user_ids: set[str]) -> bool:
    if "decision.view_all" in user.permissions:
        return True
    return assumption.get("owner_id") in visible_user_ids


def _load_assumption_or_404(
    *,
    assumption_id: UUID,
    org_id: UUID,
    user: CurrentUser,
    visible_user_ids: set[str],
) -> dict[str, Any]:
    supabase = get_supabase()
    assumption = (
        supabase.table("assumptions")
        .select("*")
        .eq("id", str(assumption_id))
        .eq("org_id", str(org_id))
        .maybe_single()
        .execute()
        .data
    )
    if not assumption:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assumption not found")
    if not _assumption_visible_to_user(assumption, user, visible_user_ids):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Assumption is outside your scope")
    return assumption


@router.get(
    "",
    response_model=list[AssumptionResponse],
    dependencies=[Depends(require_active_user)],
)
def list_assumptions(
    status_filter: str | None = Query(default=None, alias="status"),
    owner_filter: UUID | None = Query(default=None, alias="owner"),
    team_filter: UUID | None = Query(default=None, alias="team"),
    user: CurrentUser = Depends(get_current_user),
) -> list[AssumptionResponse]:
    org_id = _must_belong_to_org(user)
    supabase = get_supabase()
    query = supabase.table("assumptions").select("*").eq("org_id", str(org_id))
    if status_filter:
        query = query.eq("status", status_filter)
    if owner_filter:
        query = query.eq("owner_id", str(owner_filter))
    if team_filter:
        query = query.eq("team_id", str(team_filter))

    rows = query.execute().data or []
    visible_user_ids = get_visible_user_ids(user)
    filtered = [row for row in rows if _assumption_visible_to_user(row, user, visible_user_ids)]
    return [AssumptionResponse(**row) for row in filtered]


@router.get(
    "/{assumption_id}",
    response_model=AssumptionResponse,
    dependencies=[Depends(require_active_user)],
)
def get_assumption(
    assumption_id: UUID,
    user: CurrentUser = Depends(get_current_user),
) -> AssumptionResponse:
    org_id = _must_belong_to_org(user)
    visible_user_ids = get_visible_user_ids(user)
    row = _load_assumption_or_404(
        assumption_id=assumption_id, org_id=org_id, user=user, visible_user_ids=visible_user_ids
    )
    return AssumptionResponse(**row)


@router.post(
    "",
    response_model=AssumptionResponse,
    dependencies=[Depends(require_permission("assumption.create")), Depends(require_active_user)],
)
def create_assumption(
    payload: AssumptionCreate,
    user: CurrentUser = Depends(get_current_user),
) -> AssumptionResponse:
    org_id = _must_belong_to_org(user)
    visible_user_ids = get_visible_user_ids(user)
    if str(payload.owner_id) not in visible_user_ids and "decision.view_all" not in user.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Owner is outside your scope")

    _validate_org_scoped_reference(
        table="profiles",
        obj_id=str(payload.owner_id),
        org_id=str(org_id),
        error_message="Owner does not belong to your organization",
    )
    if payload.team_id:
        _validate_org_scoped_reference(
            table="teams",
            obj_id=str(payload.team_id),
            org_id=str(org_id),
            error_message="Team does not belong to your organization",
        )

    supabase = get_supabase()
    created = (
        supabase.table("assumptions")
        .insert(
            {
                "org_id": str(org_id),
                "team_id": str(payload.team_id) if payload.team_id else None,
                "statement": payload.statement,
                "owner_id": str(payload.owner_id),
                "evidence_text": payload.evidence_text,
                "evidence_url": payload.evidence_url,
                "confidence": payload.confidence,
                "status": payload.status,
                "next_check_on": payload.next_check_on.isoformat(),
                "created_by": str(user.user_id),
            }
        )
        .execute()
        .data
    )
    if not created:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Assumption creation failed")
    assumption = created[0]
    write_audit_log(
        supabase,
        org_id=org_id,
        actor_id=user.user_id,
        action="assumption.created",
        entity_type="assumption",
        entity_id=UUID(assumption["id"]),
        metadata={"statement": assumption["statement"]},
    )
    create_assumption_check_task(
        supabase,
        org_id=org_id,
        assumption=assumption,
        assigned_by=user.user_id,
    )
    return AssumptionResponse(**assumption)


@router.patch(
    "/{assumption_id}",
    response_model=AssumptionResponse,
    dependencies=[Depends(require_permission("assumption.edit")), Depends(require_active_user)],
)
def update_assumption(
    assumption_id: UUID,
    payload: AssumptionUpdate,
    user: CurrentUser = Depends(get_current_user),
) -> AssumptionResponse:
    org_id = _must_belong_to_org(user)
    visible_user_ids = get_visible_user_ids(user)
    _load_assumption_or_404(
        assumption_id=assumption_id, org_id=org_id, user=user, visible_user_ids=visible_user_ids
    )

    updates: dict[str, Any] = {}
    if payload.team_id is not None:
        _validate_org_scoped_reference(
            table="teams",
            obj_id=str(payload.team_id),
            org_id=str(org_id),
            error_message="Team does not belong to your organization",
        )
        updates["team_id"] = str(payload.team_id)
    if payload.statement is not None:
        updates["statement"] = payload.statement
    if payload.owner_id is not None:
        if str(payload.owner_id) not in visible_user_ids and "decision.view_all" not in user.permissions:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Owner is outside your scope")
        _validate_org_scoped_reference(
            table="profiles",
            obj_id=str(payload.owner_id),
            org_id=str(org_id),
            error_message="Owner does not belong to your organization",
        )
        updates["owner_id"] = str(payload.owner_id)
    if payload.evidence_text is not None:
        updates["evidence_text"] = payload.evidence_text
    if payload.evidence_url is not None:
        updates["evidence_url"] = payload.evidence_url
    if payload.confidence is not None:
        updates["confidence"] = payload.confidence
    if payload.status is not None:
        updates["status"] = payload.status
    if payload.next_check_on is not None:
        updates["next_check_on"] = payload.next_check_on.isoformat()
    if payload.failed_reason is not None:
        updates["failed_reason"] = payload.failed_reason
        if payload.failed_reason and payload.status == "failed":
            updates["failed_at"] = datetime.now(timezone.utc).isoformat()

    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No changes provided")

    supabase = get_supabase()
    updated = (
        supabase.table("assumptions")
        .update(updates)
        .eq("id", str(assumption_id))
        .eq("org_id", str(org_id))
        .execute()
        .data
    )
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assumption not found")
    assumption = updated[0]
    write_audit_log(
        supabase,
        org_id=org_id,
        actor_id=user.user_id,
        action="assumption.updated",
        entity_type="assumption",
        entity_id=assumption_id,
        metadata={"fields": sorted(updates.keys())},
    )
    return AssumptionResponse(**assumption)


@router.delete(
    "/{assumption_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[Depends(require_permission("assumption.delete")), Depends(require_active_user)],
)
def delete_assumption(
    assumption_id: UUID,
    user: CurrentUser = Depends(get_current_user),
) -> None:
    org_id = _must_belong_to_org(user)
    visible_user_ids = get_visible_user_ids(user)
    _load_assumption_or_404(
        assumption_id=assumption_id, org_id=org_id, user=user, visible_user_ids=visible_user_ids
    )
    supabase = get_supabase()
    supabase.table("assumptions").delete().eq("id", str(assumption_id)).eq("org_id", str(org_id)).execute()
    write_audit_log(
        supabase,
        org_id=org_id,
        actor_id=user.user_id,
        action="assumption.deleted",
        entity_type="assumption",
        entity_id=assumption_id,
        metadata={},
    )


@router.post(
    "/{assumption_id}/check",
    response_model=AssumptionCheckResponse,
    dependencies=[Depends(require_permission("assumption.check")), Depends(require_active_user)],
)
def check_assumption(
    assumption_id: UUID,
    payload: AssumptionCheckRequest,
    user: CurrentUser = Depends(get_current_user),
) -> AssumptionCheckResponse:
    org_id = _must_belong_to_org(user)
    visible_user_ids = get_visible_user_ids(user)
    assumption = _load_assumption_or_404(
        assumption_id=assumption_id, org_id=org_id, user=user, visible_user_ids=visible_user_ids
    )

    is_owner = assumption.get("owner_id") == str(user.user_id)
    if not is_owner and "assumption.edit" not in user.permissions:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the owner or editors can submit checks",
        )

    next_check_on = payload.next_check_on
    if next_check_on is None:
        next_check_on = datetime.now(timezone.utc).date() + timedelta(days=14)

    now = datetime.now(timezone.utc).isoformat()
    supabase = get_supabase()
    updated_rows = (
        supabase.table("assumptions")
        .update(
            {
                "status": payload.result,
                "last_checked_at": now,
                "next_check_on": next_check_on.isoformat(),
                "evidence_url": payload.evidence_url or assumption.get("evidence_url"),
                "failed_at": now if payload.result == "failed" else None,
                "failed_reason": payload.note if payload.result == "failed" else None,
            }
        )
        .eq("id", str(assumption_id))
        .eq("org_id", str(org_id))
        .execute()
        .data
    )
    if not updated_rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assumption not found")

    created_check = (
        supabase.table("assumption_checks")
        .insert(
            {
                "assumption_id": str(assumption_id),
                "checked_by": str(user.user_id),
                "result": payload.result,
                "note": payload.note,
                "evidence_url": payload.evidence_url,
            }
        )
        .execute()
        .data
    )
    if not created_check:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Check history creation failed")

    write_audit_log(
        supabase,
        org_id=org_id,
        actor_id=user.user_id,
        action="assumption.checked",
        entity_type="assumption",
        entity_id=assumption_id,
        metadata={"result": payload.result},
    )

    return AssumptionCheckResponse(**created_check[0])


@router.post(
    "/{assumption_id}/fail",
    response_model=ImpactResponse,
    dependencies=[Depends(require_permission("assumption.fail")), Depends(require_active_user)],
)
def fail_assumption(
    assumption_id: UUID,
    payload: AssumptionFailRequest,
    user: CurrentUser = Depends(get_current_user),
) -> ImpactResponse:
    org_id = _must_belong_to_org(user)
    visible_user_ids = get_visible_user_ids(user)
    _load_assumption_or_404(
        assumption_id=assumption_id,
        org_id=org_id,
        user=user,
        visible_user_ids=visible_user_ids,
    )

    try:
        return fail_assumption_and_propagate(
            supabase=get_supabase(),
            org_id=org_id,
            actor_id=user.user_id,
            assumption_id=assumption_id,
            reason=payload.reason,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/{assumption_id}/restore",
    response_model=ImpactResponse,
    dependencies=[Depends(require_permission("assumption.fail")), Depends(require_active_user)],
)
def restore_assumption(
    assumption_id: UUID,
    payload: AssumptionRestoreRequest,
    user: CurrentUser = Depends(get_current_user),
) -> ImpactResponse:
    org_id = _must_belong_to_org(user)
    visible_user_ids = get_visible_user_ids(user)
    _load_assumption_or_404(
        assumption_id=assumption_id,
        org_id=org_id,
        user=user,
        visible_user_ids=visible_user_ids,
    )

    try:
        return restore_assumption_and_recompute(
            supabase=get_supabase(),
            org_id=org_id,
            actor_id=user.user_id,
            assumption_id=assumption_id,
            note=payload.note,
            next_check_on=payload.next_check_on.isoformat() if payload.next_check_on else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
