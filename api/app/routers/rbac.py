from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.deps import CurrentUser, get_current_user, require_permission
from app.db import get_supabase
from app.schemas.rbac import (
    AdminUserPatchRequest,
    AdminUserResponse,
    OrganizationCreate,
    OrganizationResponse,
    OrganizationUpdate,
    RoleCreate,
    RoleResponse,
    RoleUpdate,
    TeamCreate,
    TeamResponse,
    TeamUpdate,
)
from app.services.rbac import seed_system_roles
from app.services.task_engine import handle_user_approved

router = APIRouter(prefix="", tags=["rbac"])


def _must_belong_to_org(user: CurrentUser) -> UUID:
    if not user.org_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your account is not associated with an organization",
        )
    return user.org_id


def _load_role_permissions(role_id: str) -> list[str]:
    supabase = get_supabase()
    rows = (
        supabase.table("role_permissions")
        .select("permission")
        .eq("role_id", role_id)
        .execute()
        .data
        or []
    )
    return sorted([row["permission"] for row in rows if row.get("permission")])


def _resolve_role_name(role_id: str | None) -> str | None:
    if not role_id:
        return None
    supabase = get_supabase()
    role = supabase.table("roles").select("name").eq("id", role_id).maybe_single().execute().data
    return role.get("name") if role else None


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


def _load_admin_users(org_id: UUID, status_filter: str | None) -> list[AdminUserResponse]:
    supabase = get_supabase()
    query = (
        supabase.table("profiles")
        .select("id,email,full_name,status,org_id,team_id,role_id,manager_id")
        .eq("org_id", str(org_id))
    )
    if status_filter:
        query = query.eq("status", status_filter)
    rows = query.execute().data or []

    role_ids = sorted({row["role_id"] for row in rows if row.get("role_id")})
    manager_ids = sorted({row["manager_id"] for row in rows if row.get("manager_id")})

    role_map: dict[str, str] = {}
    if role_ids:
        role_rows = (
            supabase.table("roles")
            .select("id,name")
            .in_("id", role_ids)
            .execute()
            .data
            or []
        )
        role_map = {row["id"]: row["name"] for row in role_rows if row.get("id")}

    manager_map: dict[str, str] = {}
    if manager_ids:
        manager_rows = (
            supabase.table("profiles")
            .select("id,email")
            .in_("id", manager_ids)
            .execute()
            .data
            or []
        )
        manager_map = {row["id"]: row.get("email") for row in manager_rows if row.get("id")}

    return [
        AdminUserResponse(
            id=row["id"],
            email=row.get("email"),
            full_name=row.get("full_name"),
            status=row["status"],
            org_id=row.get("org_id"),
            team_id=row.get("team_id"),
            role_id=row.get("role_id"),
            role_name=role_map.get(row.get("role_id", "")),
            manager_id=row.get("manager_id"),
            manager_email=manager_map.get(row.get("manager_id", "")),
        )
        for row in rows
    ]


def _load_admin_user(org_id: UUID, user_id: UUID) -> AdminUserResponse:
    users = _load_admin_users(org_id, None)
    for row in users:
        if row.id == user_id:
            return row
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")


@router.get(
    "/admin/users",
    response_model=list[AdminUserResponse],
    dependencies=[Depends(require_permission("user.approve"))],
)
def list_admin_users(
    status_filter: str | None = Query(default=None, alias="status"),
    user: CurrentUser = Depends(get_current_user),
) -> list[AdminUserResponse]:
    org_id = _must_belong_to_org(user)
    return _load_admin_users(org_id, status_filter)


@router.patch(
    "/admin/users/{user_id}",
    response_model=AdminUserResponse,
    dependencies=[Depends(require_permission("user.approve"))],
)
def update_admin_user(
    user_id: UUID,
    payload: AdminUserPatchRequest,
    user: CurrentUser = Depends(get_current_user),
) -> AdminUserResponse:
    org_id = _must_belong_to_org(user)
    supabase = get_supabase()

    target = (
        supabase.table("profiles")
        .select("id,org_id,status,role_id,manager_id")
        .eq("id", str(user_id))
        .maybe_single()
        .execute()
        .data
    )
    if not target or target.get("org_id") != str(org_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    updates: dict[str, Any] = {}
    effective_org_id = str(payload.org_id or org_id)

    if payload.role_id and "user.assign_role" not in user.permissions:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing required permission: user.assign_role",
        )

    if payload.status:
        updates["status"] = payload.status
    if payload.org_id:
        updates["org_id"] = str(payload.org_id)
    if payload.team_id:
        _validate_org_scoped_reference(
            table="teams",
            obj_id=str(payload.team_id),
            org_id=effective_org_id,
            error_message="Team does not belong to this organization",
        )
        updates["team_id"] = str(payload.team_id)
    if payload.role_id:
        _validate_org_scoped_reference(
            table="roles",
            obj_id=str(payload.role_id),
            org_id=effective_org_id,
            error_message="Role does not belong to this organization",
        )
        updates["role_id"] = str(payload.role_id)
    if payload.manager_id is not None:
        if payload.manager_id == user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="A user cannot report to themselves"
            )
        _validate_org_scoped_reference(
            table="profiles",
            obj_id=str(payload.manager_id),
            org_id=effective_org_id,
            error_message="Manager does not belong to this organization",
        )
        updates["manager_id"] = str(payload.manager_id)

    role_name = _resolve_role_name(updates.get("role_id") or target.get("role_id"))
    manager_role_name = _resolve_role_name(
        (
            supabase.table("profiles")
            .select("role_id")
            .eq("id", updates.get("manager_id"))
            .maybe_single()
            .execute()
            .data
            or {}
        ).get("role_id")
        if updates.get("manager_id")
        else None
    )

    if role_name == "team_lead" and updates.get("manager_id") and manager_role_name not in {
        "delivery_manager",
        "admin",
    }:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Team leads must report to a delivery manager",
        )
    if role_name == "team_member" and updates.get("manager_id") and manager_role_name not in {
        "team_lead",
        "admin",
    }:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Team members must report to a team lead",
        )

    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No changes provided")

    (
        supabase.table("profiles")
        .update(updates)
        .eq("id", str(user_id))
        .execute()
    )

    approved_now = target.get("status") != "active" and updates.get("status") == "active"
    if approved_now:
        handle_user_approved(
            supabase,
            org_id=org_id,
            user_id=user_id,
            actor_id=user.user_id,
        )

    return _load_admin_user(org_id, user_id)


@router.get(
    "/roles",
    response_model=list[RoleResponse],
    dependencies=[Depends(require_permission("role.manage"))],
)
def list_roles(user: CurrentUser = Depends(get_current_user)) -> list[RoleResponse]:
    org_id = _must_belong_to_org(user)
    supabase = get_supabase()
    rows = supabase.table("roles").select("*").eq("org_id", str(org_id)).execute().data or []
    return [
        RoleResponse(
            **row,
            permissions=_load_role_permissions(row["id"]),
        )
        for row in rows
    ]


@router.post(
    "/roles",
    response_model=RoleResponse,
    dependencies=[Depends(require_permission("role.manage"))],
)
def create_role(payload: RoleCreate, user: CurrentUser = Depends(get_current_user)) -> RoleResponse:
    org_id = payload.org_id or _must_belong_to_org(user)
    supabase = get_supabase()
    created = (
        supabase.table("roles")
        .insert(
            {
                "org_id": str(org_id),
                "name": payload.name,
                "description": payload.description,
                "is_system": False,
            }
        )
        .execute()
        .data
    )
    if not created:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Role creation failed")
    role = created[0]
    if payload.permissions:
        (
            supabase.table("role_permissions")
            .insert([{"role_id": role["id"], "permission": p} for p in payload.permissions])
            .execute()
        )
    return RoleResponse(**role, permissions=payload.permissions)


@router.patch(
    "/roles/{role_id}",
    response_model=RoleResponse,
    dependencies=[Depends(require_permission("role.manage"))],
)
def update_role(
    role_id: UUID,
    payload: RoleUpdate,
    user: CurrentUser = Depends(get_current_user),
) -> RoleResponse:
    org_id = _must_belong_to_org(user)
    supabase = get_supabase()
    role = (
        supabase.table("roles")
        .select("*")
        .eq("id", str(role_id))
        .eq("org_id", str(org_id))
        .maybe_single()
        .execute()
        .data
    )
    if not role:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")

    updates = {}
    if payload.name is not None:
        updates["name"] = payload.name
    if payload.description is not None:
        updates["description"] = payload.description
    if updates:
        role = (
            supabase.table("roles")
            .update(updates)
            .eq("id", str(role_id))
            .eq("org_id", str(org_id))
            .execute()
            .data[0]
        )

    if payload.permissions is not None:
        (
            supabase.table("role_permissions")
            .delete()
            .eq("role_id", str(role_id))
            .execute()
        )
        if payload.permissions:
            (
                supabase.table("role_permissions")
                .insert([{"role_id": str(role_id), "permission": p} for p in payload.permissions])
                .execute()
            )
    permissions = payload.permissions if payload.permissions is not None else _load_role_permissions(str(role_id))
    return RoleResponse(**role, permissions=permissions)


@router.delete(
    "/roles/{role_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    response_class=Response,
    dependencies=[Depends(require_permission("role.manage"))],
)
def delete_role(role_id: UUID, user: CurrentUser = Depends(get_current_user)) -> None:
    org_id = _must_belong_to_org(user)
    supabase = get_supabase()
    role = (
        supabase.table("roles")
        .select("id,is_system")
        .eq("id", str(role_id))
        .eq("org_id", str(org_id))
        .maybe_single()
        .execute()
        .data
    )
    if not role:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")
    if role.get("is_system"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="System roles cannot be deleted")
    supabase.table("roles").delete().eq("id", str(role_id)).execute()


@router.get(
    "/organizations",
    response_model=list[OrganizationResponse],
    dependencies=[Depends(require_permission("org.manage"))],
)
def list_organizations(user: CurrentUser = Depends(get_current_user)) -> list[OrganizationResponse]:
    org_id = _must_belong_to_org(user)
    rows = get_supabase().table("organizations").select("*").eq("id", str(org_id)).execute().data or []
    return [OrganizationResponse(**row) for row in rows]


@router.post(
    "/organizations",
    response_model=OrganizationResponse,
    dependencies=[Depends(require_permission("org.manage"))],
)
def create_organization(
    payload: OrganizationCreate,
    _: CurrentUser = Depends(get_current_user),
) -> OrganizationResponse:
    supabase = get_supabase()
    created = (
        supabase.table("organizations")
        .insert({"name": payload.name, "slug": payload.slug})
        .execute()
        .data
    )
    if not created:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Organization creation failed",
        )
    row = created[0]
    seed_system_roles(supabase, UUID(row["id"]))
    return OrganizationResponse(**row)


@router.patch(
    "/organizations/{org_id}",
    response_model=OrganizationResponse,
    dependencies=[Depends(require_permission("org.manage"))],
)
def update_organization(
    org_id: UUID,
    payload: OrganizationUpdate,
    _: CurrentUser = Depends(get_current_user),
) -> OrganizationResponse:
    updates = {}
    if payload.name is not None:
        updates["name"] = payload.name
    if payload.slug is not None:
        updates["slug"] = payload.slug
    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No changes provided")
    updated = (
        get_supabase()
        .table("organizations")
        .update(updates)
        .eq("id", str(org_id))
        .execute()
        .data
    )
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    return OrganizationResponse(**updated[0])


@router.get(
    "/teams",
    response_model=list[TeamResponse],
    dependencies=[Depends(require_permission("team.manage"))],
)
def list_teams(user: CurrentUser = Depends(get_current_user)) -> list[TeamResponse]:
    org_id = _must_belong_to_org(user)
    rows = get_supabase().table("teams").select("*").eq("org_id", str(org_id)).execute().data or []
    return [TeamResponse(**row) for row in rows]


@router.post(
    "/teams",
    response_model=TeamResponse,
    dependencies=[Depends(require_permission("team.manage"))],
)
def create_team(payload: TeamCreate, _: CurrentUser = Depends(get_current_user)) -> TeamResponse:
    supabase = get_supabase()
    organization = (
        supabase.table("organizations")
        .select("id")
        .eq("id", str(payload.org_id))
        .maybe_single()
        .execute()
        .data
    )
    if not organization:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Organization not found")

    if payload.lead_id:
        _validate_org_scoped_reference(
            table="profiles",
            obj_id=str(payload.lead_id),
            org_id=str(payload.org_id),
            error_message="Team lead must belong to this organization",
        )

    created = (
        supabase.table("teams")
        .insert(
            {
                "org_id": str(payload.org_id),
                "name": payload.name,
                "lead_id": str(payload.lead_id) if payload.lead_id else None,
            }
        )
        .execute()
        .data
    )
    if not created:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Team creation failed")
    return TeamResponse(**created[0])


@router.patch(
    "/teams/{team_id}",
    response_model=TeamResponse,
    dependencies=[Depends(require_permission("team.manage"))],
)
def update_team(
    team_id: UUID,
    payload: TeamUpdate,
    user: CurrentUser = Depends(get_current_user),
) -> TeamResponse:
    org_id = _must_belong_to_org(user)
    supabase = get_supabase()
    team = (
        supabase.table("teams")
        .select("*")
        .eq("id", str(team_id))
        .eq("org_id", str(org_id))
        .maybe_single()
        .execute()
        .data
    )
    if not team:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found")

    updates: dict[str, Any] = {}
    if payload.name is not None:
        updates["name"] = payload.name
    if payload.lead_id is not None:
        _validate_org_scoped_reference(
            table="profiles",
            obj_id=str(payload.lead_id),
            org_id=str(org_id),
            error_message="Lead must belong to this organization",
        )
        updates["lead_id"] = str(payload.lead_id)

    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No changes provided")

    updated = (
        supabase.table("teams")
        .update(updates)
        .eq("id", str(team_id))
        .eq("org_id", str(org_id))
        .execute()
        .data
    )
    return TeamResponse(**updated[0])
