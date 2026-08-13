"""Remaining platform adapters + task types (step 5)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.adapters.facebook_organic import FacebookOrganicAdapter
from app.adapters.linkedin import LinkedInAdapter
from app.adapters.meta_ads import MetaAdsAdapter
from app.adapters.reddit import RedditAdapter
from app.adapters.registry import get_adapter, list_platforms
from app.core import ai
from app.task_types.registry import get_task_type, list_task_types
from tests.conftest import auth_headers


@pytest.fixture(autouse=True)
def force_mocks(monkeypatch):
    for key in (
        "META_ADS_USE_MOCK",
        "FACEBOOK_ORGANIC_USE_MOCK",
        "REDDIT_USE_MOCK",
        "ANTHROPIC_USE_MOCK",
        "GOOGLE_ADS_USE_MOCK",
    ):
        monkeypatch.setenv(key, "true")
    from app.core.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


EXPECTED_TASK_KEYS = {
    "google_ads.check_performance",
    "google_ads.propose_budget_shift",
    "meta_ads.check_performance",
    "meta_ads.propose_pause_underperforming",
    "meta_ads.propose_budget_shift",
    "meta_ads.propose_ad_copy_variants",
    "facebook_organic.check_engagement",
    "facebook_organic.weekly_summary",
    "facebook_organic.propose_post",
    "reddit.check_engagement",
    "reddit.monitor_keyword",
    "reddit.propose_post",
}


def test_platforms_endpoint_marks_linkedin_coming_later(client: TestClient):
    response = client.get("/api/platforms", headers=auth_headers())
    assert response.status_code == 200
    by_key = {p["key"]: p for p in response.json()}
    assert by_key["linkedin"]["status"] == "coming_later"
    assert by_key["meta_ads"]["status"] == "available"
    assert set(by_key) >= {"google_ads", "meta_ads", "facebook_organic", "reddit", "linkedin"}


def test_registry_includes_all_v1_task_types():
    keys = {t.key for t in list_task_types()}
    missing = EXPECTED_TASK_KEYS - keys
    assert not missing, f"missing task types: {missing}"


def test_linkedin_stub_raises():
    adapter = LinkedInAdapter()
    with pytest.raises(NotImplementedError):
        adapter.fetch_metrics("x", {})
    with pytest.raises(NotImplementedError):
        adapter.propose_actions("x", {})
    with pytest.raises(NotImplementedError):
        adapter.execute_action("x", {"action_type": "create_post"})
    assert get_adapter("linkedin").platform == "linkedin"
    assert list_platforms()[-1]["key"] == "linkedin"


def test_meta_ads_mock_and_task_run(client: TestClient, monkeypatch):
    metrics = MetaAdsAdapter(use_mock=True).fetch_metrics("act_1", {"lookback_days": 7})
    assert metrics["mock"] is True
    assert metrics["campaigns"]

    headers = auth_headers()
    bot_id = client.post(
        "/api/bots",
        headers=headers,
        json={"name": "Meta", "platform_accounts": {"meta_ads": {"account_id": "act_1"}}},
    ).json()["id"]
    client.post(
        f"/api/bots/{bot_id}/tasks",
        headers=headers,
        json={"task_type_key": "meta_ads.check_performance"},
    )
    runs = client.post(f"/api/bots/{bot_id}/run", headers=headers, json={"mode": "test"})
    assert runs.status_code == 200
    assert runs.json()[0]["status"] == "success"

    tasks = client.get(f"/api/bots/{bot_id}/tasks", headers=headers).json()
    for t in tasks:
        client.patch(f"/api/tasks/{t['id']}", headers=headers, json={"enabled": False})

    client.post(
        f"/api/bots/{bot_id}/tasks",
        headers=headers,
        json={
            "task_type_key": "meta_ads.propose_pause_underperforming",
            "params": {"min_spend": 100, "min_conversions": 10, "max_cpc": 0.5},
        },
    )

    calls: list = []

    def spy(self, *a, **k):
        calls.append(True)
        return {"ok": True}

    monkeypatch.setattr(MetaAdsAdapter, "execute_action", spy)
    runs = client.post(f"/api/bots/{bot_id}/run", headers=headers, json={"mode": "live"})
    assert runs.status_code == 200
    assert calls == []
    pending = client.get("/api/proposed-actions?status=pending", headers=headers).json()
    assert any(a["platform"] == "meta_ads" and a["action_type"] == "pause_ad" for a in pending)


def test_facebook_organic_propose_post_pending(client: TestClient):
    headers = auth_headers()
    bot_id = client.post(
        "/api/bots",
        headers=headers,
        json={"name": "FB", "platform_accounts": {"facebook_organic": {"page_id": "page_1"}}},
    ).json()["id"]
    client.post(
        f"/api/bots/{bot_id}/tasks",
        headers=headers,
        json={"task_type_key": "facebook_organic.propose_post", "params": {"topic": "launch"}},
    )
    runs = client.post(f"/api/bots/{bot_id}/run", headers=headers, json={"mode": "test"})
    assert runs.status_code == 200
    pending = client.get("/api/proposed-actions?status=pending", headers=headers).json()
    assert len(pending) == 1
    assert pending[0]["action_type"] == "create_post"
    assert pending[0]["platform"] == "facebook_organic"
    assert "message" in pending[0]["payload"]

    engagement = FacebookOrganicAdapter(use_mock=True).fetch_metrics("page_1", {})
    assert engagement["totals"]["likes"] >= 0


def test_reddit_propose_post_always_pending_and_monitor(client: TestClient):
    headers = auth_headers()
    bot_id = client.post(
        "/api/bots",
        headers=headers,
        json={"name": "Reddit", "platform_accounts": {"reddit": {"username": "opsbot"}}},
    ).json()["id"]
    client.post(
        f"/api/bots/{bot_id}/tasks",
        headers=headers,
        json={
            "task_type_key": "reddit.propose_post",
            "params": {"subreddit": "marketing", "topic": "approval queues"},
        },
    )
    runs = client.post(f"/api/bots/{bot_id}/run", headers=headers, json={"mode": "live"})
    assert runs.status_code == 200
    pending = client.get("/api/proposed-actions?status=pending", headers=headers).json()
    assert pending[0]["platform"] == "reddit"
    assert pending[0]["payload"]["requires_approval"] is True
    assert pending[0]["status"] == "pending"

    # approve in test would need test mode run — create monitor observation task
    client.patch(
        f"/api/tasks/{client.get(f'/api/bots/{bot_id}/tasks', headers=headers).json()[0]['id']}",
        headers=headers,
        json={"enabled": False},
    )
    client.post(
        f"/api/bots/{bot_id}/tasks",
        headers=headers,
        json={
            "task_type_key": "reddit.monitor_keyword",
            "params": {"subreddit": "marketing", "keyword": "automation"},
        },
    )
    runs = client.post(f"/api/bots/{bot_id}/run", headers=headers, json={"mode": "test"})
    assert runs.status_code == 200
    assert "matches" in runs.json()[0]["summary"].lower() or "Found" in runs.json()[0]["summary"]

    data = RedditAdapter(use_mock=True).fetch_metrics(
        "opsbot", {"metric_kind": "monitor_keyword", "keyword": "automation", "subreddit": "marketing"}
    )
    assert data["matches"]


def test_ai_mock_variants():
    variants = ai.generate_ad_copy_variants(product="Signalworks", audience="CMOs", count=3)
    assert len(variants) == 3
    assert variants[0]["headline"]
    post = ai.draft_social_post(platform="Reddit", topic="ops bots")
    assert post


def test_task_types_endpoint_count(client: TestClient):
    response = client.get("/api/task-types", headers=auth_headers())
    assert response.status_code == 200
    keys = {t["key"] for t in response.json()}
    assert EXPECTED_TASK_KEYS <= keys
    assert get_task_type("reddit.propose_post") is not None
