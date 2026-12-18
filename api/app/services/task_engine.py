from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any
from uuid import UUID


def _insert_notification(
    supabase: Any,
    *,
    user_id: str,
    title: str,
    body: str,
    link: str | None = None,
) -> None:
    supabase.table("notifications").insert(
        {
            "user_id": user_id,
            "title": title,
            "body": body,
            "link": link,
        }
    ).execute()


def _insert_task(
    supabase: Any,
    *,
    org_id: str,
    title: str,
    description: str | None,
    task_type: str,
    assignee_id: str,
    assigned_by: str | None,
    priority: str,
    due_on: str | None = None,
    related_assumption_id: str | None = None,
    related_decision_id: str | None = None,
) -> None:
    supabase.table("tasks").insert(
        {
            "org_id": org_id,
            "title": title,
            "description": description,
            "type": task_type,
            "assignee_id": assignee_id,
            "assigned_by": assigned_by,
            "priority": priority,
            "due_on": due_on,
            "related_assumption_id": related_assumption_id,
            "related_decision_id": related_decision_id,
        }
    ).execute()
    _insert_notification(
        supabase,
        user_id=assignee_id,
        title=title,
        body=description or "A new task was assigned to you.",
        link="/tasks",
    )


def create_assumption_check_task(
    supabase: Any,
    *,
    org_id: UUID,
    assumption: dict[str, Any],
    assigned_by: UUID | None,
) -> None:
    due_on = assumption.get("next_check_on")
    title = f"Check: {assumption['statement']}"
    existing = (
        supabase.table("tasks")
        .select("id")
        .eq("org_id", str(org_id))
        .eq("type", "check_assumption")
        .eq("assignee_id", assumption["owner_id"])
        .eq("related_assumption_id", assumption["id"])
        .eq("title", title)
        .eq("status", "todo")
        .maybe_single()
        .execute()
        .data
    )
    if existing:
        return

    _insert_task(
        supabase,
        org_id=str(org_id),
        title=title,
        description="Perform the scheduled assumption check and update evidence/confidence.",
        task_type="check_assumption",
        assignee_id=assumption["owner_id"],
        assigned_by=str(assigned_by) if assigned_by else None,
        priority="medium",
        due_on=due_on,
        related_assumption_id=assumption["id"],
    )


def _load_role_names_by_id(supabase: Any) -> dict[str, str]:
    rows = supabase.table("roles").select("id,name").execute().data or []
    return {row["id"]: row["name"] for row in rows if row.get("id") and row.get("name")}


def _load_profiles_by_org(supabase: Any, org_id: UUID) -> list[dict[str, Any]]:
    return (
        supabase.table("profiles")
        .select("id,org_id,manager_id,role_id")
        .eq("org_id", str(org_id))
        .execute()
        .data
        or []
    )


def _manager_chain_for_user(profiles_by_id: dict[str, dict[str, Any]], user_id: str) -> list[str]:
    chain: list[str] = []
    current = profiles_by_id.get(user_id, {}).get("manager_id")
    seen: set[str] = set()
    while current and current not in seen:
        seen.add(current)
        chain.append(current)
        current = profiles_by_id.get(current, {}).get("manager_id")
    return chain


def handle_assumption_failed(
    supabase: Any,
    *,
    org_id: UUID,
    assumption: dict[str, Any],
    affected_decision_ids: list[str],
    actor_id: UUID,
) -> None:
    if not affected_decision_ids:
        return

    decisions = (
        supabase.table("decisions")
        .select("id,title,owner_id")
        .in_("id", affected_decision_ids)
        .eq("org_id", str(org_id))
        .execute()
        .data
        or []
    )

    for decision in decisions:
        _insert_task(
            supabase,
            org_id=str(org_id),
            title=f"Review at-risk decision: {decision['title']}",
            description="This decision became at risk due to a failed assumption.",
            task_type="review_decision",
            assignee_id=decision["owner_id"],
            assigned_by=str(actor_id),
            priority="high",
            related_assumption_id=assumption["id"],
            related_decision_id=decision["id"],
        )

    roles_by_id = _load_role_names_by_id(supabase)
    profiles = _load_profiles_by_org(supabase, org_id)
    profiles_by_id = {profile["id"]: profile for profile in profiles if profile.get("id")}
    chain = _manager_chain_for_user(profiles_by_id, assumption["owner_id"])
    replan_recipients: list[str] = []
    for user_id in chain:
        role_id = profiles_by_id.get(user_id, {}).get("role_id")
        role_name = roles_by_id.get(role_id) if role_id else None
        if role_name in {"team_lead", "delivery_manager"}:
            replan_recipients.append(user_id)

    for recipient in sorted(set(replan_recipients)):
        _insert_task(
            supabase,
            org_id=str(org_id),
            title=f"Re-plan around failed assumption: {assumption['statement']}",
            description="Coordinate replanning due to failed assumption impact.",
            task_type="replan",
            assignee_id=recipient,
            assigned_by=str(actor_id),
            priority="critical",
            related_assumption_id=assumption["id"],
        )


def handle_user_approved(
    supabase: Any,
    *,
    org_id: UUID,
    user_id: UUID,
    actor_id: UUID,
) -> None:
    _insert_task(
        supabase,
        org_id=str(org_id),
        title="Complete your profile / review your assigned assumptions",
        description="Finish onboarding and confirm your current assumptions and tasks.",
        task_type="custom",
        assignee_id=str(user_id),
        assigned_by=str(actor_id),
        priority="medium",
    )


def run_daily_overdue_processing(
    supabase: Any,
    *,
    today: date | None = None,
) -> dict[str, int]:
    current_day = today or datetime.now(timezone.utc).date()
    soon_threshold = current_day + timedelta(days=3)
    assumptions = (
        supabase.table("assumptions")
        .select("id,org_id,statement,owner_id,next_check_on,status")
        .execute()
        .data
        or []
    )
    profiles = supabase.table("profiles").select("id,org_id,manager_id").execute().data or []
    profiles_by_id = {row["id"]: row for row in profiles if row.get("id")}

    tasks_created = 0
    notifications_created = 0

    for assumption in assumptions:
        if assumption.get("status") == "failed":
            continue
        next_check = assumption.get("next_check_on")
        if not next_check:
            continue
        due = date.fromisoformat(next_check)
        owner_id = assumption["owner_id"]
        org_id = assumption["org_id"]

        if due <= soon_threshold:
            priority = "high" if due >= current_day else "critical"
            title = f"Check: {assumption['statement']}"
            existing = (
                supabase.table("tasks")
                .select("id")
                .eq("org_id", org_id)
                .eq("assignee_id", owner_id)
                .eq("related_assumption_id", assumption["id"])
                .eq("title", title)
                .eq("status", "todo")
                .maybe_single()
                .execute()
                .data
            )
            if not existing:
                _insert_task(
                    supabase,
                    org_id=org_id,
                    title=title,
                    description="Assumption check is due soon or overdue.",
                    task_type="check_assumption",
                    assignee_id=owner_id,
                    assigned_by=None,
                    priority=priority,
                    due_on=next_check,
                    related_assumption_id=assumption["id"],
                )
                tasks_created += 1
                notifications_created += 1

        if due < current_day:
            title = f"Overdue check: {assumption['statement']}"
            existing_overdue = (
                supabase.table("tasks")
                .select("id")
                .eq("org_id", org_id)
                .eq("assignee_id", owner_id)
                .eq("related_assumption_id", assumption["id"])
                .eq("title", title)
                .eq("status", "todo")
                .maybe_single()
                .execute()
                .data
            )
            if not existing_overdue:
                _insert_task(
                    supabase,
                    org_id=org_id,
                    title=title,
                    description="This assumption check is overdue and needs immediate action.",
                    task_type="check_assumption",
                    assignee_id=owner_id,
                    assigned_by=None,
                    priority="critical",
                    due_on=next_check,
                    related_assumption_id=assumption["id"],
                )
                tasks_created += 1
                notifications_created += 1

            days_late = (current_day - due).days
            if days_late > 7:
                manager_id = profiles_by_id.get(owner_id, {}).get("manager_id")
                if manager_id:
                    escalation_title = f"Escalation: overdue check for {assumption['statement']}"
                    existing_escalation = (
                        supabase.table("tasks")
                        .select("id")
                        .eq("org_id", org_id)
                        .eq("assignee_id", manager_id)
                        .eq("related_assumption_id", assumption["id"])
                        .eq("title", escalation_title)
                        .eq("status", "todo")
                        .maybe_single()
                        .execute()
                        .data
                    )
                    if not existing_escalation:
                        _insert_task(
                            supabase,
                            org_id=org_id,
                            title=escalation_title,
                            description="Owner has overdue assumption checks for more than 7 days.",
                            task_type="check_assumption",
                            assignee_id=manager_id,
                            assigned_by=None,
                            priority="critical",
                            due_on=next_check,
                            related_assumption_id=assumption["id"],
                        )
                        tasks_created += 1
                        notifications_created += 1

    return {
        "tasks_created": tasks_created,
        "notifications_created": notifications_created,
    }
