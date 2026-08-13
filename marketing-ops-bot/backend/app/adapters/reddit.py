"""Reddit adapter (PRAW). Posts always require human approval — never auto-publish."""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

from app.adapters.base import PlatformAdapter
from app.core.config import get_settings

logger = logging.getLogger(__name__)


class RedditAdapter(PlatformAdapter):
    platform = "reddit"

    def __init__(self, *, use_mock: bool | None = None) -> None:
        settings = get_settings()
        if use_mock is None:
            use_mock = settings.reddit_use_mock or not settings.reddit_client_id
        self.use_mock = use_mock

    def fetch_metrics(self, account_id: str, params: dict[str, Any]) -> dict[str, Any]:
        kind = params.get("metric_kind", "engagement")
        if kind == "monitor_keyword":
            return self._monitor_keyword(account_id, params)
        return self._engagement(account_id, params)

    def propose_actions(self, account_id: str, context: dict[str, Any]) -> list[dict[str, Any]]:
        # Reddit posts are always proposals — caller must route through approval.
        return list(context.get("proposals") or [])

    def execute_action(self, account_id: str, proposed_action: dict[str, Any]) -> dict[str, Any]:
        action_type = proposed_action.get("action_type") or ""
        payload = proposed_action.get("payload") or {}

        if self.use_mock:
            return {
                "ok": True,
                "mock": True,
                "username": account_id,
                "action_type": action_type,
                "payload": payload,
                "message": "Mock Reddit write — API not contacted",
            }

        if action_type == "create_post":
            return self._live_create_post(account_id, payload)

        raise NotImplementedError(f"Reddit execute_action not implemented for {action_type!r}")

    def _reddit(self):
        settings = get_settings()
        try:
            import praw  # type: ignore
        except ImportError as exc:
            raise RuntimeError("praw package is required for live Reddit calls") from exc

        return praw.Reddit(
            client_id=settings.reddit_client_id,
            client_secret=settings.reddit_client_secret,
            username=settings.reddit_username,
            password=settings.reddit_password,
            user_agent=settings.reddit_user_agent or "marketing-ops-bot/0.1",
        )

    def _engagement(self, account_id: str, params: dict[str, Any]) -> dict[str, Any]:
        limit = int(params.get("limit", 10))
        if self.use_mock:
            posts = [
                {
                    "id": "t3_mock1",
                    "subreddit": "marketing",
                    "title": "How we review every automated post",
                    "score": 42,
                    "num_comments": 11,
                    "permalink": "/r/marketing/comments/mock1/",
                },
                {
                    "id": "t3_mock2",
                    "subreddit": "PPC",
                    "title": "Budget shifts that actually stuck",
                    "score": 17,
                    "num_comments": 4,
                    "permalink": "/r/PPC/comments/mock2/",
                },
            ][:limit]
            return {
                "platform": self.platform,
                "username": account_id,
                "mock": True,
                "posts": posts,
                "totals": {
                    "score": sum(p["score"] for p in posts),
                    "num_comments": sum(p["num_comments"] for p in posts),
                },
            }

        reddit = self._reddit()
        posts = []
        for submission in reddit.user.me().submissions.new(limit=limit):
            posts.append(
                {
                    "id": submission.id,
                    "subreddit": str(submission.subreddit),
                    "title": submission.title,
                    "score": int(submission.score),
                    "num_comments": int(submission.num_comments),
                    "permalink": submission.permalink,
                }
            )
        return {
            "platform": self.platform,
            "username": account_id,
            "mock": False,
            "posts": posts,
            "totals": {
                "score": sum(p["score"] for p in posts),
                "num_comments": sum(p["num_comments"] for p in posts),
            },
        }

    def _monitor_keyword(self, account_id: str, params: dict[str, Any]) -> dict[str, Any]:
        subreddit = str(params.get("subreddit") or "marketing")
        keyword = str(params.get("keyword") or "").lower()
        limit = int(params.get("limit", 20))

        if self.use_mock:
            matches = [
                {
                    "id": "t3_kw1",
                    "title": f"Discussion about {keyword or 'automation'} tools",
                    "subreddit": subreddit,
                    "score": 28,
                    "num_comments": 9,
                    "permalink": f"/r/{subreddit}/comments/kw1/",
                    "matched_on": "title",
                },
                {
                    "id": "t1_kw2",
                    "body": f"Anyone tried {keyword or 'ops bots'} with approval queues?",
                    "subreddit": subreddit,
                    "score": 6,
                    "permalink": f"/r/{subreddit}/comments/kw2/_/kw2c/",
                    "matched_on": "comment",
                },
            ]
            return {
                "platform": self.platform,
                "username": account_id,
                "mock": True,
                "subreddit": subreddit,
                "keyword": keyword,
                "as_of": date.today().isoformat(),
                "matches": matches,
            }

        reddit = self._reddit()
        matches: list[dict[str, Any]] = []
        for submission in reddit.subreddit(subreddit).new(limit=limit):
            hay = f"{submission.title} {submission.selftext}".lower()
            if keyword and keyword not in hay:
                continue
            matches.append(
                {
                    "id": submission.id,
                    "title": submission.title,
                    "subreddit": subreddit,
                    "score": int(submission.score),
                    "num_comments": int(submission.num_comments),
                    "permalink": submission.permalink,
                    "matched_on": "submission",
                }
            )
        return {
            "platform": self.platform,
            "username": account_id,
            "mock": False,
            "subreddit": subreddit,
            "keyword": keyword,
            "as_of": date.today().isoformat(),
            "matches": matches,
        }

    def _live_create_post(self, account_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        reddit = self._reddit()
        subreddit_name = str(payload["subreddit"])
        title = str(payload["title"])
        text = str(payload.get("text") or payload.get("selftext") or "")
        submission = reddit.subreddit(subreddit_name).submit(title=title, selftext=text)
        return {
            "ok": True,
            "mock": False,
            "username": account_id,
            "id": submission.id,
            "permalink": submission.permalink,
            "subreddit": subreddit_name,
            "title": title,
        }


def get_reddit_adapter(*, use_mock: bool | None = None) -> RedditAdapter:
    return RedditAdapter(use_mock=use_mock)
