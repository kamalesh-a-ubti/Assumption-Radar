from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, field_validator

from app.deps import CurrentUser, get_current_user
from app.db import get_supabase
from app.schemas.auth import ManagerSummary, MeResponse, ProfileSummary, RoleSummary

router = APIRouter(prefix="", tags=["auth"])


class CompleteSignupRequest(BaseModel):
    full_name: str
    avatar_url: str | None = None

    @field_validator("full_name")
    @classmethod
    def full_name_required(cls, value: str) -> str:
        clean = value.strip()
        if not clean:
            raise ValueError("Full name cannot be empty")
        return clean


def _load_role(role_id: UUID | None) -> RoleSummary | None:
    if not role_id:
        return None

    supabase = get_supabase()
    role = supabase.table("roles").select("*").eq("id", str(role_id)).maybe_single().execute().data
    if not role:
        return None
    return RoleSummary(**role)


def _load_manager_chain(manager_id: UUID | None) -> list[ManagerSummary]:
    if not manager_id:
        return []

    supabase = get_supabase()
    chain: list[ManagerSummary] = []
    seen: set[str] = set()
    current_id = str(manager_id)

    while current_id and current_id not in seen and len(chain) < 10:
        seen.add(current_id)
        manager = (
            supabase.table("profiles")
            .select("id,email,full_name,role_id,manager_id")
            .eq("id", current_id)
            .maybe_single()
            .execute()
            .data
        )
        if not manager:
            break
        role_name = None
        if manager.get("role_id"):
            role = (
                supabase.table("roles")
                .select("name")
                .eq("id", manager["role_id"])
                .maybe_single()
                .execute()
                .data
            )
            role_name = role.get("name") if role else None
        chain.append(
            ManagerSummary(
                id=manager["id"],
                email=manager.get("email"),
                full_name=manager.get("full_name"),
                role_name=role_name,
            )
        )
        current_id = manager.get("manager_id")

    return chain


@router.get("/me", response_model=MeResponse)
def get_me(user: CurrentUser = Depends(get_current_user)) -> MeResponse:
    profile = ProfileSummary(**user.raw_profile) if user.raw_profile else None
    role = _load_role(user.role_id)
    manager_chain = _load_manager_chain(user.manager_id)
    return MeResponse(
        user_id=user.user_id,
        email=user.email,
        profile=profile,
        role=role,
        permissions=user.permissions,
        manager_chain=manager_chain,
    )


@router.post("/auth/complete-signup", response_model=MeResponse)
def complete_signup(
    payload: CompleteSignupRequest,
    user: CurrentUser = Depends(get_current_user),
) -> MeResponse:
    supabase = get_supabase()
    updated = (
        supabase.table("profiles")
        .update({"full_name": payload.full_name, "avatar_url": payload.avatar_url})
        .eq("id", str(user.user_id))
        .execute()
        .data
    )
    updated_profile = updated[0] if updated else user.raw_profile
    role = _load_role(user.role_id)
    manager_chain = _load_manager_chain(user.manager_id)
    return MeResponse(
        user_id=user.user_id,
        email=user.email,
        profile=ProfileSummary(**updated_profile) if updated_profile else None,
        role=role,
        permissions=user.permissions,
        manager_chain=manager_chain,
    )
