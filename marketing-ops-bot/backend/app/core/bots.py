"""Bot CRUD against Firestore."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status

from app.core import db as db_mod
from app.core.models import Bot, BotCreate, BotUpdate


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_bot(payload: BotCreate) -> Bot:
    now = _now()
    ref = db_mod.collection(db_mod.BOTS).document()
    data: dict[str, Any] = {
        "name": payload.name,
        "description": payload.description,
        "platform_accounts": payload.platform_accounts,
        "active": payload.active,
        "created_at": now,
        "updated_at": now,
    }
    ref.set(data)
    return Bot(id=ref.id, **data)


def list_bots() -> list[Bot]:
    snaps = db_mod.collection(db_mod.BOTS).stream()
    bots: list[Bot] = []
    for snap in snaps:
        row = db_mod.doc_to_dict(snap)
        if row:
            bots.append(Bot.model_validate(row))
    bots.sort(key=lambda b: (b.name or "").lower())
    return bots


def get_bot(bot_id: str) -> Bot:
    snap = db_mod.collection(db_mod.BOTS).document(bot_id).get()
    row = db_mod.doc_to_dict(snap)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bot not found")
    return Bot.model_validate(row)


def update_bot(bot_id: str, payload: BotUpdate) -> Bot:
    ref = db_mod.collection(db_mod.BOTS).document(bot_id)
    snap = ref.get()
    if not snap.exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bot not found")

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return Bot.model_validate(db_mod.doc_to_dict(snap))

    updates["updated_at"] = _now()
    ref.update(updates)
    return Bot.model_validate(db_mod.doc_to_dict(ref.get()))


def delete_bot(bot_id: str) -> None:
    ref = db_mod.collection(db_mod.BOTS).document(bot_id)
    if not ref.get().exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bot not found")

    from app.core import schedules as schedules_service

    schedules_service.delete_schedules_for_bot(bot_id)

    # Cascade-delete tasks for this bot
    tasks = (
        db_mod.collection(db_mod.TASKS)
        .where("bot_id", "==", bot_id)
        .stream()
    )
    for task_snap in tasks:
        task_snap.reference.delete()

    ref.delete()
