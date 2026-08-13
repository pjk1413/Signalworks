"""Run / observation / action-log / task-type HTTP routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.adapters.registry import list_platforms
from app.core import executor
from app.core.models import Run, RunRequest
from app.task_types.registry import list_task_types, task_type_to_dict

router = APIRouter(tags=["runs"])


@router.get("/api/task-types")
def get_task_types() -> list[dict[str, Any]]:
    return [task_type_to_dict(tt) for tt in list_task_types()]


@router.get("/api/platforms")
def get_platforms() -> list[dict[str, str]]:
    return list_platforms()


@router.post("/api/bots/{bot_id}/run", response_model=list[Run])
def run_bot(bot_id: str, payload: RunRequest | None = None) -> list[Run]:
    mode = (payload or RunRequest()).mode
    return executor.run_bot_tasks(bot_id, mode=mode)


@router.get("/api/runs", response_model=list[Run])
def get_runs(
    bot_id: str | None = Query(default=None),
    date: str | None = Query(default=None, description="UTC date YYYY-MM-DD"),
) -> list[Run]:
    return executor.list_runs(bot_id=bot_id, on_date=date)


@router.get("/api/action-log")
def get_action_log(
    bot_id: str = Query(...),
    date: str | None = Query(default=None, description="UTC date YYYY-MM-DD"),
) -> list[dict[str, Any]]:
    return executor.build_action_log(bot_id=bot_id, on_date=date)
