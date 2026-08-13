"""Meta Ads (Facebook Marketing API) adapter."""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

from app.adapters.base import PlatformAdapter
from app.core.config import get_settings

logger = logging.getLogger(__name__)


class MetaAdsAdapter(PlatformAdapter):
    platform = "meta_ads"

    def __init__(self, *, use_mock: bool | None = None) -> None:
        settings = get_settings()
        if use_mock is None:
            use_mock = settings.meta_ads_use_mock or not settings.meta_ads_access_token
        self.use_mock = use_mock

    def fetch_metrics(self, account_id: str, params: dict[str, Any]) -> dict[str, Any]:
        lookback_days = int(params.get("lookback_days", 7))
        if self.use_mock:
            return self._mock_performance(account_id, lookback_days)
        return self._live_performance(account_id, lookback_days)

    def propose_actions(self, account_id: str, context: dict[str, Any]) -> list[dict[str, Any]]:
        return list(context.get("proposals") or [])

    def execute_action(self, account_id: str, proposed_action: dict[str, Any]) -> dict[str, Any]:
        action_type = proposed_action.get("action_type") or ""
        payload = proposed_action.get("payload") or {}

        if self.use_mock:
            return {
                "ok": True,
                "mock": True,
                "account_id": account_id,
                "action_type": action_type,
                "payload": payload,
                "message": "Mock Meta Ads write — API not contacted",
            }

        if action_type == "pause_ad":
            return self._live_pause(account_id, payload)
        if action_type == "update_budget":
            return self._live_update_budget(account_id, payload)
        if action_type == "create_ad_copy_variant":
            return {
                "ok": True,
                "mock": False,
                "account_id": account_id,
                "message": "Ad copy variant recorded for manual application in Ads Manager",
                "payload": payload,
            }

        raise NotImplementedError(f"Meta Ads execute_action not implemented for {action_type!r}")

    def _mock_performance(self, account_id: str, lookback_days: int) -> dict[str, Any]:
        end = date.today()
        start = end - timedelta(days=lookback_days)
        campaigns = [
            {
                "campaign_id": "m1001",
                "campaign_name": "Prospecting — Broad",
                "spend": 640.0,
                "impressions": 52000,
                "clicks": 980,
                "conversions": 18,
                "cpc": 0.65,
                "ctr": 0.0188,
                "status": "ACTIVE",
            },
            {
                "campaign_id": "m1002",
                "campaign_name": "Retargeting — Site Visitors",
                "spend": 310.0,
                "impressions": 14000,
                "clicks": 720,
                "conversions": 41,
                "cpc": 0.43,
                "ctr": 0.0514,
                "status": "ACTIVE",
            },
            {
                "campaign_id": "m1003",
                "campaign_name": "Awareness — Video",
                "spend": 520.0,
                "impressions": 110000,
                "clicks": 400,
                "conversions": 4,
                "cpc": 1.3,
                "ctr": 0.0036,
                "status": "ACTIVE",
            },
        ]
        totals = {
            "spend": round(sum(c["spend"] for c in campaigns), 2),
            "impressions": sum(c["impressions"] for c in campaigns),
            "clicks": sum(c["clicks"] for c in campaigns),
            "conversions": sum(c["conversions"] for c in campaigns),
        }
        totals["cpc"] = round(totals["spend"] / totals["clicks"], 4) if totals["clicks"] else 0
        totals["ctr"] = (
            round(totals["clicks"] / totals["impressions"], 4) if totals["impressions"] else 0
        )
        return {
            "platform": self.platform,
            "account_id": account_id,
            "mock": True,
            "date_range": {"start": start.isoformat(), "end": end.isoformat()},
            "campaigns": campaigns,
            "totals": totals,
        }

    def _live_performance(self, account_id: str, lookback_days: int) -> dict[str, Any]:
        settings = get_settings()
        try:
            from facebook_business.api import FacebookAdsApi  # type: ignore
            from facebook_business.adobjects.adaccount import AdAccount  # type: ignore
        except ImportError as exc:
            raise RuntimeError("facebook-business package is required for live Meta Ads") from exc

        FacebookAdsApi.init(access_token=settings.meta_ads_access_token)
        act_id = account_id if account_id.startswith("act_") else f"act_{account_id}"
        end = date.today()
        start = end - timedelta(days=lookback_days)

        params = {
            "time_range": {"since": start.isoformat(), "until": end.isoformat()},
            "level": "campaign",
            "fields": [
                "campaign_id",
                "campaign_name",
                "spend",
                "impressions",
                "clicks",
                "actions",
                "cpc",
                "ctr",
            ],
        }
        insights = AdAccount(act_id).get_insights(params=params)
        campaigns: list[dict[str, Any]] = []
        for row in insights:
            conversions = 0.0
            for action in row.get("actions") or []:
                if action.get("action_type") in ("purchase", "lead", "complete_registration", "offsite_conversion.fb_pixel_purchase"):
                    conversions += float(action.get("value") or 0)
            spend = float(row.get("spend") or 0)
            clicks = int(float(row.get("clicks") or 0))
            impressions = int(float(row.get("impressions") or 0))
            campaigns.append(
                {
                    "campaign_id": str(row.get("campaign_id")),
                    "campaign_name": row.get("campaign_name"),
                    "spend": spend,
                    "impressions": impressions,
                    "clicks": clicks,
                    "conversions": conversions,
                    "cpc": float(row.get("cpc") or 0),
                    "ctr": float(row.get("ctr") or 0) / 100.0 if row.get("ctr") else 0,
                    "status": "ACTIVE",
                }
            )

        totals = {
            "spend": round(sum(c["spend"] for c in campaigns), 2),
            "impressions": sum(c["impressions"] for c in campaigns),
            "clicks": sum(c["clicks"] for c in campaigns),
            "conversions": round(sum(c["conversions"] for c in campaigns), 2),
        }
        totals["cpc"] = round(totals["spend"] / totals["clicks"], 4) if totals["clicks"] else 0
        totals["ctr"] = (
            round(totals["clicks"] / totals["impressions"], 4) if totals["impressions"] else 0
        )
        return {
            "platform": self.platform,
            "account_id": account_id,
            "mock": False,
            "date_range": {"start": start.isoformat(), "end": end.isoformat()},
            "campaigns": campaigns,
            "totals": totals,
        }

    def _live_pause(self, account_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        settings = get_settings()
        from facebook_business.api import FacebookAdsApi  # type: ignore
        from facebook_business.adobjects.campaign import Campaign  # type: ignore

        FacebookAdsApi.init(access_token=settings.meta_ads_access_token)
        campaign_id = str(payload["campaign_id"])
        Campaign(campaign_id).api_update(params={"status": "PAUSED"})
        return {"ok": True, "mock": False, "campaign_id": campaign_id, "status": "PAUSED"}

    def _live_update_budget(self, account_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        settings = get_settings()
        from facebook_business.api import FacebookAdsApi  # type: ignore
        from facebook_business.adobjects.campaign import Campaign  # type: ignore

        FacebookAdsApi.init(access_token=settings.meta_ads_access_token)
        campaign_id = str(payload["campaign_id"])
        amount = int(payload.get("daily_budget_cents") or payload.get("amount_cents") or 0)
        Campaign(campaign_id).api_update(params={"daily_budget": amount})
        return {"ok": True, "mock": False, "campaign_id": campaign_id, "daily_budget_cents": amount}


def get_meta_ads_adapter(*, use_mock: bool | None = None) -> MetaAdsAdapter:
    return MetaAdsAdapter(use_mock=use_mock)
