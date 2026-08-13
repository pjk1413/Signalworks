"""Google Ads task types."""

from __future__ import annotations

from fastapi import HTTPException, status

from app.adapters.google_ads import get_google_ads_adapter
from app.task_types.registry import (
    ObservationDraft,
    ProposedActionDraft,
    TaskContext,
    TaskResult,
    TaskType,
    register,
)


def _account_id(ctx: TaskContext) -> str:
    accounts = ctx.bot.platform_accounts or {}
    ga = accounts.get("google_ads") or {}
    customer_id = ga.get("customer_id") or ga.get("account_id")
    if not customer_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bot is missing platform_accounts.google_ads.customer_id",
        )
    return str(customer_id)


def run_check_performance(ctx: TaskContext) -> TaskResult:
    """Observation-only: spend, CPC, CTR, conversions per campaign."""
    account_id = _account_id(ctx)
    adapter = get_google_ads_adapter()
    metrics = adapter.fetch_metrics(account_id, ctx.task.params)

    totals = metrics.get("totals") or {}
    campaign_count = len(metrics.get("campaigns") or [])
    summary = (
        f"Google Ads performance for {account_id}: "
        f"{campaign_count} campaigns, "
        f"spend=${totals.get('spend', 0)}, "
        f"clicks={totals.get('clicks', 0)}, "
        f"conversions={totals.get('conversions', 0)}"
    )
    if metrics.get("mock"):
        summary = f"[mock] {summary}"

    return TaskResult(
        summary=summary,
        observations=[ObservationDraft(summary=summary, data=metrics)],
    )


def run_propose_budget_shift(ctx: TaskContext) -> TaskResult:
    """Propose reallocating budget from the lowest-ROI campaign to the highest.

    Produces a pending `update_budget` action — never calls execute_action.
    """
    account_id = _account_id(ctx)
    adapter = get_google_ads_adapter()
    metrics = adapter.fetch_metrics(account_id, ctx.task.params)
    campaigns = list(metrics.get("campaigns") or [])
    if len(campaigns) < 2:
        summary = "Not enough campaigns to propose a budget shift"
        return TaskResult(
            summary=summary,
            observations=[ObservationDraft(summary=summary, data=metrics)],
        )

    def roi(c: dict) -> float:
        spend = float(c.get("spend") or 0) or 1.0
        return float(c.get("conversions") or 0) / spend

    ranked = sorted(campaigns, key=roi)
    donor = ranked[0]
    recipient = ranked[-1]
    shift_amount = float(ctx.task.params.get("shift_amount_dollars", 50))
    shift_micros = int(shift_amount * 1_000_000)

    observation_summary = (
        f"Budget shift candidate: move ${shift_amount:.2f}/day from "
        f"{donor['campaign_name']} (ROI={roi(donor):.4f}) to "
        f"{recipient['campaign_name']} (ROI={roi(recipient):.4f})"
    )

    # propose_actions builds the payload list; we never execute here
    proposals = adapter.propose_actions(
        account_id,
        {
            "proposals": [
                {
                    "action_type": "update_budget",
                    "payload": {
                        "from_campaign_id": donor["campaign_id"],
                        "from_campaign_name": donor["campaign_name"],
                        "to_campaign_id": recipient["campaign_id"],
                        "to_campaign_name": recipient["campaign_name"],
                        "amount_dollars": shift_amount,
                        "amount_micros": shift_micros,
                        # budget_id filled when known; mock path tolerates placeholder
                        "budget_id": ctx.task.params.get("budget_id", recipient["campaign_id"]),
                        "direction": "reallocate",
                    },
                }
            ]
        },
    )

    proposed = [
        ProposedActionDraft(
            platform="google_ads",
            action_type=p.get("action_type", "update_budget"),
            payload=p.get("payload") or p,
        )
        for p in proposals
    ]

    return TaskResult(
        summary=observation_summary,
        observations=[
            ObservationDraft(
                summary=observation_summary,
                data={"metrics": metrics, "donor": donor, "recipient": recipient},
            )
        ],
        proposed_actions=proposed,
    )


register(
    TaskType(
        key="google_ads.check_performance",
        name="Check Google Ads performance",
        description="Pull spend, CPC, CTR, and conversions per campaign over a lookback window.",
        platform="google_ads",
        kind="observation",
        params_schema={
            "type": "object",
            "properties": {
                "lookback_days": {
                    "type": "integer",
                    "default": 7,
                    "minimum": 1,
                    "maximum": 90,
                    "description": "Number of days to include in the report",
                }
            },
        },
        handler=run_check_performance,
    )
)

register(
    TaskType(
        key="google_ads.propose_budget_shift",
        name="Propose Google Ads budget shift",
        description="Analyze campaign ROI and propose reallocating daily budget between campaigns.",
        platform="google_ads",
        kind="action",
        params_schema={
            "type": "object",
            "properties": {
                "lookback_days": {"type": "integer", "default": 7, "minimum": 1, "maximum": 90},
                "shift_amount_dollars": {
                    "type": "number",
                    "default": 50,
                    "minimum": 1,
                    "description": "Daily budget dollars to reallocate",
                },
                "budget_id": {
                    "type": "string",
                    "description": "Optional Google Ads campaign budget id for the recipient",
                },
            },
        },
        handler=run_propose_budget_shift,
    )
)
