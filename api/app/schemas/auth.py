from typing import Any
from uuid import UUID

from pydantic import BaseModel


class ProfileSummary(BaseModel):
    id: UUID
    email: str | None = None
    status: str
    org_id: UUID | None = None
    team_id: UUID | None = None
    role_id: UUID | None = None
    manager_id: UUID | None = None


class MeResponse(BaseModel):
    user_id: UUID
    email: str | None
    profile: ProfileSummary | None = None
    permissions: list[str] = []
    metadata: dict[str, Any] = {}
