from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, field_validator

from app.constants import PERMISSION_KEYS


class OrganizationBase(BaseModel):
    name: str
    slug: str

    @field_validator("name", "slug")
    @classmethod
    def value_required(cls, value: str) -> str:
        clean = value.strip()
        if not clean:
            raise ValueError("Field cannot be empty")
        return clean


class OrganizationCreate(OrganizationBase):
    pass


class OrganizationUpdate(BaseModel):
    name: str | None = None
    slug: str | None = None


class OrganizationResponse(OrganizationBase):
    id: UUID


class TeamCreate(BaseModel):
    org_id: UUID
    name: str
    lead_id: UUID | None = None

    @field_validator("name")
    @classmethod
    def name_required(cls, value: str) -> str:
        clean = value.strip()
        if not clean:
            raise ValueError("Team name cannot be empty")
        return clean


class TeamUpdate(BaseModel):
    name: str | None = None
    lead_id: UUID | None = None


class TeamResponse(BaseModel):
    id: UUID
    org_id: UUID
    name: str
    lead_id: UUID | None = None


class RoleCreate(BaseModel):
    org_id: UUID | None = None
    name: str
    description: str | None = None
    permissions: list[str] = []

    @field_validator("name")
    @classmethod
    def name_required(cls, value: str) -> str:
        clean = value.strip()
        if not clean:
            raise ValueError("Role name cannot be empty")
        return clean

    @field_validator("permissions")
    @classmethod
    def permission_keys_valid(cls, value: list[str]) -> list[str]:
        invalid = [item for item in value if item not in PERMISSION_KEYS]
        if invalid:
            raise ValueError(f"Unknown permission keys: {', '.join(invalid)}")
        return sorted(set(value))


class RoleUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    permissions: list[str] | None = None

    @field_validator("permissions")
    @classmethod
    def update_permission_keys_valid(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        invalid = [item for item in value if item not in PERMISSION_KEYS]
        if invalid:
            raise ValueError(f"Unknown permission keys: {', '.join(invalid)}")
        return sorted(set(value))


class RoleResponse(BaseModel):
    id: UUID
    org_id: UUID
    name: str
    description: str | None = None
    is_system: bool
    permissions: list[str] = []


class AdminUserResponse(BaseModel):
    id: UUID
    email: str | None = None
    full_name: str | None = None
    status: str
    org_id: UUID | None = None
    team_id: UUID | None = None
    role_id: UUID | None = None
    role_name: str | None = None
    manager_id: UUID | None = None
    manager_email: str | None = None


class AdminUserPatchRequest(BaseModel):
    status: str | None = None
    org_id: UUID | None = None
    team_id: UUID | None = None
    role_id: UUID | None = None
    manager_id: UUID | None = None

    @field_validator("status")
    @classmethod
    def status_valid(cls, value: str | None) -> str | None:
        if value is None:
            return value
        if value not in {"pending", "active", "suspended"}:
            raise ValueError("Status must be one of pending, active, suspended")
        return value
