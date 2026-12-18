from __future__ import annotations

from copy import deepcopy
from uuid import uuid4

import jwt
from fastapi.testclient import TestClient

from app.main import app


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
        self.insert_payload = None
        self.update_payload = None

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

    def insert(self, payload):
        self.insert_payload = payload
        return self

    def update(self, payload):
        self.update_payload = payload
        return self

    def execute(self):
        if self.insert_payload is not None:
            rows = self.database.setdefault(self.table_name, [])
            payload_rows = self.insert_payload if isinstance(self.insert_payload, list) else [self.insert_payload]
            inserted = []
            for payload in payload_rows:
                row = deepcopy(payload)
                rows.append(row)
                inserted.append(row)
            return FakeResult(inserted)

        if self.update_payload is not None:
            rows = self.database.setdefault(self.table_name, [])
            updated = []
            for row in rows:
                matches = True
                for filter_type, column, value in self.filters:
                    if filter_type == "eq" and row.get(column) != value:
                        matches = False
                        break
                    if filter_type == "in" and row.get(column) not in value:
                        matches = False
                        break
                if matches:
                    row.update(self.update_payload)
                    updated.append(deepcopy(row))
            return FakeResult(updated)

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


def test_me_returns_role_and_manager_chain(monkeypatch) -> None:
    user_id = str(uuid4())
    manager_id = str(uuid4())
    role_id = str(uuid4())
    manager_role_id = str(uuid4())
    org_id = str(uuid4())

    fake_db = {
        "profiles": [
            {
                "id": user_id,
                "email": "user@example.com",
                "full_name": "Team Member",
                "status": "active",
                "org_id": org_id,
                "team_id": None,
                "role_id": role_id,
                "manager_id": manager_id,
            },
            {
                "id": manager_id,
                "email": "lead@example.com",
                "full_name": "Team Lead",
                "status": "active",
                "org_id": org_id,
                "team_id": None,
                "role_id": manager_role_id,
                "manager_id": None,
            },
        ],
        "roles": [
            {"id": role_id, "name": "team_member", "description": "Team member", "is_system": True},
            {"id": manager_role_id, "name": "team_lead", "description": "Team lead", "is_system": True},
        ],
        "role_permissions": [
            {"role_id": role_id, "permission": "assumption.check"},
        ],
    }

    fake_supabase = FakeSupabase(fake_db)
    monkeypatch.setattr("app.deps.get_supabase", lambda: fake_supabase)
    monkeypatch.setattr("app.routers.auth.get_supabase", lambda: fake_supabase)
    monkeypatch.setattr("app.routers.rbac.get_supabase", lambda: fake_supabase)

    client = TestClient(app)
    response = client.get("/api/me", headers=_auth_header(user_id))

    assert response.status_code == 200
    body = response.json()
    assert body["profile"]["full_name"] == "Team Member"
    assert body["role"]["name"] == "team_member"
    assert body["permissions"] == ["assumption.check"]
    assert len(body["manager_chain"]) == 1
    assert body["manager_chain"][0]["email"] == "lead@example.com"


def test_admin_users_requires_permission(monkeypatch) -> None:
    user_id = str(uuid4())
    role_id = str(uuid4())
    org_id = str(uuid4())

    fake_db = {
        "profiles": [
            {
                "id": user_id,
                "email": "viewer@example.com",
                "full_name": "Viewer",
                "status": "active",
                "org_id": org_id,
                "team_id": None,
                "role_id": role_id,
                "manager_id": None,
            }
        ],
        "roles": [{"id": role_id, "name": "viewer", "description": "Viewer", "is_system": True}],
        "role_permissions": [],
    }

    fake_supabase = FakeSupabase(fake_db)
    monkeypatch.setattr("app.deps.get_supabase", lambda: fake_supabase)
    monkeypatch.setattr("app.routers.auth.get_supabase", lambda: fake_supabase)
    monkeypatch.setattr("app.routers.rbac.get_supabase", lambda: fake_supabase)

    client = TestClient(app)
    response = client.get("/api/admin/users", headers=_auth_header(user_id))

    assert response.status_code == 403
    assert response.json() == {
        "error": {
            "code": "forbidden",
            "message": "Missing required permission: user.approve",
        }
    }


def test_me_bootstraps_first_admin_when_role_unassigned(monkeypatch) -> None:
    user_id = str(uuid4())
    org_id = str(uuid4())
    admin_role_id = str(uuid4())

    fake_db = {
        "profiles": [
            {
                "id": user_id,
                "email": "founder@example.com",
                "full_name": "Founder",
                "status": "pending",
                "org_id": None,
                "team_id": None,
                "role_id": None,
                "manager_id": None,
            }
        ],
        "organizations": [{"id": org_id}],
        "roles": [],
        "role_permissions": [],
    }

    def fake_seed_system_roles(_: FakeSupabase, target_org_id) -> None:
        fake_db["roles"] = [
            {
                "id": admin_role_id,
                "org_id": str(target_org_id),
                "name": "admin",
                "description": "System role: admin",
                "is_system": True,
            }
        ]
        fake_db["role_permissions"] = [{"role_id": admin_role_id, "permission": "user.assign_role"}]

    fake_supabase = FakeSupabase(fake_db)
    monkeypatch.setattr("app.deps.get_supabase", lambda: fake_supabase)
    monkeypatch.setattr("app.deps.seed_system_roles", fake_seed_system_roles)
    monkeypatch.setattr("app.routers.auth.get_supabase", lambda: fake_supabase)
    monkeypatch.setattr("app.routers.rbac.get_supabase", lambda: fake_supabase)

    client = TestClient(app)
    response = client.get("/api/me", headers=_auth_header(user_id))

    assert response.status_code == 200
    body = response.json()
    assert body["role"]["name"] == "admin"
    assert body["permissions"] == ["user.assign_role"]
    assert body["profile"]["status"] == "active"
    assert body["profile"]["org_id"] == org_id
    assert body["profile"]["role_id"] == admin_role_id
