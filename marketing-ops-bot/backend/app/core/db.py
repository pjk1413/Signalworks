"""Firestore client and collection helpers."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from google.cloud import firestore

from app.core.config import get_settings

# Collection names
BOTS = "bots"
TASKS = "tasks"
RUNS = "runs"
OBSERVATIONS = "observations"
PROPOSED_ACTIONS = "proposed_actions"
SCHEDULES = "schedules"

# External cron should hit /internal/tick on this cadence.
SCHEDULE_SLOT_MINUTES = 30



@lru_cache
def get_db() -> firestore.Client:
    settings = get_settings()
    return firestore.Client(
        project=settings.gcp_project_id,
        database=settings.firestore_database,
    )


def collection(name: str) -> firestore.CollectionReference:
    return get_db().collection(name)


def doc_to_dict(snapshot: firestore.DocumentSnapshot) -> dict[str, Any] | None:
    if not snapshot.exists:
        return None
    data = snapshot.to_dict() or {}
    data["id"] = snapshot.id
    return data
