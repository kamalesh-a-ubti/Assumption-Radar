from fastapi import APIRouter, Depends

from app.deps import CurrentUser, get_current_user
from app.schemas.auth import MeResponse, ProfileSummary

router = APIRouter(prefix="", tags=["auth"])


@router.get("/me", response_model=MeResponse)
def get_me(user: CurrentUser = Depends(get_current_user)) -> MeResponse:
    profile = ProfileSummary(**user.raw_profile) if user.raw_profile else None
    return MeResponse(
        user_id=user.user_id,
        email=user.email,
        profile=profile,
        permissions=user.permissions,
    )
