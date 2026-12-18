from __future__ import annotations

from datetime import date
from uuid import uuid4

from app.services.impact import build_impact_payload, compute_affected_depths
from app.services.risk_score import calculate_assumption_risk


def test_compute_affected_depths_handles_cycles_and_depth() -> None:
    decision_a = str(uuid4())
    decision_b = str(uuid4())
    decision_c = str(uuid4())
    decision_d = str(uuid4())

    dependencies = [
        {"decision_id": decision_b, "depends_on_decision_id": decision_a},
        {"decision_id": decision_c, "depends_on_decision_id": decision_b},
        {"decision_id": decision_b, "depends_on_decision_id": decision_c},
        {"decision_id": decision_d, "depends_on_decision_id": decision_c},
    ]

    depths = compute_affected_depths([decision_a], dependencies)

    assert depths[decision_a] == 1
    assert depths[decision_b] == 2
    assert depths[decision_c] == 3
    assert depths[decision_d] == 4
    assert len(depths) == 4


def test_build_impact_payload_contains_expected_summary() -> None:
    assumption_id = str(uuid4())
    owner_a = str(uuid4())
    owner_b = str(uuid4())

    decision_1 = str(uuid4())
    decision_2 = str(uuid4())
    decision_3 = str(uuid4())

    assumption = {
        "id": assumption_id,
        "org_id": str(uuid4()),
        "team_id": None,
        "statement": "Vendor ships by date",
        "owner_id": owner_a,
        "evidence_text": None,
        "evidence_url": None,
        "confidence": 2,
        "status": "failed",
        "last_checked_at": None,
        "next_check_on": "2026-12-20",
        "failed_at": "2026-12-10T10:00:00+00:00",
        "failed_reason": "Delay confirmed",
        "created_by": owner_a,
        "created_at": "2026-12-01T10:00:00+00:00",
        "updated_at": "2026-12-10T10:00:00+00:00",
    }

    decision_rows = [
        {
            "id": decision_1,
            "org_id": assumption["org_id"],
            "team_id": None,
            "title": "Launch date",
            "description": None,
            "owner_id": owner_a,
            "made_on": "2026-12-01",
            "status": "at_risk",
            "created_by": owner_a,
            "created_at": "2026-12-01T10:00:00+00:00",
            "updated_at": "2026-12-10T10:00:00+00:00",
        },
        {
            "id": decision_2,
            "org_id": assumption["org_id"],
            "team_id": None,
            "title": "Marketing freeze",
            "description": None,
            "owner_id": owner_b,
            "made_on": "2026-12-02",
            "status": "at_risk",
            "created_by": owner_b,
            "created_at": "2026-12-02T10:00:00+00:00",
            "updated_at": "2026-12-10T10:00:00+00:00",
        },
        {
            "id": decision_3,
            "org_id": assumption["org_id"],
            "team_id": None,
            "title": "Support roster",
            "description": None,
            "owner_id": owner_b,
            "made_on": "2026-12-03",
            "status": "at_risk",
            "created_by": owner_b,
            "created_at": "2026-12-03T10:00:00+00:00",
            "updated_at": "2026-12-10T10:00:00+00:00",
        },
    ]
    dependencies = [
        {"decision_id": decision_2, "depends_on_decision_id": decision_1},
        {"decision_id": decision_3, "depends_on_decision_id": decision_2},
    ]

    payload = build_impact_payload(
        assumption=assumption,
        decision_rows=decision_rows,
        direct_decision_ids=[decision_1],
        decision_dependencies=dependencies,
    )

    assert payload.summary.decisions_affected == 3
    assert payload.summary.max_depth == 3
    assert payload.summary.owners_to_notify == 2
    assert len(payload.nodes) == 4
    assert any(edge.kind == "supports" for edge in payload.edges)
    assert sum(1 for edge in payload.edges if edge.kind == "depends_on") == 2


def test_calculate_assumption_risk_returns_breakdown() -> None:
    result = calculate_assumption_risk(
        confidence=2,
        next_check_on=date(2026, 12, 1),
        status="unchecked",
        evidence_text=None,
        evidence_url=None,
        transitive_decision_count=4,
        today=date(2026, 12, 18),
    )

    assert result["score"] == 17.0
    breakdown = result["breakdown"]
    assert breakdown["confidence_term"] == 4
    assert breakdown["overdue_term"] == 3
    assert breakdown["evidence_term"] == 2
    assert breakdown["unchecked_term"] == 2
    assert breakdown["dependency_term"] == 6.0
    assert breakdown["transitive_decision_count"] == 4
