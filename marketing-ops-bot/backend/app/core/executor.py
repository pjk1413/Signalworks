"""Task executor — run → observations / proposed_actions.

Safety invariant: this module never calls platform write APIs.
Proposed actions are always persisted with status "pending".
Approval + execute live in `app.core.approvals`.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status

from app.core import bots as bots_service
from app.core import db as db_mod
from app.core import tasks as tasks_service
from app.core.models import Bot, Observation, ProposedAction, Run, RunMode, Task
from app.task_types.registry import TaskContext, require_task_type

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def run_bot_tasks(
    bot_id: str,
    *,
    mode: RunMode = "test",
    task_ids: list[str] | None = None,
) -> list[Run]:
    """Run enabled tasks for a bot (or an explicit subset)."""
    bot = bots_service.get_bot(bot_id)
    tasks = tasks_service.list_tasks(bot_id)
    if task_ids is not None:
        wanted = set(task_ids)
        tasks = [t for t in tasks if t.id in wanted]
    else:
        tasks = [t for t in tasks if t.enabled]

    if not tasks:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No enabled tasks to run",
        )

    return [run_single_task(bot, task, mode=mode) for task in tasks]


def run_single_task(bot: Bot, task: Task, *, mode: RunMode = "test") -> Run:
    started = _now()
    run_ref = db_mod.collection(db_mod.RUNS).document()
    run_data: dict[str, Any] = {
        "bot_id": bot.id,
        "task_id": task.id,
        "started_at": started,
        "finished_at": None,
        "mode": mode,
        "status": "error",
        "summary": "",
    }
    run_ref.set(run_data)

    try:
        task_type = require_task_type(task.task_type_key)
    except KeyError as exc:
        finished = _now()
        run_data.update(
            {
                "finished_at": finished,
                "status": "error",
                "summary": str(exc),
            }
        )
        run_ref.update({"finished_at": finished, "status": "error", "summary": str(exc)})
        return Run(id=run_ref.id, **run_data)

    assert task_type.handler is not None
    ctx = TaskContext(bot=bot, task=task, mode=mode)

    try:
        result = task_type.handler(ctx)
    except HTTPException as exc:
        finished = _now()
        summary = f"Error: {exc.detail}"
        run_ref.update({"finished_at": finished, "status": "error", "summary": summary})
        raise
    except Exception as exc:
        logger.exception("Task %s failed for bot %s", task.id, bot.id)
        finished = _now()
        summary = f"Error: {exc}"
        run_ref.update({"finished_at": finished, "status": "error", "summary": summary})
        run_data.update({"finished_at": finished, "status": "error", "summary": summary})
        return Run(id=run_ref.id, **run_data)

    # Persist observations immediately (no approval)
    for obs in result.observations:
        obs_ref = db_mod.collection(db_mod.OBSERVATIONS).document()
        obs_ref.set(
            {
                "run_id": run_ref.id,
                "bot_id": bot.id,
                "task_id": task.id,
                "summary": obs.summary,
                "data": obs.data,
                "created_at": _now(),
            }
        )

    # Persist proposed actions as pending — never execute here
    for action in result.proposed_actions:
        action_ref = db_mod.collection(db_mod.PROPOSED_ACTIONS).document()
        action_ref.set(
            {
                "run_id": run_ref.id,
                "bot_id": bot.id,
                "task_id": task.id,
                "platform": action.platform,
                "action_type": action.action_type,
                "payload": action.payload,
                "status": "pending",
                "created_at": _now(),
                "reviewed_by": None,
                "reviewed_at": None,
                "executed_at": None,
                "result": None,
            }
        )

    finished = _now()
    summary = result.summary or f"Ran {task.task_type_key}"
    run_ref.update({"finished_at": finished, "status": "success", "summary": summary})
    run_data.update({"finished_at": finished, "status": "success", "summary": summary})
    return Run(id=run_ref.id, **run_data)


def list_runs(*, bot_id: str | None = None, on_date: str | None = None) -> list[Run]:
    """List runs, optionally filtered by bot and calendar date (UTC YYYY-MM-DD)."""
    if bot_id:
        snaps = db_mod.collection(db_mod.RUNS).where("bot_id", "==", bot_id).stream()
    else:
        snaps = db_mod.collection(db_mod.RUNS).stream()

    runs: list[Run] = []
    for snap in snaps:
        row = db_mod.doc_to_dict(snap)
        if not row:
            continue
        if on_date and not _same_date(row.get("started_at"), on_date):
            continue
        runs.append(Run.model_validate(row))

    runs.sort(key=lambda r: r.started_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    return runs


def list_observations(*, bot_id: str | None = None, run_id: str | None = None, on_date: str | None = None) -> list[Observation]:
    if run_id:
        snaps = db_mod.collection(db_mod.OBSERVATIONS).where("run_id", "==", run_id).stream()
    elif bot_id:
        snaps = db_mod.collection(db_mod.OBSERVATIONS).where("bot_id", "==", bot_id).stream()
    else:
        snaps = db_mod.collection(db_mod.OBSERVATIONS).stream()

    items: list[Observation] = []
    for snap in snaps:
        row = db_mod.doc_to_dict(snap)
        if not row:
            continue
        if on_date and not _same_date(row.get("created_at"), on_date):
            continue
        items.append(Observation.model_validate(row))

    items.sort(key=lambda o: o.created_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    return items


def list_proposed_actions(
    *,
    bot_id: str | None = None,
    status_filter: str | None = None,
    on_date: str | None = None,
) -> list[ProposedAction]:
    if bot_id:
        snaps = db_mod.collection(db_mod.PROPOSED_ACTIONS).where("bot_id", "==", bot_id).stream()
    elif status_filter:
        snaps = (
            db_mod.collection(db_mod.PROPOSED_ACTIONS)
            .where("status", "==", status_filter)
            .stream()
        )
    else:
        snaps = db_mod.collection(db_mod.PROPOSED_ACTIONS).stream()

    items: list[ProposedAction] = []
    for snap in snaps:
        row = db_mod.doc_to_dict(snap)
        if not row:
            continue
        if status_filter and row.get("status") != status_filter:
            continue
        if on_date and not _same_date(row.get("created_at"), on_date):
            continue
        items.append(ProposedAction.model_validate(row))

    items.sort(key=lambda a: a.created_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    return items


def build_action_log(*, bot_id: str, on_date: str | None = None) -> list[dict[str, Any]]:
    """Combined time-ordered view of runs, observations, and proposed actions."""
    entries: list[dict[str, Any]] = []

    for run in list_runs(bot_id=bot_id, on_date=on_date):
        entries.append(
            {
                "kind": "run",
                "id": run.id,
                "bot_id": run.bot_id,
                "task_id": run.task_id,
                "timestamp": run.started_at,
                "summary": run.summary,
                "data": {
                    "mode": run.mode,
                    "status": run.status,
                    "finished_at": run.finished_at,
                },
            }
        )

    for obs in list_observations(bot_id=bot_id, on_date=on_date):
        entries.append(
            {
                "kind": "observation",
                "id": obs.id,
                "bot_id": obs.bot_id,
                "task_id": obs.task_id,
                "run_id": obs.run_id,
                "timestamp": obs.created_at,
                "summary": obs.summary,
                "data": obs.data,
            }
        )

    for action in list_proposed_actions(bot_id=bot_id, on_date=on_date):
        entries.append(
            {
                "kind": "proposed_action",
                "id": action.id,
                "bot_id": action.bot_id,
                "task_id": action.task_id,
                "run_id": action.run_id,
                "timestamp": action.created_at,
                "summary": f"{action.action_type} ({action.status})",
                "data": {
                    "platform": action.platform,
                    "action_type": action.action_type,
                    "payload": action.payload,
                    "status": action.status,
                    "result": action.result,
                },
            }
        )

    entries.sort(
        key=lambda e: e["timestamp"] or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return entries


def _same_date(value: Any, on_date: str) -> bool:
    if value is None:
        return False
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).date().isoformat() == on_date
    text = str(value)
    return text[:10] == on_date
