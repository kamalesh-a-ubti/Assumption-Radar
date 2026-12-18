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
from app.schemas.domain import (
    AssumptionResponse,
    DecisionAssumptionAttachRequest,
    DecisionCreate,
    DecisionDependencyCreateRequest,
    DecisionResponse,
    DecisionUpdate,
)
from app.services.audit import write_audit_log

router = APIRouter(prefix="/decisions", tags=["decisions"])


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


def _decision_visible_to_user(decision: dict[str, Any], user: CurrentUser, visible_user_ids: set[str]) -> bool:
    if "decision.view_all" in user.permissions:
        return True
    owner_id = decision.get("owner_id")
    return owner_id in visible_user_ids


def _load_decision_or_404(
    *,
    decision_id: UUID,
    org_id: UUID,
    user: CurrentUser,
    visible_user_ids: set[str],
) -> dict[str, Any]:
    supabase = get_supabase()
    decision = (
        supabase.table("decisions")
        .select("*")
        .eq("id", str(decision_id))
        .eq("org_id", str(org_id))
        .maybe_single()
        .execute()
        .data
    )
    if not decision:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Decision not found")
    if not _decision_visible_to_user(decision, user, visible_user_ids):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Decision is outside your scope")
    return decision


@router.get(
    "",
    response_model=list[DecisionResponse],
    dependencies=[Depends(require_active_user)],
)
def list_decisions(
    status_filter: str | None = Query(default=None, alias="status"),
    owner_filter: UUID | None = Query(default=None, alias="owner"),
    team_filter: UUID | None = Query(default=None, alias="team"),
    user: CurrentUser = Depends(get_current_user),
) -> list[DecisionResponse]:
    org_id = _must_belong_to_org(user)
    supabase = get_supabase()
    query = supabase.table("decisions").select("*").eq("org_id", str(org_id))
    if status_filter:
        query = query.eq("status", status_filter)
    if owner_filter:
        query = query.eq("owner_id", str(owner_filter))
    if team_filter:
        query = query.eq("team_id", str(team_filter))

    rows = query.execute().data or []
    visible_user_ids = get_visible_user_ids(user)
    filtered = [row for row in rows if _decision_visible_to_user(row, user, visible_user_ids)]
    return [DecisionResponse(**row) for row in filtered]


@router.get(
    "/{decision_id}",
    response_model=DecisionResponse,
    dependencies=[Depends(require_active_user)],
)
def get_decision(
    decision_id: UUID,
    user: CurrentUser = Depends(get_current_user),
) -> DecisionResponse:
    org_id = _must_belong_to_org(user)
    visible_user_ids = get_visible_user_ids(user)
    row = _load_decision_or_404(
        decision_id=decision_id, org_id=org_id, user=user, visible_user_ids=visible_user_ids
    )
    return DecisionResponse(**row)


@router.post(
    "",
    response_model=DecisionResponse,
    dependencies=[Depends(require_permission("decision.create")), Depends(require_active_user)],
)
def create_decision(
    payload: DecisionCreate,
    user: CurrentUser = Depends(get_current_user),
) -> DecisionResponse:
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
        supabase.table("decisions")
        .insert(
            {
                "org_id": str(org_id),
                "team_id": str(payload.team_id) if payload.team_id else None,
                "title": payload.title,
                "description": payload.description,
                "owner_id": str(payload.owner_id),
                "made_on": payload.made_on.isoformat() if payload.made_on else None,
                "status": payload.status,
                "created_by": str(user.user_id),
            }
        )
        .execute()
        .data
    )
    if not created:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Decision creation failed")
    decision = created[0]
    write_audit_log(
        supabase,
        org_id=org_id,
        actor_id=user.user_id,
        action="decision.created",
        entity_type="decision",
        entity_id=UUID(decision["id"]),
        metadata={"title": decision["title"]},
    )
    return DecisionResponse(**decision)


@router.patch(
    "/{decision_id}",
    response_model=DecisionResponse,
    dependencies=[Depends(require_permission("decision.edit")), Depends(require_active_user)],
)
def update_decision(
    decision_id: UUID,
    payload: DecisionUpdate,
    user: CurrentUser = Depends(get_current_user),
) -> DecisionResponse:
    org_id = _must_belong_to_org(user)
    visible_user_ids = get_visible_user_ids(user)
    _load_decision_or_404(decision_id=decision_id, org_id=org_id, user=user, visible_user_ids=visible_user_ids)

    updates: dict[str, Any] = {}
    if payload.team_id is not None:
        _validate_org_scoped_reference(
            table="teams",
            obj_id=str(payload.team_id),
            org_id=str(org_id),
            error_message="Team does not belong to your organization",
        )
        updates["team_id"] = str(payload.team_id)
    if payload.title is not None:
        updates["title"] = payload.title
    if payload.description is not None:
        updates["description"] = payload.description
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
    if payload.made_on is not None:
        updates["made_on"] = payload.made_on.isoformat()
    if payload.status is not None:
        updates["status"] = payload.status

    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No changes provided")

    supabase = get_supabase()
    updated = (
        supabase.table("decisions")
        .update(updates)
        .eq("id", str(decision_id))
        .eq("org_id", str(org_id))
        .execute()
        .data
    )
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Decision not found")
    decision = updated[0]
    write_audit_log(
        supabase,
        org_id=org_id,
        actor_id=user.user_id,
        action="decision.updated",
        entity_type="decision",
        entity_id=decision_id,
        metadata={"fields": sorted(updates.keys())},
    )
    return DecisionResponse(**decision)


@router.delete(
    "/{decision_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[Depends(require_permission("decision.delete")), Depends(require_active_user)],
)
def delete_decision(
    decision_id: UUID,
    user: CurrentUser = Depends(get_current_user),
) -> None:
    org_id = _must_belong_to_org(user)
    visible_user_ids = get_visible_user_ids(user)
    _load_decision_or_404(decision_id=decision_id, org_id=org_id, user=user, visible_user_ids=visible_user_ids)

    supabase = get_supabase()
    supabase.table("decisions").delete().eq("id", str(decision_id)).eq("org_id", str(org_id)).execute()
    write_audit_log(
        supabase,
        org_id=org_id,
        actor_id=user.user_id,
        action="decision.deleted",
        entity_type="decision",
        entity_id=decision_id,
        metadata={},
    )


@router.post(
    "/{decision_id}/assumptions",
    response_model=AssumptionResponse,
    dependencies=[Depends(require_permission("decision.edit")), Depends(require_active_user)],
)
def attach_assumption_to_decision(
    decision_id: UUID,
    payload: DecisionAssumptionAttachRequest,
    user: CurrentUser = Depends(get_current_user),
) -> AssumptionResponse:
    org_id = _must_belong_to_org(user)
    visible_user_ids = get_visible_user_ids(user)
    _load_decision_or_404(decision_id=decision_id, org_id=org_id, user=user, visible_user_ids=visible_user_ids)
    supabase = get_supabase()

    if payload.assumption_id:
        assumption = (
            supabase.table("assumptions")
            .select("*")
            .eq("id", str(payload.assumption_id))
            .eq("org_id", str(org_id))
            .maybe_single()
            .execute()
            .data
        )
        if not assumption:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assumption not found")
    else:
        new_assumption = payload.new_assumption
        assert new_assumption is not None
        if str(new_assumption.owner_id) not in visible_user_ids and "decision.view_all" not in user.permissions:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Owner is outside your scope")
        _validate_org_scoped_reference(
            table="profiles",
            obj_id=str(new_assumption.owner_id),
            org_id=str(org_id),
            error_message="Owner does not belong to your organization",
        )
        if new_assumption.team_id:
            _validate_org_scoped_reference(
                table="teams",
                obj_id=str(new_assumption.team_id),
                org_id=str(org_id),
                error_message="Team does not belong to your organization",
            )
        created = (
            supabase.table("assumptions")
            .insert(
                {
                    "org_id": str(org_id),
                    "team_id": str(new_assumption.team_id) if new_assumption.team_id else None,
                    "statement": new_assumption.statement,
                    "owner_id": str(new_assumption.owner_id),
                    "evidence_text": new_assumption.evidence_text,
                    "evidence_url": new_assumption.evidence_url,
                    "confidence": new_assumption.confidence,
                    "status": new_assumption.status,
                    "next_check_on": new_assumption.next_check_on.isoformat(),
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

    existing_link = (
        supabase.table("decision_assumptions")
        .select("decision_id,assumption_id")
        .eq("decision_id", str(decision_id))
        .eq("assumption_id", assumption["id"])
        .maybe_single()
        .execute()
        .data
    )
    if not existing_link:
        (
            supabase.table("decision_assumptions")
            .insert({"decision_id": str(decision_id), "assumption_id": assumption["id"]})
            .execute()
        )

    write_audit_log(
        supabase,
        org_id=org_id,
        actor_id=user.user_id,
        action="decision.assumption_attached",
        entity_type="decision_assumption",
        entity_id=decision_id,
        metadata={"assumption_id": assumption["id"]},
    )
    return AssumptionResponse(**assumption)


@router.get(
    "/{decision_id}/assumptions",
    response_model=list[AssumptionResponse],
    dependencies=[Depends(require_active_user)],
)
def list_decision_assumptions(
    decision_id: UUID,
    user: CurrentUser = Depends(get_current_user),
) -> list[AssumptionResponse]:
    org_id = _must_belong_to_org(user)
    visible_user_ids = get_visible_user_ids(user)
    _load_decision_or_404(decision_id=decision_id, org_id=org_id, user=user, visible_user_ids=visible_user_ids)
    supabase = get_supabase()
    links = (
        supabase.table("decision_assumptions")
        .select("assumption_id")
        .eq("decision_id", str(decision_id))
        .execute()
        .data
        or []
    )
    assumption_ids = [row["assumption_id"] for row in links if row.get("assumption_id")]
    if not assumption_ids:
        return []
    rows = (
        supabase.table("assumptions")
        .select("*")
        .in_("id", assumption_ids)
        .eq("org_id", str(org_id))
        .execute()
        .data
        or []
    )
    return [AssumptionResponse(**row) for row in rows]


@router.delete(
    "/{decision_id}/assumptions/{assumption_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[Depends(require_permission("decision.edit")), Depends(require_active_user)],
)
def detach_assumption_from_decision(
    decision_id: UUID,
    assumption_id: UUID,
    user: CurrentUser = Depends(get_current_user),
) -> None:
    org_id = _must_belong_to_org(user)
    visible_user_ids = get_visible_user_ids(user)
    _load_decision_or_404(decision_id=decision_id, org_id=org_id, user=user, visible_user_ids=visible_user_ids)

    supabase = get_supabase()
    supabase.table("decision_assumptions").delete().eq("decision_id", str(decision_id)).eq(
        "assumption_id", str(assumption_id)
    ).execute()

    write_audit_log(
        supabase,
        org_id=org_id,
        actor_id=user.user_id,
        action="decision.assumption_detached",
        entity_type="decision_assumption",
        entity_id=decision_id,
        metadata={"assumption_id": str(assumption_id)},
    )


def _would_create_cycle(org_id: UUID, decision_id: UUID, depends_on_decision_id: UUID) -> bool:
    supabase = get_supabase()
    decision_rows = (
        supabase.table("decisions")
        .select("id")
        .eq("org_id", str(org_id))
        .execute()
        .data
        or []
    )
    decision_ids = [row["id"] for row in decision_rows if row.get("id")]
    if not decision_ids:
        return False

    dependency_rows = (
        supabase.table("decision_dependencies")
        .select("decision_id,depends_on_decision_id")
        .in_("decision_id", decision_ids)
        .execute()
        .data
        or []
    )
    graph: dict[str, list[str]] = {}
    for row in dependency_rows:
        graph.setdefault(row["decision_id"], []).append(row["depends_on_decision_id"])
    graph.setdefault(str(decision_id), []).append(str(depends_on_decision_id))

    target = str(decision_id)
    stack = [str(depends_on_decision_id)]
    visited: set[str] = set()
    while stack:
        node = stack.pop()
        if node == target:
            return True
        if node in visited:
            continue
        visited.add(node)
        stack.extend(graph.get(node, []))
    return False


@router.post(
    "/{decision_id}/dependencies",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("decision.edit")), Depends(require_active_user)],
)
def add_decision_dependency(
    decision_id: UUID,
    payload: DecisionDependencyCreateRequest,
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, str]:
    if decision_id == payload.depends_on_decision_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Decision cannot depend on itself",
        )

    org_id = _must_belong_to_org(user)
    visible_user_ids = get_visible_user_ids(user)
    _load_decision_or_404(decision_id=decision_id, org_id=org_id, user=user, visible_user_ids=visible_user_ids)
    _load_decision_or_404(
        decision_id=payload.depends_on_decision_id,
        org_id=org_id,
        user=user,
        visible_user_ids=visible_user_ids,
    )

    if _would_create_cycle(org_id, decision_id, payload.depends_on_decision_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Decision dependency cycle detected",
        )

    supabase = get_supabase()
    existing = (
        supabase.table("decision_dependencies")
        .select("decision_id")
        .eq("decision_id", str(decision_id))
        .eq("depends_on_decision_id", str(payload.depends_on_decision_id))
        .maybe_single()
        .execute()
        .data
    )
    if not existing:
        (
            supabase.table("decision_dependencies")
            .insert(
                {
                    "decision_id": str(decision_id),
                    "depends_on_decision_id": str(payload.depends_on_decision_id),
                }
            )
            .execute()
        )
    write_audit_log(
        supabase,
        org_id=org_id,
        actor_id=user.user_id,
        action="decision.dependency_added",
        entity_type="decision_dependency",
        entity_id=decision_id,
        metadata={"depends_on_decision_id": str(payload.depends_on_decision_id)},
    )
    return {
        "decision_id": str(decision_id),
        "depends_on_decision_id": str(payload.depends_on_decision_id),
        "linked_at": datetime.now(timezone.utc).isoformat(),
    }
