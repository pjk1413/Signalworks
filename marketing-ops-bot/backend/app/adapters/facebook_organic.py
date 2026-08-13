"""Facebook organic (Page) adapter via Graph API."""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

import httpx

from app.adapters.base import PlatformAdapter
from app.core.config import get_settings

logger = logging.getLogger(__name__)

GRAPH_BASE = "https://graph.facebook.com/v21.0"


class FacebookOrganicAdapter(PlatformAdapter):
    platform = "facebook_organic"

    def __init__(self, *, use_mock: bool | None = None) -> None:
        settings = get_settings()
        if use_mock is None:
            use_mock = settings.facebook_organic_use_mock or not settings.facebook_page_access_token
        self.use_mock = use_mock

    def fetch_metrics(self, account_id: str, params: dict[str, Any]) -> dict[str, Any]:
        kind = params.get("metric_kind", "engagement")
        if kind == "weekly_summary":
            return self._weekly_summary(account_id, params)
        return self._engagement(account_id, params)

    def propose_actions(self, account_id: str, context: dict[str, Any]) -> list[dict[str, Any]]:
        return list(context.get("proposals") or [])

    def execute_action(self, account_id: str, proposed_action: dict[str, Any]) -> dict[str, Any]:
        action_type = proposed_action.get("action_type") or ""
        payload = proposed_action.get("payload") or {}

        if self.use_mock:
            return {
                "ok": True,
                "mock": True,
                "page_id": account_id,
                "action_type": action_type,
                "payload": payload,
                "message": "Mock Facebook Page write — API not contacted",
            }

        if action_type == "create_post":
            return self._live_create_post(account_id, payload)

        raise NotImplementedError(
            f"Facebook organic execute_action not implemented for {action_type!r}"
        )

    def _engagement(self, page_id: str, params: dict[str, Any]) -> dict[str, Any]:
        limit = int(params.get("limit", 10))
        if self.use_mock:
            posts = [
                {
                    "post_id": "fb_post_1",
                    "message": "Shipping our weekly product roundup.",
                    "created_time": date.today().isoformat(),
                    "likes": 128,
                    "comments": 14,
                    "shares": 9,
                },
                {
                    "post_id": "fb_post_2",
                    "message": "Behind the scenes with the ops team.",
                    "created_time": (date.today() - timedelta(days=2)).isoformat(),
                    "likes": 64,
                    "comments": 6,
                    "shares": 3,
                },
            ][:limit]
            return {
                "platform": self.platform,
                "page_id": page_id,
                "mock": True,
                "posts": posts,
                "totals": {
                    "likes": sum(p["likes"] for p in posts),
                    "comments": sum(p["comments"] for p in posts),
                    "shares": sum(p["shares"] for p in posts),
                },
            }

        settings = get_settings()
        token = settings.facebook_page_access_token
        url = f"{GRAPH_BASE}/{page_id}/posts"
        fields = "id,message,created_time,likes.summary(true),comments.summary(true),shares"
        with httpx.Client(timeout=30.0) as client:
            resp = client.get(url, params={"access_token": token, "fields": fields, "limit": limit})
            resp.raise_for_status()
            data = resp.json().get("data") or []

        posts = []
        for row in data:
            posts.append(
                {
                    "post_id": row.get("id"),
                    "message": (row.get("message") or "")[:280],
                    "created_time": row.get("created_time"),
                    "likes": int(((row.get("likes") or {}).get("summary") or {}).get("total_count") or 0),
                    "comments": int(
                        ((row.get("comments") or {}).get("summary") or {}).get("total_count") or 0
                    ),
                    "shares": int((row.get("shares") or {}).get("count") or 0),
                }
            )
        return {
            "platform": self.platform,
            "page_id": page_id,
            "mock": False,
            "posts": posts,
            "totals": {
                "likes": sum(p["likes"] for p in posts),
                "comments": sum(p["comments"] for p in posts),
                "shares": sum(p["shares"] for p in posts),
            },
        }

    def _weekly_summary(self, page_id: str, params: dict[str, Any]) -> dict[str, Any]:
        engagement = self._engagement(page_id, {**params, "limit": int(params.get("limit", 25))})
        totals = engagement.get("totals") or {}
        return {
            "platform": self.platform,
            "page_id": page_id,
            "mock": engagement.get("mock", False),
            "period": "last_7_days_approx",
            "post_count": len(engagement.get("posts") or []),
            "totals": totals,
            "posts": engagement.get("posts") or [],
        }

    def _live_create_post(self, page_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        settings = get_settings()
        message = payload.get("message") or payload.get("text") or ""
        url = f"{GRAPH_BASE}/{page_id}/feed"
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(
                url,
                data={"message": message, "access_token": settings.facebook_page_access_token},
            )
            resp.raise_for_status()
            body = resp.json()
        return {"ok": True, "mock": False, "page_id": page_id, "post_id": body.get("id"), "message": message}


def get_facebook_organic_adapter(*, use_mock: bool | None = None) -> FacebookOrganicAdapter:
    return FacebookOrganicAdapter(use_mock=use_mock)
