"""Proposed-action review endpoints."""

from __future__ import annotations

from pydantic import BaseModel, Field

from fastapi import APIRouter, Query

from app.core import approvals
from app.core import executor
from app.core.models import ProposedAction

router = APIRouter(prefix="/api/proposed-actions", tags=["proposed-actions"])


class ReviewBody(BaseModel):
    reviewed_by: str = Field(default="admin", min_length=1, max_length=200)


@router.get("", response_model=list[ProposedAction])
def list_proposed_actions(
    status: str | None = Query(default="pending", description="Filter by status; use 'all' for every status"),
    bot_id: str | None = Query(default=None),
) -> list[ProposedAction]:
    status_filter = None if status in (None, "", "all") else status
    return executor.list_proposed_actions(bot_id=bot_id, status_filter=status_filter)


@router.post("/{action_id}/approve", response_model=ProposedAction)
def approve_proposed_action(action_id: str, body: ReviewBody | None = None) -> ProposedAction:
    reviewed_by = (body or ReviewBody()).reviewed_by
    return approvals.approve_action(action_id, reviewed_by=reviewed_by)


@router.post("/{action_id}/reject", response_model=ProposedAction)
def reject_proposed_action(action_id: str, body: ReviewBody | None = None) -> ProposedAction:
    reviewed_by = (body or ReviewBody()).reviewed_by
    return approvals.reject_action(action_id, reviewed_by=reviewed_by)
