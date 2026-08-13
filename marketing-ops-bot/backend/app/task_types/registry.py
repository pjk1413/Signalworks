"""Task type registry — the extensible capability arsenal."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from app.core.models import Bot, Task


@dataclass
class TaskContext:
    bot: Bot
    task: Task
    mode: str  # live | test


@dataclass
class ObservationDraft:
    summary: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class ProposedActionDraft:
    platform: str
    action_type: str
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class TaskResult:
    observations: list[ObservationDraft] = field(default_factory=list)
    proposed_actions: list[ProposedActionDraft] = field(default_factory=list)
    summary: str = ""


TaskHandler = Callable[[TaskContext], TaskResult]


@dataclass(frozen=True)
class TaskType:
    key: str
    name: str
    description: str
    platform: str
    params_schema: dict[str, Any] = field(default_factory=dict)
    # What this task primarily produces (UI hint)
    kind: str = "observation"  # observation | action | both
    handler: TaskHandler | None = field(default=None, compare=False, hash=False)


_REGISTRY: dict[str, TaskType] = {}


def register(task_type: TaskType) -> TaskType:
    if task_type.key in _REGISTRY:
        raise ValueError(f"Task type already registered: {task_type.key}")
    if task_type.handler is None:
        raise ValueError(f"Task type {task_type.key} requires a handler")
    _REGISTRY[task_type.key] = task_type
    return task_type


def get_task_type(key: str) -> TaskType | None:
    _ensure_loaded()
    return _REGISTRY.get(key)


def list_task_types() -> list[TaskType]:
    _ensure_loaded()
    return sorted(_REGISTRY.values(), key=lambda t: t.key)


def require_task_type(key: str) -> TaskType:
    task_type = get_task_type(key)
    if task_type is None:
        raise KeyError(f"Unknown task type: {key}")
    return task_type


def clear_registry() -> None:
    """Test helper."""
    _REGISTRY.clear()
    global _loaded
    _loaded = False


_loaded = False


def _ensure_loaded() -> None:
    global _loaded
    if _loaded:
        return
    # Import side-effect registrations
    from app.task_types import facebook_organic as _facebook_organic  # noqa: F401
    from app.task_types import google_ads as _google_ads  # noqa: F401
    from app.task_types import meta_ads as _meta_ads  # noqa: F401
    from app.task_types import reddit as _reddit  # noqa: F401

    _loaded = True


def task_type_to_dict(tt: TaskType) -> dict[str, Any]:
    return {
        "key": tt.key,
        "name": tt.name,
        "description": tt.description,
        "platform": tt.platform,
        "params_schema": tt.params_schema,
        "kind": tt.kind,
    }
