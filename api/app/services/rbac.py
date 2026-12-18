from __future__ import annotations

from typing import Any
from uuid import UUID

from app.constants import SYSTEM_ROLE_PERMISSIONS


def seed_system_roles(supabase: Any, org_id: UUID) -> None:
    role_ids: dict[str, str] = {}

    for role_name in SYSTEM_ROLE_PERMISSIONS:
        existing = (
            supabase.table("roles")
            .select("id")
            .eq("org_id", str(org_id))
            .eq("name", role_name)
            .maybe_single()
            .execute()
            .data
        )
        if existing:
            role_ids[role_name] = existing["id"]
            continue

        created = (
            supabase.table("roles")
            .insert(
                {
                    "org_id": str(org_id),
                    "name": role_name,
                    "description": f"System role: {role_name.replace('_', ' ')}",
                    "is_system": True,
                }
            )
            .execute()
            .data
        )
        if created:
            role_ids[role_name] = created[0]["id"]

    for role_name, permissions in SYSTEM_ROLE_PERMISSIONS.items():
        role_id = role_ids.get(role_name)
        if not role_id:
            continue

        (
            supabase.table("role_permissions")
            .delete()
            .eq("role_id", role_id)
            .execute()
        )
        if permissions:
            (
                supabase.table("role_permissions")
                .insert([{"role_id": role_id, "permission": p} for p in permissions])
                .execute()
            )

