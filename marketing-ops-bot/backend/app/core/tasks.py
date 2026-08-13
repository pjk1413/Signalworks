"""Task CRUD against Firestore."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status

from app.core import bots as bots_service
from app.core import db as db_mod
from app.core.models import Task, TaskCreate, TaskUpdate
from app.task_types.registry import get_task_type


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _validate_task_type_key(key: str) -> None:
    if get_task_type(key) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown task_type_key: {key}",
        )


def create_task(bot_id: str, payload: TaskCreate) -> Task:
    # Ensure parent bot exists
    bots_service.get_bot(bot_id)
    _validate_task_type_key(payload.task_type_key)

    now = _now()
    ref = db_mod.collection(db_mod.TASKS).document()
    data: dict[str, Any] = {
        "bot_id": bot_id,
        "task_type_key": payload.task_type_key,
        "params": payload.params,
        "schedule": payload.schedule,
        "enabled": payload.enabled,
        "created_at": now,
        "updated_at": now,
    }
    ref.set(data)
    return Task(id=ref.id, **data)


def list_tasks(bot_id: str) -> list[Task]:
    bots_service.get_bot(bot_id)
    snaps = (
        db_mod.collection(db_mod.TASKS)
        .where("bot_id", "==", bot_id)
        .stream()
    )
    tasks: list[Task] = []
    for snap in snaps:
        row = db_mod.doc_to_dict(snap)
        if row:
            tasks.append(Task.model_validate(row))
    tasks.sort(key=lambda t: t.task_type_key)
    return tasks


def get_task(task_id: str) -> Task:
    snap = db_mod.collection(db_mod.TASKS).document(task_id).get()
    row = db_mod.doc_to_dict(snap)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    return Task.model_validate(row)


def update_task(task_id: str, payload: TaskUpdate) -> Task:
    ref = db_mod.collection(db_mod.TASKS).document(task_id)
    snap = ref.get()
    if not snap.exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return Task.model_validate(db_mod.doc_to_dict(snap))

    if "task_type_key" in updates:
        _validate_task_type_key(updates["task_type_key"])

    updates["updated_at"] = _now()
    ref.update(updates)
    return Task.model_validate(db_mod.doc_to_dict(ref.get()))


def delete_task(task_id: str) -> None:
    ref = db_mod.collection(db_mod.TASKS).document(task_id)
    if not ref.get().exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    from app.core import schedules as schedules_service

    schedules_service.delete_schedules_for_task(task_id)
    ref.delete()
