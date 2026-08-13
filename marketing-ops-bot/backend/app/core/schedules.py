"""Schedule CRUD and the 30-minute tick processor.

External cron (every 30 minutes) calls POST /internal/tick.
Due rows live in the `schedules` collection — editable via API or any Firestore UI.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, status

from app.core import bots as bots_service
from app.core import db as db_mod
from app.core import executor
from app.core import tasks as tasks_service
from app.core.models import (
    RunMode,
    Schedule,
    ScheduleCreate,
    ScheduleUpdate,
    TickResult,
)

logger = logging.getLogger(__name__)

SLOT = timedelta(minutes=db_mod.SCHEDULE_SLOT_MINUTES)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def align_to_slot(dt: datetime) -> datetime:
    """Floor a timestamp to the previous 30-minute UTC boundary."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    minute = 0 if dt.minute < 30 else 30
    return dt.replace(minute=minute, second=0, microsecond=0)


def advance_next_run(from_time: datetime, every_n_slots: int) -> datetime:
    """Next run = aligned(from_time) + every_n_slots * 30 minutes."""
    base = align_to_slot(from_time)
    return base + (SLOT * max(1, every_n_slots))


def create_schedule(payload: ScheduleCreate) -> Schedule:
    bots_service.get_bot(payload.bot_id)
    task = tasks_service.get_task(payload.task_id)
    if task.bot_id != payload.bot_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="task_id does not belong to bot_id",
        )

    now = _now()
    next_run = payload.next_run_at or now
    if next_run.tzinfo is None:
        next_run = next_run.replace(tzinfo=timezone.utc)

    ref = db_mod.collection(db_mod.SCHEDULES).document()
    data: dict[str, Any] = {
        "bot_id": payload.bot_id,
        "task_id": payload.task_id,
        "every_n_slots": payload.every_n_slots,
        "mode": payload.mode,
        "enabled": payload.enabled,
        "label": payload.label,
        "next_run_at": next_run,
        "last_run_at": None,
        "created_at": now,
        "updated_at": now,
    }
    ref.set(data)
    return Schedule(id=ref.id, **data)


def list_schedules(
    *,
    bot_id: str | None = None,
    enabled: bool | None = None,
) -> list[Schedule]:
    snaps = db_mod.collection(db_mod.SCHEDULES).stream()
    items: list[Schedule] = []
    for snap in snaps:
        row = db_mod.doc_to_dict(snap)
        if not row:
            continue
        if bot_id is not None and row.get("bot_id") != bot_id:
            continue
        if enabled is not None and bool(row.get("enabled")) != enabled:
            continue
        items.append(Schedule.model_validate(row))
    items.sort(key=lambda s: s.next_run_at or datetime.max.replace(tzinfo=timezone.utc))
    return items


def get_schedule(schedule_id: str) -> Schedule:
    snap = db_mod.collection(db_mod.SCHEDULES).document(schedule_id).get()
    row = db_mod.doc_to_dict(snap)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found")
    return Schedule.model_validate(row)


def update_schedule(schedule_id: str, payload: ScheduleUpdate) -> Schedule:
    ref = db_mod.collection(db_mod.SCHEDULES).document(schedule_id)
    snap = ref.get()
    if not snap.exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found")

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return Schedule.model_validate(db_mod.doc_to_dict(snap))

    if "next_run_at" in updates and updates["next_run_at"] is not None:
        nr = updates["next_run_at"]
        if isinstance(nr, datetime) and nr.tzinfo is None:
            updates["next_run_at"] = nr.replace(tzinfo=timezone.utc)

    updates["updated_at"] = _now()
    ref.update(updates)
    return Schedule.model_validate(db_mod.doc_to_dict(ref.get()))


def delete_schedule(schedule_id: str) -> None:
    ref = db_mod.collection(db_mod.SCHEDULES).document(schedule_id)
    if not ref.get().exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found")
    ref.delete()


def delete_schedules_for_bot(bot_id: str) -> int:
    count = 0
    for snap in db_mod.collection(db_mod.SCHEDULES).where("bot_id", "==", bot_id).stream():
        snap.reference.delete()
        count += 1
    return count


def delete_schedules_for_task(task_id: str) -> int:
    count = 0
    for snap in db_mod.collection(db_mod.SCHEDULES).where("task_id", "==", task_id).stream():
        snap.reference.delete()
        count += 1
    return count


def list_due_schedules(*, now: datetime | None = None) -> list[Schedule]:
    """Enabled schedules whose next_run_at is at or before now."""
    now = now or _now()
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    due: list[Schedule] = []
    for sched in list_schedules(enabled=True):
        if sched.next_run_at is None:
            due.append(sched)
            continue
        next_at = sched.next_run_at
        if next_at.tzinfo is None:
            next_at = next_at.replace(tzinfo=timezone.utc)
        if next_at <= now:
            due.append(sched)
    return due


def _mark_advanced(schedule: Schedule, *, ran_at: datetime) -> Schedule:
    next_at = advance_next_run(ran_at, schedule.every_n_slots)
    ref = db_mod.collection(db_mod.SCHEDULES).document(schedule.id)
    ref.update(
        {
            "last_run_at": ran_at,
            "next_run_at": next_at,
            "updated_at": ran_at,
        }
    )
    return get_schedule(schedule.id)


def process_tick(*, now: datetime | None = None) -> TickResult:
    """Run all due schedules, then advance each next_run_at by every_n_slots * 30m."""
    now = now or _now()
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    due = list_due_schedules(now=now)
    result = TickResult(checked_at=now, due_count=len(due))

    for sched in due:
        try:
            bot = bots_service.get_bot(sched.bot_id)
            if not bot.active:
                result.skipped.append(
                    {
                        "schedule_id": sched.id,
                        "reason": "bot_inactive",
                        "bot_id": sched.bot_id,
                    }
                )
                _mark_advanced(sched, ran_at=now)
                continue

            task = tasks_service.get_task(sched.task_id)
            if not task.enabled:
                result.skipped.append(
                    {
                        "schedule_id": sched.id,
                        "reason": "task_disabled",
                        "task_id": sched.task_id,
                    }
                )
                _mark_advanced(sched, ran_at=now)
                continue

            mode: RunMode = sched.mode if sched.mode in ("live", "test") else "test"
            run = executor.run_single_task(bot, task, mode=mode)
            _mark_advanced(sched, ran_at=now)
            result.ran.append(
                {
                    "schedule_id": sched.id,
                    "run_id": run.id,
                    "bot_id": bot.id,
                    "task_id": task.id,
                    "mode": mode,
                    "status": run.status,
                    "summary": run.summary,
                }
            )
        except Exception as exc:
            logger.exception("Tick failed for schedule %s", sched.id)
            # Still advance to avoid hot-looping a broken schedule every tick.
            try:
                _mark_advanced(sched, ran_at=now)
            except Exception:
                logger.exception("Failed to advance schedule %s after error", sched.id)
            result.errors.append(
                {
                    "schedule_id": sched.id,
                    "bot_id": sched.bot_id,
                    "task_id": sched.task_id,
                    "error": str(exc),
                }
            )

    return result
