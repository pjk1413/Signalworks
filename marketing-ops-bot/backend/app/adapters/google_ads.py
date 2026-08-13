"""Google Ads platform adapter."""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

from app.adapters.base import PlatformAdapter
from app.core.config import get_settings

logger = logging.getLogger(__name__)


class GoogleAdsAdapter(PlatformAdapter):
    platform = "google_ads"

    def __init__(self, *, use_mock: bool | None = None) -> None:
        settings = get_settings()
        if use_mock is None:
            use_mock = settings.google_ads_use_mock or not settings.google_ads_developer_token
        self.use_mock = use_mock

    def fetch_metrics(self, account_id: str, params: dict[str, Any]) -> dict[str, Any]:
        lookback_days = int(params.get("lookback_days", 7))
        if self.use_mock:
            return self._mock_performance(account_id, lookback_days)
        return self._live_performance(account_id, lookback_days)

    def propose_actions(self, account_id: str, context: dict[str, Any]) -> list[dict[str, Any]]:
        """Build write proposals from context — never performs writes."""
        proposals = context.get("proposals") or []
        return list(proposals)

    def execute_action(self, account_id: str, proposed_action: dict[str, Any]) -> dict[str, Any]:
        """Perform a real (or mock-credential) platform write. Approval gate only."""
        action_type = proposed_action.get("action_type") or ""
        payload = proposed_action.get("payload") or {}

        if self.use_mock:
            return {
                "ok": True,
                "mock": True,
                "account_id": account_id,
                "action_type": action_type,
                "payload": payload,
                "message": "Mock Google Ads write — API not contacted",
            }

        if action_type == "update_budget":
            return self._live_update_budget(account_id, payload)

        raise NotImplementedError(
            f"Google Ads execute_action not implemented for action_type={action_type!r}"
        )

    def _live_update_budget(self, account_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Apply campaign budget micros via the Google Ads API."""
        settings = get_settings()
        try:
            from google.ads.googleads.client import GoogleAdsClient  # type: ignore
        except ImportError as exc:
            raise RuntimeError("google-ads package is required for live Google Ads writes") from exc

        config = {
            "developer_token": settings.google_ads_developer_token,
            "client_id": settings.google_ads_client_id,
            "client_secret": settings.google_ads_client_secret,
            "refresh_token": settings.google_ads_refresh_token,
            "use_proto_plus": True,
        }
        login_customer_id = settings.google_ads_login_customer_id
        if login_customer_id:
            config["login_customer_id"] = login_customer_id.replace("-", "")

        client = GoogleAdsClient.load_from_dict(config)
        customer_id = account_id.replace("-", "")
        campaign_budget_service = client.get_service("CampaignBudgetService")
        campaign_budget_operation = client.get_type("CampaignBudgetOperation")
        budget = campaign_budget_operation.update
        budget.resource_name = campaign_budget_service.campaign_budget_path(
            customer_id, str(payload["budget_id"])
        )
        budget.amount_micros = int(payload["amount_micros"])
        field_mask = client.get_type("FieldMask")
        field_mask.paths.append("amount_micros")
        client.copy_from(campaign_budget_operation.update_mask, field_mask)

        response = campaign_budget_service.mutate_campaign_budgets(
            customer_id=customer_id,
            operations=[campaign_budget_operation],
        )
        return {
            "ok": True,
            "mock": False,
            "account_id": account_id,
            "resource_names": [r.resource_name for r in response.results],
        }

    # --- mock ---

    def _mock_performance(self, account_id: str, lookback_days: int) -> dict[str, Any]:
        end = date.today()
        start = end - timedelta(days=lookback_days)
        campaigns = [
            {
                "campaign_id": "1001",
                "campaign_name": "Brand Search",
                "spend": 420.50,
                "impressions": 18500,
                "clicks": 920,
                "conversions": 48,
                "cpc": 0.46,
                "ctr": 0.0497,
            },
            {
                "campaign_id": "1002",
                "campaign_name": "Competitor Conquest",
                "spend": 890.00,
                "impressions": 42000,
                "clicks": 1100,
                "conversions": 22,
                "cpc": 0.81,
                "ctr": 0.0262,
            },
            {
                "campaign_id": "1003",
                "campaign_name": "Remarketing",
                "spend": 215.25,
                "impressions": 9600,
                "clicks": 480,
                "conversions": 35,
                "cpc": 0.45,
                "ctr": 0.05,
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

    # --- live ---

    def _live_performance(self, account_id: str, lookback_days: int) -> dict[str, Any]:
        settings = get_settings()
        try:
            from google.ads.googleads.client import GoogleAdsClient  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "google-ads package is required for live Google Ads calls"
            ) from exc

        config = {
            "developer_token": settings.google_ads_developer_token,
            "client_id": settings.google_ads_client_id,
            "client_secret": settings.google_ads_client_secret,
            "refresh_token": settings.google_ads_refresh_token,
            "use_proto_plus": True,
        }
        login_customer_id = settings.google_ads_login_customer_id
        if login_customer_id:
            config["login_customer_id"] = login_customer_id.replace("-", "")

        client = GoogleAdsClient.load_from_dict(config)
        customer_id = account_id.replace("-", "")
        end = date.today()
        start = end - timedelta(days=lookback_days)

        query = f"""
            SELECT
              campaign.id,
              campaign.name,
              metrics.cost_micros,
              metrics.impressions,
              metrics.clicks,
              metrics.conversions,
              metrics.average_cpc,
              metrics.ctr
            FROM campaign
            WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
              AND campaign.status != 'REMOVED'
            ORDER BY metrics.cost_micros DESC
        """

        ga_service = client.get_service("GoogleAdsService")
        campaigns: list[dict[str, Any]] = []
        for row in ga_service.search(customer_id=customer_id, query=query):
            cost = row.metrics.cost_micros / 1_000_000
            campaigns.append(
                {
                    "campaign_id": str(row.campaign.id),
                    "campaign_name": row.campaign.name,
                    "spend": round(cost, 2),
                    "impressions": int(row.metrics.impressions),
                    "clicks": int(row.metrics.clicks),
                    "conversions": float(row.metrics.conversions),
                    "cpc": round(row.metrics.average_cpc / 1_000_000, 4),
                    "ctr": round(float(row.metrics.ctr), 4),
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


def get_google_ads_adapter(*, use_mock: bool | None = None) -> GoogleAdsAdapter:
    return GoogleAdsAdapter(use_mock=use_mock)
