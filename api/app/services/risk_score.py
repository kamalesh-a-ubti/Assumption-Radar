from __future__ import annotations

from datetime import date


def calculate_assumption_risk(
    *,
    confidence: int | None,
    next_check_on: date,
    status: str,
    evidence_text: str | None,
    evidence_url: str | None,
    transitive_decision_count: int,
    today: date | None = None,
) -> dict[str, object]:
    reference_date = today or date.today()
    normalized_confidence = confidence if confidence is not None else 3

    confidence_term = 6 - normalized_confidence
    overdue = next_check_on < reference_date
    overdue_term = 3 if overdue else 0
    no_evidence = not (evidence_text and evidence_text.strip()) and not (
        evidence_url and evidence_url.strip()
    )
    evidence_term = 2 if no_evidence else 0
    unchecked_term = 2 if status == "unchecked" else 0
    dependency_term = 1.5 * transitive_decision_count

    score = confidence_term + overdue_term + evidence_term + unchecked_term + dependency_term

    return {
        "score": score,
        "breakdown": {
            "confidence_term": confidence_term,
            "overdue_term": overdue_term,
            "evidence_term": evidence_term,
            "unchecked_term": unchecked_term,
            "dependency_term": dependency_term,
            "transitive_decision_count": transitive_decision_count,
            "overdue": overdue,
            "no_evidence": no_evidence,
        },
        "formula": "risk = (6 - confidence) + (3 if overdue else 0) + (2 if no_evidence else 0) + (2 if unchecked else 0) + 1.5 * transitive_decision_count",
    }
