"""Meta Ads task types."""

from __future__ import annotations

from fastapi import HTTPException, status

from app.adapters.meta_ads import get_meta_ads_adapter
from app.core import ai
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
    meta = accounts.get("meta_ads") or {}
    account_id = meta.get("account_id") or meta.get("ad_account_id") or meta.get("customer_id")
    if not account_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bot is missing platform_accounts.meta_ads.account_id",
        )
    return str(account_id)


def run_check_performance(ctx: TaskContext) -> TaskResult:
    account_id = _account_id(ctx)
    adapter = get_meta_ads_adapter()
    metrics = adapter.fetch_metrics(account_id, ctx.task.params)
    totals = metrics.get("totals") or {}
    summary = (
        f"Meta Ads performance for {account_id}: "
        f"{len(metrics.get('campaigns') or [])} campaigns, "
        f"spend=${totals.get('spend', 0)}, conversions={totals.get('conversions', 0)}"
    )
    if metrics.get("mock"):
        summary = f"[mock] {summary}"
    return TaskResult(
        summary=summary,
        observations=[ObservationDraft(summary=summary, data=metrics)],
    )


def run_propose_pause_underperforming(ctx: TaskContext) -> TaskResult:
    account_id = _account_id(ctx)
    adapter = get_meta_ads_adapter()
    metrics = adapter.fetch_metrics(account_id, ctx.task.params)
    min_conversions = float(ctx.task.params.get("min_conversions", 10))
    max_cpc = float(ctx.task.params.get("max_cpc", 1.0))
    min_spend = float(ctx.task.params.get("min_spend", 100))

    under = []
    for c in metrics.get("campaigns") or []:
        if float(c.get("spend") or 0) < min_spend:
            continue
        if float(c.get("conversions") or 0) < min_conversions and float(c.get("cpc") or 0) >= max_cpc:
            under.append(c)

    proposals = adapter.propose_actions(
        account_id,
        {
            "proposals": [
                {
                    "action_type": "pause_ad",
                    "payload": {
                        "campaign_id": c["campaign_id"],
                        "campaign_name": c["campaign_name"],
                        "reason": f"spend=${c['spend']} conversions={c['conversions']} cpc={c['cpc']}",
                    },
                }
                for c in under
            ]
        },
    )
    summary = f"Flagged {len(under)} Meta campaigns to pause"
    return TaskResult(
        summary=summary,
        observations=[ObservationDraft(summary=summary, data={"underperformers": under, "metrics": metrics})],
        proposed_actions=[
            ProposedActionDraft(
                platform="meta_ads",
                action_type=p.get("action_type", "pause_ad"),
                payload=p.get("payload") or p,
            )
            for p in proposals
        ],
    )


def run_propose_budget_shift(ctx: TaskContext) -> TaskResult:
    account_id = _account_id(ctx)
    adapter = get_meta_ads_adapter()
    metrics = adapter.fetch_metrics(account_id, ctx.task.params)
    campaigns = list(metrics.get("campaigns") or [])
    if len(campaigns) < 2:
        summary = "Not enough Meta campaigns for a budget shift"
        return TaskResult(summary=summary, observations=[ObservationDraft(summary=summary, data=metrics)])

    def roi(c: dict) -> float:
        spend = float(c.get("spend") or 0) or 1.0
        return float(c.get("conversions") or 0) / spend

    ranked = sorted(campaigns, key=roi)
    donor, recipient = ranked[0], ranked[-1]
    shift = float(ctx.task.params.get("shift_amount_dollars", 25))
    proposals = adapter.propose_actions(
        account_id,
        {
            "proposals": [
                {
                    "action_type": "update_budget",
                    "payload": {
                        "from_campaign_id": donor["campaign_id"],
                        "to_campaign_id": recipient["campaign_id"],
                        "campaign_id": recipient["campaign_id"],
                        "amount_dollars": shift,
                        "daily_budget_cents": int(shift * 100),
                        "direction": "reallocate",
                    },
                }
            ]
        },
    )
    summary = (
        f"Propose shifting ${shift:.2f} from {donor['campaign_name']} to {recipient['campaign_name']}"
    )
    return TaskResult(
        summary=summary,
        observations=[ObservationDraft(summary=summary, data={"donor": donor, "recipient": recipient})],
        proposed_actions=[
            ProposedActionDraft(platform="meta_ads", action_type="update_budget", payload=p.get("payload") or p)
            for p in proposals
        ],
    )


def run_propose_ad_copy_variants(ctx: TaskContext) -> TaskResult:
    account_id = _account_id(ctx)
    adapter = get_meta_ads_adapter()
    product = str(ctx.task.params.get("product") or "our product")
    audience = str(ctx.task.params.get("audience") or "interested buyers")
    tone = str(ctx.task.params.get("tone") or "professional")
    count = int(ctx.task.params.get("count", 3))
    variants = ai.generate_ad_copy_variants(product=product, audience=audience, tone=tone, count=count)

    proposals = adapter.propose_actions(
        account_id,
        {
            "proposals": [
                {
                    "action_type": "create_ad_copy_variant",
                    "payload": {"product": product, "audience": audience, "variant": v, "index": i},
                }
                for i, v in enumerate(variants)
            ]
        },
    )
    summary = f"Proposed {len(variants)} Meta ad copy variants for {product}"
    return TaskResult(
        summary=summary,
        observations=[ObservationDraft(summary=summary, data={"variants": variants})],
        proposed_actions=[
            ProposedActionDraft(
                platform="meta_ads",
                action_type="create_ad_copy_variant",
                payload=p.get("payload") or p,
            )
            for p in proposals
        ],
    )


register(
    TaskType(
        key="meta_ads.check_performance",
        name="Check Meta Ads performance",
        description="Pull spend, CPC, CTR, and conversions per Meta campaign.",
        platform="meta_ads",
        kind="observation",
        params_schema={
            "type": "object",
            "properties": {"lookback_days": {"type": "integer", "default": 7, "minimum": 1, "maximum": 90}},
        },
        handler=run_check_performance,
    )
)
register(
    TaskType(
        key="meta_ads.propose_pause_underperforming",
        name="Propose pausing underperforming Meta campaigns",
        description="Flag campaigns below conversion / above CPC thresholds for pause.",
        platform="meta_ads",
        kind="action",
        params_schema={
            "type": "object",
            "properties": {
                "lookback_days": {"type": "integer", "default": 7},
                "min_conversions": {"type": "number", "default": 10},
                "max_cpc": {"type": "number", "default": 1.0},
                "min_spend": {"type": "number", "default": 100},
            },
        },
        handler=run_propose_pause_underperforming,
    )
)
register(
    TaskType(
        key="meta_ads.propose_budget_shift",
        name="Propose Meta Ads budget shift",
        description="Reallocate daily budget toward higher-ROI Meta campaigns.",
        platform="meta_ads",
        kind="action",
        params_schema={
            "type": "object",
            "properties": {
                "lookback_days": {"type": "integer", "default": 7},
                "shift_amount_dollars": {"type": "number", "default": 25},
            },
        },
        handler=run_propose_budget_shift,
    )
)
register(
    TaskType(
        key="meta_ads.propose_ad_copy_variants",
        name="Propose Meta ad copy variants",
        description="AI-generated headline/text variants held for approval.",
        platform="meta_ads",
        kind="action",
        params_schema={
            "type": "object",
            "properties": {
                "product": {"type": "string"},
                "audience": {"type": "string"},
                "tone": {"type": "string", "default": "professional"},
                "count": {"type": "integer", "default": 3, "minimum": 1, "maximum": 10},
            },
        },
        handler=run_propose_ad_copy_variants,
    )
)
