"""Internal endpoints (Cloud Scheduler / external cron)."""

from __future__ import annotations

import secrets

from fastapi import APIRouter, Header, HTTPException, status

from app.core import schedules as schedules_service
from app.core.config import get_settings
from app.core.models import TickResult

router = APIRouter(prefix="/internal", tags=["internal"])


def _verify_tick_token(x_tick_token: str | None) -> None:
    settings = get_settings()
    expected = settings.internal_tick_token
    provided = x_tick_token or ""

    if not expected:
        # Dev convenience: empty token allows ticks. Set INTERNAL_TICK_TOKEN in prod.
        if settings.app_env == "development":
            return
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="INTERNAL_TICK_TOKEN is not configured",
        )

    if not provided or not secrets.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid tick token",
        )


@router.post("/tick", response_model=TickResult)
def tick(x_tick_token: str | None = Header(default=None, alias="X-Tick-Token")) -> TickResult:
    """Called every 30 minutes by external cron / Cloud Scheduler.

    Loads due rows from the `schedules` collection and runs them.
    """
    _verify_tick_token(x_tick_token)
    return schedules_service.process_tick()
