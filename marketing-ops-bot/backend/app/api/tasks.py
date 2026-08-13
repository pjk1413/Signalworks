"""Task HTTP routes."""

from __future__ import annotations

from fastapi import APIRouter, Response

from app.core import tasks as tasks_service
from app.core.models import Task, TaskCreate, TaskUpdate

router = APIRouter(tags=["tasks"])


@router.post("/api/bots/{bot_id}/tasks", response_model=Task, status_code=201)
def create_task(bot_id: str, payload: TaskCreate) -> Task:
    return tasks_service.create_task(bot_id, payload)


@router.get("/api/bots/{bot_id}/tasks", response_model=list[Task])
def list_tasks(bot_id: str) -> list[Task]:
    return tasks_service.list_tasks(bot_id)


@router.patch("/api/tasks/{task_id}", response_model=Task)
def update_task(task_id: str, payload: TaskUpdate) -> Task:
    return tasks_service.update_task(task_id, payload)


@router.delete("/api/tasks/{task_id}", status_code=204)
def delete_task(task_id: str) -> Response:
    tasks_service.delete_task(task_id)
    return Response(status_code=204)
