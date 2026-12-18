from dataclasses import dataclass
from typing import Any
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request, status
from gotrue.errors import AuthError
from jwt import InvalidTokenError

from app.config import Settings, get_settings
from app.db import get_supabase
from app.services.rbac import seed_system_roles


@dataclass
class CurrentUser:
    user_id: UUID
    email: str | None
    org_id: UUID | None
    team_id: UUID | None
    role_id: UUID | None
    role_name: str | None
    manager_id: UUID | None
    status: str | None
    permissions: list[str]
    raw_profile: dict[str, Any] | None = None


def _get_bearer_token(request: Request) -> str:
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing auth token")

    scheme, _, token = auth_header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid auth header")

    return token


def _decode_jwt(token: str, settings: Settings) -> dict[str, Any]:
    try:
        return jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            options={"verify_aud": False},
        )
    except InvalidTokenError:
        supabase = get_supabase()
        try:
            user_response = supabase.auth.get_user(token)
        except AuthError as exc:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from exc

        user = user_response.user if user_response else None
        if not user or not user.id:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

        return {"sub": user.id, "email": user.email}


def _load_permissions(role_id: str | None) -> list[str]:
    if not role_id:
        return []

    supabase = get_supabase()
    result = (
        supabase.table("role_permissions")
        .select("permission")
        .eq("role_id", role_id)
        .execute()
    )
    rows = result.data or []
    return [row["permission"] for row in rows if row.get("permission")]


def _bootstrap_first_admin_profile(user_id: str, email: str | None, profile: dict[str, Any] | None) -> dict[str, Any] | None:
    if profile and profile.get("org_id") and profile.get("role_id"):
        return profile

    supabase = get_supabase()
    all_profiles = supabase.table("profiles").select("id,role_id").execute().data or []
    if any(row.get("role_id") for row in all_profiles):
        return profile

    if not profile:
        created_profile = (
            supabase.table("profiles")
            .insert({"id": user_id, "email": email, "status": "active"})
            .execute()
            .data
        )
        profile = created_profile[0] if created_profile else None
        if not profile:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to initialize first user profile",
            )

    org_id = profile.get("org_id")
    if not org_id:
        existing_orgs = supabase.table("organizations").select("id").execute().data or []
        if existing_orgs:
            org_id = existing_orgs[0]["id"]
        else:
            created_org = (
                supabase.table("organizations")
                .insert(
                    {
                        "name": "Default Organization",
                        "slug": f"default-org-{user_id[:8]}",
                    }
                )
                .execute()
                .data
            )
            if not created_org:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Failed to create default organization for first admin",
                )
            org_id = created_org[0]["id"]

    seed_system_roles(supabase, UUID(org_id))

    admin_role = (
        supabase.table("roles")
        .select("id")
        .eq("org_id", org_id)
        .eq("name", "admin")
        .maybe_single()
        .execute()
        .data
    )
    if not admin_role:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to resolve admin role for first user",
        )

    updates = {
        "org_id": org_id,
        "role_id": admin_role["id"],
    }
    if profile.get("status") != "active":
        updates["status"] = "active"

    updated_profile = (
        supabase.table("profiles")
        .update(updates)
        .eq("id", user_id)
        .execute()
        .data
    )
    return updated_profile[0] if updated_profile else profile


def get_current_user(request: Request, settings: Settings = Depends(get_settings)) -> CurrentUser:
    token = _get_bearer_token(request)
    payload = _decode_jwt(token, settings)

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token missing subject")

    supabase = get_supabase()
    profile_response = (
        supabase.table("profiles")
        .select("id,email,full_name,status,org_id,team_id,role_id,manager_id")
        .eq("id", user_id)
        .maybe_single()
        .execute()
    )

    profile = _bootstrap_first_admin_profile(user_id, payload.get("email"), profile_response.data)
    role_name = None
    if profile and profile.get("role_id"):
        role_response = (
            supabase.table("roles")
            .select("name")
            .eq("id", profile["role_id"])
            .maybe_single()
            .execute()
        )
        role = role_response.data
        role_name = role.get("name") if role else None

    permissions = _load_permissions(profile.get("role_id") if profile else None)

    return CurrentUser(
        user_id=UUID(user_id),
        email=payload.get("email"),
        org_id=UUID(profile["org_id"]) if profile and profile.get("org_id") else None,
        team_id=UUID(profile["team_id"]) if profile and profile.get("team_id") else None,
        role_id=UUID(profile["role_id"]) if profile and profile.get("role_id") else None,
        role_name=role_name,
        manager_id=UUID(profile["manager_id"]) if profile and profile.get("manager_id") else None,
        status=profile.get("status") if profile else None,
        permissions=permissions,
        raw_profile=profile,
    )


def require_permission(permission: str):
    def dependency(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if permission not in user.permissions:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission}",
            )
        return user

    return dependency


def require_active_user(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if user.status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is not active yet",
        )
    return user


def get_visible_user_ids(user: CurrentUser) -> set[str]:
    if not user.org_id:
        return {str(user.user_id)}

    supabase = get_supabase()
    rows = (
        supabase.table("profiles")
        .select("id,manager_id,team_id")
        .eq("org_id", str(user.org_id))
        .execute()
        .data
        or []
    )

    if user.role_name == "admin":
        return {row["id"] for row in rows if row.get("id")}

    if user.role_name == "delivery_manager":
        children_by_manager: dict[str, list[str]] = {}
        for row in rows:
            row_id = row.get("id")
            manager_id = row.get("manager_id")
            if not row_id or not manager_id:
                continue
            children_by_manager.setdefault(manager_id, []).append(row_id)

        visited: set[str] = {str(user.user_id)}
        queue: list[str] = [str(user.user_id)]
        while queue:
            manager = queue.pop(0)
            for child in children_by_manager.get(manager, []):
                if child in visited:
                    continue
                visited.add(child)
                queue.append(child)
        return visited

    if user.role_name == "team_lead":
        if not user.team_id:
            return {str(user.user_id)}
        team_id = str(user.team_id)
        return {
            row["id"]
            for row in rows
            if row.get("id") and (row.get("team_id") == team_id or row["id"] == str(user.user_id))
        }

    return {str(user.user_id)}
