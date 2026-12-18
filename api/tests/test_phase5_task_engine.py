from __future__ import annotations

from copy import deepcopy
from datetime import date
from uuid import uuid4
from uuid import UUID

from app.services.task_engine import handle_assumption_failed, run_daily_overdue_processing


class FakeResult:
    def __init__(self, data):
        self.data = data


class MutableFakeQuery:
    def __init__(self, database: dict[str, list[dict]], table_name: str):
        self.database = database
        self.table_name = table_name
        self.filters: list[tuple[str, str, object]] = []
        self.columns: list[str] | None = None
        self.single = False
        self.mode = "select"
        self.insert_payload = None
        self.update_payload = None

    def select(self, columns: str):
        self.mode = "select"
        if columns == "*":
            self.columns = None
        else:
            self.columns = [column.strip() for column in columns.split(",")]
        return self

    def insert(self, payload):
        self.mode = "insert"
        self.insert_payload = payload
        return self

    def update(self, payload):
        self.mode = "update"
        self.update_payload = payload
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
        table = self.database.setdefault(self.table_name, [])
        if self.mode == "insert":
            payload = self.insert_payload
            if isinstance(payload, list):
                inserted = []
                for row in payload:
                    cloned = deepcopy(row)
                    if "id" not in cloned:
                        cloned["id"] = str(uuid4())
                    table.append(cloned)
                    inserted.append(cloned)
                return FakeResult(inserted)
            cloned = deepcopy(payload)
            if "id" not in cloned:
                cloned["id"] = str(uuid4())
            table.append(cloned)
            return FakeResult([cloned])

        rows = deepcopy(table)
        for filter_type, column, value in self.filters:
            if filter_type == "eq":
                rows = [row for row in rows if row.get(column) == value]
            if filter_type == "in":
                rows = [row for row in rows if row.get(column) in value]

        if self.mode == "update":
            updated = []
            for idx, row in enumerate(table):
                match = True
                for filter_type, column, value in self.filters:
                    if filter_type == "eq" and row.get(column) != value:
                        match = False
                        break
                    if filter_type == "in" and row.get(column) not in value:
                        match = False
                        break
                if match:
                    table[idx] = {**row, **self.update_payload}
                    updated.append(deepcopy(table[idx]))
            return FakeResult(updated)

        if self.columns is not None:
            rows = [{column: row.get(column) for column in self.columns} for row in rows]

        if self.single:
            return FakeResult(rows[0] if rows else None)
        return FakeResult(rows)


class MutableFakeSupabase:
    def __init__(self, database: dict[str, list[dict]]):
        self.database = database

    def table(self, table_name: str) -> MutableFakeQuery:
        return MutableFakeQuery(self.database, table_name)


def test_handle_assumption_failed_creates_expected_tasks() -> None:
    org_id = str(uuid4())
    actor_id = uuid4()
    assumption_owner = str(uuid4())
    team_lead = str(uuid4())
    delivery_manager = str(uuid4())
    decision_owner = str(uuid4())

    role_lead = str(uuid4())
    role_manager = str(uuid4())
    role_member = str(uuid4())

    assumption = {"id": str(uuid4()), "statement": "Vendor deadline holds", "owner_id": assumption_owner}
    decision_id = str(uuid4())

    db = {
        "decisions": [{"id": decision_id, "org_id": org_id, "title": "Launch date", "owner_id": decision_owner}],
        "roles": [
            {"id": role_lead, "name": "team_lead"},
            {"id": role_manager, "name": "delivery_manager"},
            {"id": role_member, "name": "team_member"},
        ],
        "profiles": [
            {"id": assumption_owner, "org_id": org_id, "manager_id": team_lead, "role_id": role_member},
            {"id": team_lead, "org_id": org_id, "manager_id": delivery_manager, "role_id": role_lead},
            {"id": delivery_manager, "org_id": org_id, "manager_id": None, "role_id": role_manager},
        ],
        "tasks": [],
        "notifications": [],
    }

    supabase = MutableFakeSupabase(db)
    handle_assumption_failed(
        supabase,
        org_id=UUID(org_id),
        assumption=assumption,
        affected_decision_ids=[decision_id],
        actor_id=actor_id,
    )

    titles = [row["title"] for row in db["tasks"]]
    assert any("Review at-risk decision" in title for title in titles)
    assert any("Re-plan around failed assumption" in title for title in titles)
    assert len(db["notifications"]) == len(db["tasks"])


def test_run_daily_overdue_processing_escalates_after_seven_days() -> None:
    org_id = str(uuid4())
    owner_id = str(uuid4())
    manager_id = str(uuid4())
    assumption_id = str(uuid4())

    db = {
        "assumptions": [
            {
                "id": assumption_id,
                "org_id": org_id,
                "statement": "API quota remains sufficient",
                "owner_id": owner_id,
                "next_check_on": "2026-12-01",
                "status": "unchecked",
            }
        ],
        "profiles": [
            {"id": owner_id, "org_id": org_id, "manager_id": manager_id},
            {"id": manager_id, "org_id": org_id, "manager_id": None},
        ],
        "tasks": [],
        "notifications": [],
    }
    supabase = MutableFakeSupabase(db)

    summary = run_daily_overdue_processing(supabase, today=date(2026, 12, 18))

    assert summary["tasks_created"] == 3
    titles = [row["title"] for row in db["tasks"]]
    assert any(title.startswith("Check: ") for title in titles)
    assert any(title.startswith("Overdue check: ") for title in titles)
    assert any(title.startswith("Escalation: overdue check") for title in titles)
