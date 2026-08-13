"""Facebook organic (Page) task types."""

from __future__ import annotations

from fastapi import HTTPException, status

from app.adapters.facebook_organic import get_facebook_organic_adapter
from app.core import ai
from app.task_types.registry import (
    ObservationDraft,
    ProposedActionDraft,
    TaskContext,
    TaskResult,
    TaskType,
    register,
)


def _page_id(ctx: TaskContext) -> str:
    accounts = ctx.bot.platform_accounts or {}
    fb = accounts.get("facebook_organic") or {}
    page_id = fb.get("page_id") or fb.get("account_id")
    if not page_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bot is missing platform_accounts.facebook_organic.page_id",
        )
    return str(page_id)


def run_check_engagement(ctx: TaskContext) -> TaskResult:
    page_id = _page_id(ctx)
    adapter = get_facebook_organic_adapter()
    data = adapter.fetch_metrics(page_id, {**ctx.task.params, "metric_kind": "engagement"})
    totals = data.get("totals") or {}
    summary = (
        f"Facebook Page engagement: likes={totals.get('likes', 0)}, "
        f"comments={totals.get('comments', 0)}, shares={totals.get('shares', 0)}"
    )
    if data.get("mock"):
        summary = f"[mock] {summary}"
    return TaskResult(summary=summary, observations=[ObservationDraft(summary=summary, data=data)])


def run_weekly_summary(ctx: TaskContext) -> TaskResult:
    page_id = _page_id(ctx)
    adapter = get_facebook_organic_adapter()
    data = adapter.fetch_metrics(page_id, {**ctx.task.params, "metric_kind": "weekly_summary"})
    totals = data.get("totals") or {}
    summary = (
        f"Facebook weekly summary: {data.get('post_count', 0)} posts, "
        f"likes={totals.get('likes', 0)}, comments={totals.get('comments', 0)}"
    )
    if data.get("mock"):
        summary = f"[mock] {summary}"
    return TaskResult(summary=summary, observations=[ObservationDraft(summary=summary, data=data)])


def run_propose_post(ctx: TaskContext) -> TaskResult:
    page_id = _page_id(ctx)
    adapter = get_facebook_organic_adapter()
    topic = str(ctx.task.params.get("topic") or "product update")
    audience = str(ctx.task.params.get("audience") or "")
    message = ai.draft_social_post(platform="Facebook", topic=topic, audience=audience)
    proposals = adapter.propose_actions(
        page_id,
        {
            "proposals": [
                {
                    "action_type": "create_post",
                    "payload": {"page_id": page_id, "message": message, "topic": topic},
                }
            ]
        },
    )
    summary = f"Drafted Facebook Page post about '{topic}' (pending approval)"
    return TaskResult(
        summary=summary,
        observations=[ObservationDraft(summary=summary, data={"draft": message})],
        proposed_actions=[
            ProposedActionDraft(platform="facebook_organic", action_type="create_post", payload=p.get("payload") or p)
            for p in proposals
        ],
    )


register(
    TaskType(
        key="facebook_organic.check_engagement",
        name="Check Facebook Page engagement",
        description="Likes, comments, and shares on recent Page posts.",
        platform="facebook_organic",
        kind="observation",
        params_schema={"type": "object", "properties": {"limit": {"type": "integer", "default": 10}}},
        handler=run_check_engagement,
    )
)
register(
    TaskType(
        key="facebook_organic.weekly_summary",
        name="Facebook Page weekly summary",
        description="Roll-up of recent organic post performance.",
        platform="facebook_organic",
        kind="observation",
        params_schema={"type": "object", "properties": {"limit": {"type": "integer", "default": 25}}},
        handler=run_weekly_summary,
    )
)
register(
    TaskType(
        key="facebook_organic.propose_post",
        name="Propose Facebook Page post",
        description="AI-drafted Page post held for human approval.",
        platform="facebook_organic",
        kind="action",
        params_schema={
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "audience": {"type": "string"},
            },
            "required": ["topic"],
        },
        handler=run_propose_post,
    )
)
