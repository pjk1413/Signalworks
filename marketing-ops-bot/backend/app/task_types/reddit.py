"""Reddit task types — posts always go through human approval."""

from __future__ import annotations

from fastapi import HTTPException, status

from app.adapters.reddit import get_reddit_adapter
from app.core import ai
from app.task_types.registry import (
    ObservationDraft,
    ProposedActionDraft,
    TaskContext,
    TaskResult,
    TaskType,
    register,
)


def _username(ctx: TaskContext) -> str:
    accounts = ctx.bot.platform_accounts or {}
    reddit = accounts.get("reddit") or {}
    username = reddit.get("username") or reddit.get("account_id")
    if not username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bot is missing platform_accounts.reddit.username",
        )
    return str(username)


def run_check_engagement(ctx: TaskContext) -> TaskResult:
    username = _username(ctx)
    adapter = get_reddit_adapter()
    data = adapter.fetch_metrics(username, {**ctx.task.params, "metric_kind": "engagement"})
    totals = data.get("totals") or {}
    summary = (
        f"Reddit engagement for u/{username}: "
        f"score={totals.get('score', 0)}, comments={totals.get('num_comments', 0)}"
    )
    if data.get("mock"):
        summary = f"[mock] {summary}"
    return TaskResult(summary=summary, observations=[ObservationDraft(summary=summary, data=data)])


def run_monitor_keyword(ctx: TaskContext) -> TaskResult:
    username = _username(ctx)
    adapter = get_reddit_adapter()
    keyword = str(ctx.task.params.get("keyword") or "")
    subreddit = str(ctx.task.params.get("subreddit") or "marketing")
    if not keyword:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="params.keyword is required")
    data = adapter.fetch_metrics(
        username,
        {**ctx.task.params, "metric_kind": "monitor_keyword", "keyword": keyword, "subreddit": subreddit},
    )
    matches = data.get("matches") or []
    summary = f"Found {len(matches)} Reddit matches for '{keyword}' in r/{subreddit}"
    if data.get("mock"):
        summary = f"[mock] {summary}"
    return TaskResult(summary=summary, observations=[ObservationDraft(summary=summary, data=data)])


def run_propose_post(ctx: TaskContext) -> TaskResult:
    """Always produces a pending create_post — never publishes directly."""
    username = _username(ctx)
    adapter = get_reddit_adapter()
    subreddit = str(ctx.task.params.get("subreddit") or "")
    topic = str(ctx.task.params.get("topic") or "")
    title = str(ctx.task.params.get("title") or "")
    if not subreddit:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="params.subreddit is required")
    if not topic and not title:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="params.topic or params.title is required",
        )

    body = ai.draft_social_post(
        platform="Reddit",
        topic=topic or title,
        audience=f"r/{subreddit}",
        extra="Follow Reddit self-promo rules; be useful, not spammy.",
    )
    if not title:
        title = (topic[:80] or "Discussion").strip()

    proposals = adapter.propose_actions(
        username,
        {
            "proposals": [
                {
                    "action_type": "create_post",
                    "payload": {
                        "subreddit": subreddit,
                        "title": title,
                        "text": body,
                        "username": username,
                        "requires_approval": True,
                    },
                }
            ]
        },
    )
    summary = f"Drafted Reddit post for r/{subreddit} (always requires approval)"
    return TaskResult(
        summary=summary,
        observations=[ObservationDraft(summary=summary, data={"title": title, "draft": body})],
        proposed_actions=[
            ProposedActionDraft(platform="reddit", action_type="create_post", payload=p.get("payload") or p)
            for p in proposals
        ],
    )


register(
    TaskType(
        key="reddit.check_engagement",
        name="Check Reddit engagement",
        description="Upvotes and comments on recent posts by the configured account.",
        platform="reddit",
        kind="observation",
        params_schema={"type": "object", "properties": {"limit": {"type": "integer", "default": 10}}},
        handler=run_check_engagement,
    )
)
register(
    TaskType(
        key="reddit.monitor_keyword",
        name="Monitor Reddit keyword",
        description="Flag relevant threads/comments in a subreddit matching a keyword.",
        platform="reddit",
        kind="observation",
        params_schema={
            "type": "object",
            "properties": {
                "subreddit": {"type": "string"},
                "keyword": {"type": "string"},
                "limit": {"type": "integer", "default": 20},
            },
            "required": ["subreddit", "keyword"],
        },
        handler=run_monitor_keyword,
    )
)
register(
    TaskType(
        key="reddit.propose_post",
        name="Propose Reddit post",
        description="Draft a subreddit post — always held for approval (anti-spam).",
        platform="reddit",
        kind="action",
        params_schema={
            "type": "object",
            "properties": {
                "subreddit": {"type": "string"},
                "topic": {"type": "string"},
                "title": {"type": "string"},
            },
            "required": ["subreddit"],
        },
        handler=run_propose_post,
    )
)
