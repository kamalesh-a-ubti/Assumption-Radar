from __future__ import annotations

from copy import deepcopy
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.schemas.domain import AssumptionCreate


class FakeResult:
    def __init__(self, data):
        self.data = data


class FakeQuery:
    def __init__(self, database: dict[str, list[dict]], table_name: str):
        self.database = database
        self.table_name = table_name
        self.filters: list[tuple[str, str, object]] = []
        self.columns: list[str] | None = None
        self.single = False

    def select(self, columns: str):
        if columns == "*":
            self.columns = None
        else:
            self.columns = [column.strip() for column in columns.split(",")]
        return self

    def eq(self, column: str, value):
        self.filters.append(("eq", column, value))
        return self

    def in_(self, column: str, values: list[str]):
        self.filters.append(("in", column, values))
        return self

    def maybe_single(self):
        self.single = True
        return self

    def execute(self):
        rows = deepcopy(self.database.get(self.table_name, []))
        for filter_type, column, value in self.filters:
            if filter_type == "eq":
                rows = [row for row in rows if row.get(column) == value]
            if filter_type == "in":
                rows = [row for row in rows if row.get(column) in value]

        if self.columns is not None:
            rows = [{column: row.get(column) for column in self.columns} for row in rows]

        if self.single:
            return FakeResult(rows[0] if rows else None)
        return FakeResult(rows)


class FakeSupabase:
    def __init__(self, database: dict[str, list[dict]]):
        self.database = database

    def table(self, table_name: str) -> FakeQuery:
        return FakeQuery(self.database, table_name)


def _auth_header(user_id: str) -> dict[str, str]:
    token = jwt.encode({"sub": user_id, "email": "user@example.com"}, "test-jwt-secret", algorithm="HS256")
    return {"Authorization": f"Bearer {token}"}


def test_create_decision_requires_permission(monkeypatch) -> None:
    user_id = str(uuid4())
    role_id = str(uuid4())
    org_id = str(uuid4())

    fake_db = {
        "profiles": [
            {
                "id": user_id,
                "email": "member@example.com",
                "full_name": "Member",
                "status": "active",
                "org_id": org_id,
                "team_id": None,
                "role_id": role_id,
                "manager_id": None,
            }
        ],
        "roles": [{"id": role_id, "name": "team_member", "description": "Team member", "is_system": True}],
        "role_permissions": [{"role_id": role_id, "permission": "assumption.check"}],
    }

    fake_supabase = FakeSupabase(fake_db)
    monkeypatch.setattr("app.deps.get_supabase", lambda: fake_supabase)
    monkeypatch.setattr("app.routers.decisions.get_supabase", lambda: fake_supabase)

    client = TestClient(app)
    response = client.post(
        "/api/decisions",
        headers=_auth_header(user_id),
        json={
            "title": "New decision",
            "owner_id": user_id,
            "status": "active",
        },
    )

    assert response.status_code == 403
    assert response.json() == {
        "error": {
            "code": "forbidden",
            "message": "Missing required permission: decision.create",
        }
    }


def test_check_assumption_requires_owner_or_editor(monkeypatch) -> None:
    user_id = str(uuid4())
    assumption_owner_id = str(uuid4())
    role_id = str(uuid4())
    org_id = str(uuid4())
    assumption_id = str(uuid4())

    fake_db = {
        "profiles": [
            {
                "id": user_id,
                "email": "checker@example.com",
                "full_name": "Checker",
                "status": "active",
                "org_id": org_id,
                "team_id": None,
                "role_id": role_id,
                "manager_id": None,
            },
            {
                "id": assumption_owner_id,
                "email": "owner@example.com",
                "full_name": "Owner",
                "status": "active",
                "org_id": org_id,
                "team_id": None,
                "role_id": role_id,
                "manager_id": user_id,
            },
        ],
        "roles": [{"id": role_id, "name": "delivery_manager", "description": "Delivery manager", "is_system": True}],
        "role_permissions": [{"role_id": role_id, "permission": "assumption.check"}],
        "assumptions": [
            {
                "id": assumption_id,
                "org_id": org_id,
                "team_id": None,
                "statement": "Provider keeps SLA",
                "owner_id": assumption_owner_id,
                "evidence_text": None,
                "evidence_url": None,
                "confidence": 3,
                "status": "unchecked",
                "last_checked_at": None,
                "next_check_on": "2026-12-31",
                "failed_at": None,
                "failed_reason": None,
                "created_by": assumption_owner_id,
                "created_at": "2026-12-01T10:00:00+00:00",
                "updated_at": "2026-12-01T10:00:00+00:00",
            }
        ],
    }

    fake_supabase = FakeSupabase(fake_db)
    monkeypatch.setattr("app.deps.get_supabase", lambda: fake_supabase)
    monkeypatch.setattr("app.routers.assumptions.get_supabase", lambda: fake_supabase)

    client = TestClient(app)
    response = client.post(
        f"/api/assumptions/{assumption_id}/check",
        headers=_auth_header(user_id),
        json={"result": "valid", "note": "Still true"},
    )

    assert response.status_code == 403
    assert response.json() == {
        "error": {
            "code": "forbidden",
            "message": "Only the owner or editors can submit checks",
        }
    }


def test_assumption_evidence_url_requires_http_https() -> None:
    with pytest.raises(ValidationError):
        AssumptionCreate(
            statement="SaaS costs stay flat",
            owner_id=uuid4(),
            evidence_url="ftp://example.com/doc",
            confidence=3,
            next_check_on="2026-12-31",
        )
