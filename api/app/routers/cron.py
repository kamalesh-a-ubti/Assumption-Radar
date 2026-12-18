from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException, status

from app.config import get_settings
from app.db import get_supabase
from app.services.task_engine import run_daily_overdue_processing

router = APIRouter(prefix="/cron", tags=["cron"])


@router.post("/daily")
def run_daily_cron(x_cron_secret: str | None = Header(default=None)) -> dict[str, int | str]:
    settings = get_settings()
    if not settings.cron_secret:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="CRON secret is not configured",
        )
    if x_cron_secret != settings.cron_secret:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid cron secret")

    summary = run_daily_overdue_processing(get_supabase())
    return {
        "status": "ok",
        **summary,
    }
