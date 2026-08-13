"""Schedule CRUD HTTP routes."""

from __future__ import annotations

from fastapi import APIRouter, Query, Response

from app.core import schedules as schedules_service
from app.core.models import Schedule, ScheduleCreate, ScheduleUpdate

router = APIRouter(prefix="/api/schedules", tags=["schedules"])


@router.post("", response_model=Schedule, status_code=201)
def create_schedule(payload: ScheduleCreate) -> Schedule:
    return schedules_service.create_schedule(payload)


@router.get("", response_model=list[Schedule])
def list_schedules(
    bot_id: str | None = Query(default=None),
    enabled: bool | None = Query(default=None),
) -> list[Schedule]:
    return schedules_service.list_schedules(bot_id=bot_id, enabled=enabled)


@router.get("/{schedule_id}", response_model=Schedule)
def get_schedule(schedule_id: str) -> Schedule:
    return schedules_service.get_schedule(schedule_id)


@router.patch("/{schedule_id}", response_model=Schedule)
def update_schedule(schedule_id: str, payload: ScheduleUpdate) -> Schedule:
    return schedules_service.update_schedule(schedule_id, payload)


@router.delete("/{schedule_id}", status_code=204)
def delete_schedule(schedule_id: str) -> Response:
    schedules_service.delete_schedule(schedule_id)
    return Response(status_code=204)
