"""Human approval gate for proposed actions.

This is the only module allowed to call platform `execute_action`.
Task handlers and the run executor must never write to live platforms.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status

from app.adapters.registry import get_adapter
from app.core import bots as bots_service
from app.core import db as db_mod
from app.core.models import ProposedAction, RunMode

logger = logging.getLogger(__name__)

TERMINAL_STATUSES = frozenset({"rejected", "executed", "simulated"})
REVIEWABLE = frozenset({"pending"})


def _now() -> datetime:
    return datetime.now(timezone.utc)


def get_proposed_action(action_id: str) -> ProposedAction:
    snap = db_mod.collection(db_mod.PROPOSED_ACTIONS).document(action_id).get()
    row = db_mod.doc_to_dict(snap)
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposed action not found",
        )
    return ProposedAction.model_validate(row)


def _run_mode(run_id: str) -> RunMode:
    snap = db_mod.collection(db_mod.RUNS).document(run_id).get()
    row = db_mod.doc_to_dict(snap)
    if not row:
        # Fail closed: missing run → treat as test so we never live-write
        logger.warning("Proposed action references missing run %s; forcing test mode", run_id)
        return "test"
    mode = row.get("mode") or "test"
    if mode not in ("live", "test"):
        return "test"
    return mode


def _account_id_for_action(action: ProposedAction) -> str:
    bot = bots_service.get_bot(action.bot_id)
    accounts = bot.platform_accounts or {}
    platform_cfg = accounts.get(action.platform) or {}
    account_id = (
        platform_cfg.get("customer_id")
        or platform_cfg.get("account_id")
        or platform_cfg.get("page_id")
        or platform_cfg.get("username")
    )
    if not account_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Bot is missing platform_accounts.{action.platform} account id",
        )
    return str(account_id)


def reject_action(action_id: str, *, reviewed_by: str = "admin") -> ProposedAction:
    """Mark a pending action as rejected. Never calls a platform."""
    action = get_proposed_action(action_id)
    if action.status not in REVIEWABLE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot reject action in status '{action.status}'",
        )

    now = _now()
    ref = db_mod.collection(db_mod.PROPOSED_ACTIONS).document(action_id)
    ref.update(
        {
            "status": "rejected",
            "reviewed_by": reviewed_by,
            "reviewed_at": now,
        }
    )
    return get_proposed_action(action_id)


def approve_action(action_id: str, *, reviewed_by: str = "admin") -> ProposedAction:
    """Approve a pending action, then run the execute step.

    Live mode → adapter.execute_action (real write path).
    Test mode → never calls the adapter; status becomes 'simulated'.
    """
    action = get_proposed_action(action_id)
    if action.status not in REVIEWABLE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot approve action in status '{action.status}'",
        )

    now = _now()
    ref = db_mod.collection(db_mod.PROPOSED_ACTIONS).document(action_id)
    ref.update(
        {
            "status": "approved",
            "reviewed_by": reviewed_by,
            "reviewed_at": now,
        }
    )

    return _execute_approved_action(action_id)


def _execute_approved_action(action_id: str) -> ProposedAction:
    """Post-approval execute step. Only callable after status is 'approved'."""
    action = get_proposed_action(action_id)
    if action.status != "approved":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Execute requires status 'approved', got '{action.status}'",
        )

    mode = _run_mode(action.run_id)
    now = _now()
    ref = db_mod.collection(db_mod.PROPOSED_ACTIONS).document(action_id)

    if mode == "test":
        result: dict[str, Any] = {
            "simulated": True,
            "mode": "test",
            "platform": action.platform,
            "action_type": action.action_type,
            "payload": action.payload,
            "message": "Test mode — platform write was not sent",
        }
        ref.update(
            {
                "status": "simulated",
                "executed_at": now,
                "result": result,
            }
        )
        return get_proposed_action(action_id)

    # Live mode — the only path that may call adapter.execute_action
    account_id = _account_id_for_action(action)
    adapter = get_adapter(action.platform)
    proposed_payload = {
        "id": action.id,
        "action_type": action.action_type,
        "payload": action.payload,
        "platform": action.platform,
    }
    try:
        result = adapter.execute_action(account_id, proposed_payload)
    except Exception as exc:
        logger.exception("Live execute failed for action %s", action_id)
        # Leave as approved so it can be retried / inspected; surface error
        ref.update(
            {
                "result": {"error": str(exc), "executed": False},
            }
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Platform execute failed: {exc}",
        ) from exc

    ref.update(
        {
            "status": "executed",
            "executed_at": now,
            "result": result if isinstance(result, dict) else {"raw": result},
        }
    )
    return get_proposed_action(action_id)
