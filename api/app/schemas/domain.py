from __future__ import annotations

from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, field_validator, model_validator


DECISION_STATUSES = {"active", "at_risk", "needs_review", "reversed"}
ASSUMPTION_STATUSES = {"unchecked", "valid", "weak", "failed"}
CHECK_RESULTS = {"valid", "weak", "failed"}
TASK_TYPES = {"check_assumption", "review_decision", "replan", "custom"}
TASK_PRIORITIES = {"low", "medium", "high", "critical"}
TASK_STATUSES = {"todo", "in_progress", "done", "dismissed"}


class DecisionCreate(BaseModel):
    team_id: UUID | None = None
    title: str
    description: str | None = None
    owner_id: UUID
    made_on: date | None = None
    status: str = "active"

    @field_validator("title")
    @classmethod
    def title_required(cls, value: str) -> str:
        clean = value.strip()
        if not clean:
            raise ValueError("Title cannot be empty")
        return clean

    @field_validator("status")
    @classmethod
    def status_valid(cls, value: str) -> str:
        if value not in DECISION_STATUSES:
            raise ValueError("Invalid decision status")
        return value


class DecisionUpdate(BaseModel):
    team_id: UUID | None = None
    title: str | None = None
    description: str | None = None
    owner_id: UUID | None = None
    made_on: date | None = None
    status: str | None = None

    @field_validator("title")
    @classmethod
    def title_non_empty(cls, value: str | None) -> str | None:
        if value is None:
            return None
        clean = value.strip()
        if not clean:
            raise ValueError("Title cannot be empty")
        return clean

    @field_validator("status")
    @classmethod
    def update_status_valid(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value not in DECISION_STATUSES:
            raise ValueError("Invalid decision status")
        return value


class DecisionResponse(BaseModel):
    id: UUID
    org_id: UUID
    team_id: UUID | None = None
    title: str
    description: str | None = None
    owner_id: UUID
    made_on: date | None = None
    status: str
    created_by: UUID | None = None
    created_at: datetime
    updated_at: datetime


class AssumptionCreate(BaseModel):
    team_id: UUID | None = None
    statement: str
    owner_id: UUID
    evidence_text: str | None = None
    evidence_url: str | None = None
    confidence: int | None = None
    status: str = "unchecked"
    next_check_on: date

    @field_validator("statement")
    @classmethod
    def statement_required(cls, value: str) -> str:
        clean = value.strip()
        if not clean:
            raise ValueError("Statement cannot be empty")
        return clean

    @field_validator("evidence_url")
    @classmethod
    def evidence_url_scheme(cls, value: str | None) -> str | None:
        if value is None:
            return None
        url = value.strip()
        if not (url.startswith("http://") or url.startswith("https://")):
            raise ValueError("evidence_url must use http or https")
        return url

    @field_validator("status")
    @classmethod
    def assumption_status_valid(cls, value: str) -> str:
        if value not in ASSUMPTION_STATUSES:
            raise ValueError("Invalid assumption status")
        return value


class AssumptionUpdate(BaseModel):
    team_id: UUID | None = None
    statement: str | None = None
    owner_id: UUID | None = None
    evidence_text: str | None = None
    evidence_url: str | None = None
    confidence: int | None = None
    status: str | None = None
    next_check_on: date | None = None
    failed_reason: str | None = None

    @field_validator("statement")
    @classmethod
    def statement_non_empty(cls, value: str | None) -> str | None:
        if value is None:
            return None
        clean = value.strip()
        if not clean:
            raise ValueError("Statement cannot be empty")
        return clean

    @field_validator("evidence_url")
    @classmethod
    def update_evidence_url_scheme(cls, value: str | None) -> str | None:
        if value is None:
            return None
        url = value.strip()
        if not (url.startswith("http://") or url.startswith("https://")):
            raise ValueError("evidence_url must use http or https")
        return url

    @field_validator("status")
    @classmethod
    def update_assumption_status_valid(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value not in ASSUMPTION_STATUSES:
            raise ValueError("Invalid assumption status")
        return value


class AssumptionResponse(BaseModel):
    id: UUID
    org_id: UUID
    team_id: UUID | None = None
    statement: str
    owner_id: UUID
    evidence_text: str | None = None
    evidence_url: str | None = None
    confidence: int | None = None
    status: str
    last_checked_at: datetime | None = None
    next_check_on: date
    failed_at: datetime | None = None
    failed_reason: str | None = None
    created_by: UUID | None = None
    created_at: datetime
    updated_at: datetime


class DecisionAssumptionAttachRequest(BaseModel):
    assumption_id: UUID | None = None
    new_assumption: AssumptionCreate | None = None

    @model_validator(mode="after")
    @classmethod
    def one_mode_required(cls, model: "DecisionAssumptionAttachRequest"):
        if (model.assumption_id is None and model.new_assumption is None) or (
            model.assumption_id is not None and model.new_assumption is not None
        ):
            raise ValueError("Provide either assumption_id or new_assumption")
        return model


class DecisionDependencyCreateRequest(BaseModel):
    depends_on_decision_id: UUID


class AssumptionCheckRequest(BaseModel):
    result: str
    note: str | None = None
    evidence_url: str | None = None
    next_check_on: date | None = None

    @field_validator("result")
    @classmethod
    def check_result_valid(cls, value: str) -> str:
        if value not in CHECK_RESULTS:
            raise ValueError("Invalid check result")
        return value

    @field_validator("evidence_url")
    @classmethod
    def check_evidence_url_scheme(cls, value: str | None) -> str | None:
        if value is None:
            return None
        url = value.strip()
        if not (url.startswith("http://") or url.startswith("https://")):
            raise ValueError("evidence_url must use http or https")
        return url


class AssumptionCheckResponse(BaseModel):
    id: UUID
    assumption_id: UUID
    checked_by: UUID
    result: str
    note: str | None = None
    evidence_url: str | None = None
    checked_at: datetime


class AssumptionFailRequest(BaseModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def reason_required(cls, value: str) -> str:
        clean = value.strip()
        if not clean:
            raise ValueError("Failure reason cannot be empty")
        return clean


class AssumptionRestoreRequest(BaseModel):
    note: str | None = None
    next_check_on: date | None = None


class ImpactNode(BaseModel):
    id: str
    type: str
    title: str
    status: str
    depth: int
    owner: str | None = None


class ImpactEdge(BaseModel):
    source: str
    target: str
    kind: str


class ImpactSummary(BaseModel):
    decisions_affected: int
    owners_to_notify: int
    max_depth: int


class ImpactResponse(BaseModel):
    assumption: AssumptionResponse
    nodes: list[ImpactNode]
    edges: list[ImpactEdge]
    summary: ImpactSummary


class TaskCreateRequest(BaseModel):
    title: str
    description: str | None = None
    type: str = "custom"
    assignee_id: UUID
    priority: str = "medium"
    due_on: date | None = None
    related_assumption_id: UUID | None = None
    related_decision_id: UUID | None = None

    @field_validator("title")
    @classmethod
    def task_title_required(cls, value: str) -> str:
        clean = value.strip()
        if not clean:
            raise ValueError("Task title cannot be empty")
        return clean

    @field_validator("type")
    @classmethod
    def task_type_valid(cls, value: str) -> str:
        if value not in TASK_TYPES:
            raise ValueError("Invalid task type")
        return value

    @field_validator("priority")
    @classmethod
    def task_priority_valid(cls, value: str) -> str:
        if value not in TASK_PRIORITIES:
            raise ValueError("Invalid task priority")
        return value


class TaskUpdateRequest(BaseModel):
    title: str | None = None
    description: str | None = None
    priority: str | None = None
    status: str | None = None
    due_on: date | None = None

    @field_validator("title")
    @classmethod
    def task_title_non_empty(cls, value: str | None) -> str | None:
        if value is None:
            return None
        clean = value.strip()
        if not clean:
            raise ValueError("Task title cannot be empty")
        return clean

    @field_validator("priority")
    @classmethod
    def task_update_priority_valid(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value not in TASK_PRIORITIES:
            raise ValueError("Invalid task priority")
        return value

    @field_validator("status")
    @classmethod
    def task_status_valid(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value not in TASK_STATUSES:
            raise ValueError("Invalid task status")
        return value


class TaskResponse(BaseModel):
    id: UUID
    org_id: UUID
    title: str
    description: str | None = None
    type: str
    assignee_id: UUID
    assigned_by: UUID | None = None
    related_assumption_id: UUID | None = None
    related_decision_id: UUID | None = None
    priority: str
    status: str
    due_on: date | None = None
    created_at: datetime
    completed_at: datetime | None = None


class NotificationResponse(BaseModel):
    id: UUID
    user_id: UUID
    title: str
    body: str
    link: str | None = None
    read: bool
    created_at: datetime


class AuditLogResponse(BaseModel):
    id: UUID
    org_id: UUID
    actor_id: UUID | None = None
    action: str
    entity_type: str
    entity_id: UUID | None = None
    metadata: dict[str, Any]
    created_at: datetime
