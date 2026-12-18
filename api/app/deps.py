from dataclasses import dataclass
from typing import Any
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request, status
from jwt import InvalidTokenError

from app.config import Settings, get_settings
from app.db import get_supabase


@dataclass
class CurrentUser:
    user_id: UUID
    email: str | None
    org_id: UUID | None
    role_id: UUID | None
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
    except InvalidTokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from exc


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


def get_current_user(request: Request, settings: Settings = Depends(get_settings)) -> CurrentUser:
    token = _get_bearer_token(request)
    payload = _decode_jwt(token, settings)

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token missing subject")

    supabase = get_supabase()
    profile_response = (
        supabase.table("profiles")
        .select("id,email,status,org_id,team_id,role_id,manager_id")
        .eq("id", user_id)
        .maybe_single()
        .execute()
    )

    profile = profile_response.data
    permissions = _load_permissions(profile.get("role_id") if profile else None)

    return CurrentUser(
        user_id=UUID(user_id),
        email=payload.get("email"),
        org_id=UUID(profile["org_id"]) if profile and profile.get("org_id") else None,
        role_id=UUID(profile["role_id"]) if profile and profile.get("role_id") else None,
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
