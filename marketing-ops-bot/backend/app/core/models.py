"""Shared Pydantic models for API request/response shapes."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: str = "marketing-ops-bot"
    env: str | None = None


# --- Bots (used from step 2 onward) ---

class BotCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    platform_accounts: dict[str, Any] = Field(default_factory=dict)
    active: bool = True


class BotUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    platform_accounts: dict[str, Any] | None = None
    active: bool | None = None


class Bot(BaseModel):
    id: str
    name: str
    description: str = ""
    platform_accounts: dict[str, Any] = Field(default_factory=dict)
    active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


# --- Tasks ---

class TaskCreate(BaseModel):
    task_type_key: str
    params: dict[str, Any] = Field(default_factory=dict)
    schedule: str = "0 */6 * * *"  # every 6 hours by default
    enabled: bool = True


class TaskUpdate(BaseModel):
    task_type_key: str | None = None
    params: dict[str, Any] | None = None
    schedule: str | None = None
    enabled: bool | None = None


class Task(BaseModel):
    id: str
    bot_id: str
    task_type_key: str
    params: dict[str, Any] = Field(default_factory=dict)
    schedule: str
    enabled: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


# --- Runs / observations / proposed actions (stubs for later steps) ---

RunMode = Literal["live", "test"]
RunStatus = Literal["success", "error"]
ActionStatus = Literal["pending", "approved", "rejected", "executed", "simulated"]


class RunRequest(BaseModel):
    mode: RunMode = "test"


class Run(BaseModel):
    id: str
    bot_id: str
    task_id: str
    started_at: datetime | None = None
    finished_at: datetime | None = None
    mode: RunMode
    status: RunStatus
    summary: str = ""


class Observation(BaseModel):
    id: str
    run_id: str
    bot_id: str
    task_id: str
    summary: str
    data: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime | None = None


class ProposedAction(BaseModel):
    id: str
    run_id: str
    bot_id: str
    task_id: str
    platform: str
    action_type: str
    payload: dict[str, Any] = Field(default_factory=dict)
    status: ActionStatus = "pending"
    created_at: datetime | None = None
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    executed_at: datetime | None = None
    result: dict[str, Any] | None = None


# --- Schedules (30-minute slots; source of truth for *when* to run) ---

class ScheduleCreate(BaseModel):
    bot_id: str
    task_id: str
    every_n_slots: int = Field(default=1, ge=1, le=336)  # 1=30m … 336=7 days
    mode: RunMode = "test"
    enabled: bool = True
    label: str = ""
    next_run_at: datetime | None = None  # default: now (due on next tick)


class ScheduleUpdate(BaseModel):
    every_n_slots: int | None = Field(default=None, ge=1, le=336)
    mode: RunMode | None = None
    enabled: bool | None = None
    label: str | None = None
    next_run_at: datetime | None = None


class Schedule(BaseModel):
    id: str
    bot_id: str
    task_id: str
    every_n_slots: int
    mode: RunMode = "test"
    enabled: bool = True
    label: str = ""
    next_run_at: datetime | None = None
    last_run_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class TickResult(BaseModel):
    checked_at: datetime
    due_count: int
    ran: list[dict[str, Any]] = Field(default_factory=list)
    skipped: list[dict[str, Any]] = Field(default_factory=list)
    errors: list[dict[str, Any]] = Field(default_factory=list)
