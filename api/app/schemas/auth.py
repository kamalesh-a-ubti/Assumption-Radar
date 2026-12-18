from typing import Any
from uuid import UUID

from pydantic import BaseModel


class ProfileSummary(BaseModel):
    id: UUID
    email: str | None = None
    full_name: str | None = None
    status: str
    org_id: UUID | None = None
    team_id: UUID | None = None
    role_id: UUID | None = None
    manager_id: UUID | None = None


class RoleSummary(BaseModel):
    id: UUID
    name: str
    description: str | None = None
    is_system: bool = False


class ManagerSummary(BaseModel):
    id: UUID
    email: str | None = None
    full_name: str | None = None
    role_name: str | None = None


class MeResponse(BaseModel):
    user_id: UUID
    email: str | None
    profile: ProfileSummary | None = None
    role: RoleSummary | None = None
    permissions: list[str] = []
    manager_chain: list[ManagerSummary] = []
    metadata: dict[str, Any] = {}
