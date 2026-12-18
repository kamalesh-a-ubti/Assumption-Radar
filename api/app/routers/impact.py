from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.deps import CurrentUser, get_current_user, require_active_user, require_permission
from app.db import get_supabase
from app.schemas.domain import ImpactResponse
from app.services.impact import compute_impact

router = APIRouter(prefix="/impact", tags=["impact"])


@router.get(
    "/{assumption_id}",
    response_model=ImpactResponse,
    dependencies=[Depends(require_permission("impact.view")), Depends(require_active_user)],
)
def get_impact(
    assumption_id: UUID,
    user: CurrentUser = Depends(get_current_user),
) -> ImpactResponse:
    if not user.org_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your account is not associated with an organization",
        )

    try:
        payload, _ = compute_impact(
            supabase=get_supabase(),
            org_id=user.org_id,
            assumption_id=assumption_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return payload


@router.get(
    "/preview/{assumption_id}",
    response_model=ImpactResponse,
    dependencies=[Depends(require_permission("impact.view")), Depends(require_active_user)],
)
def preview_impact(
    assumption_id: UUID,
    user: CurrentUser = Depends(get_current_user),
) -> ImpactResponse:
    if not user.org_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your account is not associated with an organization",
        )

    try:
        payload, _ = compute_impact(
            supabase=get_supabase(),
            org_id=user.org_id,
            assumption_id=assumption_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return payload
