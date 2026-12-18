from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from app.schemas.domain import AssumptionResponse, ImpactEdge, ImpactNode, ImpactResponse, ImpactSummary
from app.services.audit import write_audit_log
from app.services.task_engine import handle_assumption_failed


def compute_affected_depths(
    direct_decision_ids: list[str],
    decision_dependencies: list[dict[str, str]],
) -> dict[str, int]:
    reverse_graph: dict[str, list[str]] = {}
    for row in decision_dependencies:
        source = row.get("depends_on_decision_id")
        target = row.get("decision_id")
        if not source or not target:
            continue
        reverse_graph.setdefault(source, []).append(target)

    depths: dict[str, int] = {}
    queue: deque[tuple[str, int]] = deque()
    for decision_id in direct_decision_ids:
        depths[decision_id] = 1
        queue.append((decision_id, 1))

    while queue:
        current_id, depth = queue.popleft()
        for downstream_id in reverse_graph.get(current_id, []):
            if downstream_id in depths:
                continue
            next_depth = depth + 1
            depths[downstream_id] = next_depth
            queue.append((downstream_id, next_depth))

    return depths


def build_impact_payload(
    *,
    assumption: dict[str, Any],
    decision_rows: list[dict[str, Any]],
    direct_decision_ids: list[str],
    decision_dependencies: list[dict[str, str]],
) -> ImpactResponse:
    assumption_node_id = str(assumption["id"])
    decision_by_id = {row["id"]: row for row in decision_rows if row.get("id")}
    depths = compute_affected_depths(direct_decision_ids, decision_dependencies)
    affected_ids = set(depths.keys())

    nodes: list[ImpactNode] = [
        ImpactNode(
            id=assumption_node_id,
            type="assumption",
            title=assumption.get("statement", "Assumption"),
            status=assumption.get("status", "unchecked"),
            depth=0,
            owner=assumption.get("owner_id"),
        )
    ]
    edges: list[ImpactEdge] = []

    for decision_id in direct_decision_ids:
        decision = decision_by_id.get(decision_id)
        if not decision:
            continue
        edges.append(
            ImpactEdge(
                source=assumption_node_id,
                target=decision_id,
                kind="supports",
            )
        )

    for decision_id, depth in depths.items():
        decision = decision_by_id.get(decision_id)
        if not decision:
            continue
        nodes.append(
            ImpactNode(
                id=decision_id,
                type="decision",
                title=decision.get("title", "Decision"),
                status=decision.get("status", "active"),
                depth=depth,
                owner=decision.get("owner_id"),
            )
        )

    for relation in decision_dependencies:
        source = relation.get("depends_on_decision_id")
        target = relation.get("decision_id")
        if not source or not target:
            continue
        if source in affected_ids and target in affected_ids:
            edges.append(ImpactEdge(source=source, target=target, kind="depends_on"))

    owner_ids = {
        decision_by_id[decision_id]["owner_id"]
        for decision_id in affected_ids
        if decision_by_id.get(decision_id) and decision_by_id[decision_id].get("owner_id")
    }

    summary = ImpactSummary(
        decisions_affected=len(affected_ids),
        owners_to_notify=len(owner_ids),
        max_depth=max(depths.values()) if depths else 0,
    )

    return ImpactResponse(
        assumption=AssumptionResponse(**assumption),
        nodes=nodes,
        edges=edges,
        summary=summary,
    )


def _load_org_decision_ids(supabase: Any, org_id: UUID) -> list[str]:
    rows = (
        supabase.table("decisions")
        .select("id")
        .eq("org_id", str(org_id))
        .execute()
        .data
        or []
    )
    return [row["id"] for row in rows if row.get("id")]


def _load_org_dependencies(supabase: Any, org_id: UUID) -> list[dict[str, str]]:
    org_decision_ids = _load_org_decision_ids(supabase, org_id)
    if not org_decision_ids:
        return []
    rows = (
        supabase.table("decision_dependencies")
        .select("decision_id,depends_on_decision_id")
        .in_("decision_id", org_decision_ids)
        .execute()
        .data
        or []
    )
    org_decision_set = set(org_decision_ids)
    return [
        row
        for row in rows
        if row.get("decision_id") in org_decision_set and row.get("depends_on_decision_id") in org_decision_set
    ]


def compute_impact(
    *,
    supabase: Any,
    org_id: UUID,
    assumption_id: UUID,
) -> tuple[ImpactResponse, list[str]]:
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
        raise ValueError("Assumption not found")

    org_decision_ids = _load_org_decision_ids(supabase, org_id)
    org_decision_set = set(org_decision_ids)

    direct_links = (
        supabase.table("decision_assumptions")
        .select("decision_id")
        .eq("assumption_id", str(assumption_id))
        .execute()
        .data
        or []
    )
    direct_decision_ids = [
        row["decision_id"]
        for row in direct_links
        if row.get("decision_id") and row["decision_id"] in org_decision_set
    ]
    dependencies = _load_org_dependencies(supabase, org_id)
    depths = compute_affected_depths(direct_decision_ids, dependencies)
    affected_ids = list(depths.keys())

    decision_rows: list[dict[str, Any]] = []
    if affected_ids:
        decision_rows = (
            supabase.table("decisions")
            .select("*")
            .in_("id", affected_ids)
            .execute()
            .data
            or []
        )

    payload = build_impact_payload(
        assumption=assumption,
        decision_rows=decision_rows,
        direct_decision_ids=direct_decision_ids,
        decision_dependencies=dependencies,
    )
    return payload, affected_ids


def fail_assumption_and_propagate(
    *,
    supabase: Any,
    org_id: UUID,
    actor_id: UUID,
    assumption_id: UUID,
    reason: str,
) -> ImpactResponse:
    payload, affected_ids = compute_impact(supabase=supabase, org_id=org_id, assumption_id=assumption_id)
    now = datetime.now(timezone.utc).isoformat()

    updated_assumption_rows = (
        supabase.table("assumptions")
        .update(
            {
                "status": "failed",
                "failed_at": now,
                "failed_reason": reason,
                "last_checked_at": now,
            }
        )
        .eq("id", str(assumption_id))
        .eq("org_id", str(org_id))
        .execute()
        .data
    )
    if not updated_assumption_rows:
        raise ValueError("Assumption not found")

    supabase.table("assumption_checks").insert(
        {
            "assumption_id": str(assumption_id),
            "checked_by": str(actor_id),
            "result": "failed",
            "note": reason,
        }
    ).execute()

    if affected_ids:
        supabase.table("decisions").update({"status": "at_risk"}).in_("id", affected_ids).eq(
            "org_id", str(org_id)
        ).execute()

    handle_assumption_failed(
        supabase,
        org_id=org_id,
        assumption=updated_assumption_rows[0],
        affected_decision_ids=affected_ids,
        actor_id=actor_id,
    )

    write_audit_log(
        supabase,
        org_id=org_id,
        actor_id=actor_id,
        action="assumption.failed",
        entity_type="assumption",
        entity_id=assumption_id,
        metadata={"reason": reason, "decisions_affected": len(affected_ids)},
    )

    refreshed_payload, _ = compute_impact(supabase=supabase, org_id=org_id, assumption_id=assumption_id)
    return refreshed_payload


def restore_assumption_and_recompute(
    *,
    supabase: Any,
    org_id: UUID,
    actor_id: UUID,
    assumption_id: UUID,
    note: str | None,
    next_check_on: str | None = None,
) -> ImpactResponse:
    payload, affected_ids = compute_impact(supabase=supabase, org_id=org_id, assumption_id=assumption_id)
    now = datetime.now(timezone.utc).isoformat()

    update_data: dict[str, Any] = {
        "status": "valid",
        "failed_at": None,
        "failed_reason": None,
        "last_checked_at": now,
    }
    if next_check_on:
        update_data["next_check_on"] = next_check_on

    updated_assumption_rows = (
        supabase.table("assumptions")
        .update(update_data)
        .eq("id", str(assumption_id))
        .eq("org_id", str(org_id))
        .execute()
        .data
    )
    if not updated_assumption_rows:
        raise ValueError("Assumption not found")

    supabase.table("assumption_checks").insert(
        {
            "assumption_id": str(assumption_id),
            "checked_by": str(actor_id),
            "result": "valid",
            "note": note,
        }
    ).execute()

    if affected_ids:
        links = (
            supabase.table("decision_assumptions")
            .select("decision_id,assumption_id")
            .in_("decision_id", affected_ids)
            .execute()
            .data
            or []
        )
        assumption_ids = sorted({row["assumption_id"] for row in links if row.get("assumption_id")})
        assumptions = []
        if assumption_ids:
            assumptions = (
                supabase.table("assumptions")
                .select("id,status")
                .in_("id", assumption_ids)
                .eq("org_id", str(org_id))
                .execute()
                .data
                or []
            )
        failed_assumption_ids = {row["id"] for row in assumptions if row.get("status") == "failed"}

        linked_failed_by_decision: dict[str, bool] = {}
        for link in links:
            decision_id = link.get("decision_id")
            linked_assumption_id = link.get("assumption_id")
            if not decision_id or not linked_assumption_id:
                continue
            if linked_assumption_id in failed_assumption_ids:
                linked_failed_by_decision[decision_id] = True

        for decision_id in affected_ids:
            status_value = "at_risk" if linked_failed_by_decision.get(decision_id, False) else "active"
            supabase.table("decisions").update({"status": status_value}).eq("id", decision_id).eq(
                "org_id", str(org_id)
            ).execute()

    write_audit_log(
        supabase,
        org_id=org_id,
        actor_id=actor_id,
        action="assumption.restored",
        entity_type="assumption",
        entity_id=assumption_id,
        metadata={"note": note or "", "decisions_recomputed": len(affected_ids)},
    )

    refreshed_payload, _ = compute_impact(supabase=supabase, org_id=org_id, assumption_id=assumption_id)
    return refreshed_payload
