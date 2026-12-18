from __future__ import annotations

from typing import Any
from uuid import UUID


def write_audit_log(
    supabase: Any,
    *,
    org_id: UUID,
    actor_id: UUID,
    action: str,
    entity_type: str,
    entity_id: UUID | None,
    metadata: dict[str, Any] | None = None,
) -> None:
    supabase.table("audit_log").insert(
        {
            "org_id": str(org_id),
            "actor_id": str(actor_id),
            "action": action,
            "entity_type": entity_type,
            "entity_id": str(entity_id) if entity_id else None,
            "metadata": metadata or {},
        }
    ).execute()
