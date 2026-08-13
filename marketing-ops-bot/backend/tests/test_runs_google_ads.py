"""Task registry, Google Ads check_performance, and run → observation path."""

from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient

from app.adapters.google_ads import GoogleAdsAdapter
from app.task_types.registry import get_task_type, list_task_types
from tests.conftest import auth_headers


def test_task_types_endpoint_lists_google_ads_check_performance(client: TestClient):
    response = client.get("/api/task-types", headers=auth_headers())
    assert response.status_code == 200
    keys = [t["key"] for t in response.json()]
    assert "google_ads.check_performance" in keys
    entry = next(t for t in response.json() if t["key"] == "google_ads.check_performance")
    assert entry["platform"] == "google_ads"
    assert entry["kind"] == "observation"


def test_registry_has_handler():
    tt = get_task_type("google_ads.check_performance")
    assert tt is not None
    assert tt.handler is not None
    assert any(t.key == "google_ads.check_performance" for t in list_task_types())


def test_reject_unknown_task_type_on_create(client: TestClient):
    headers = auth_headers()
    bot_id = client.post("/api/bots", headers=headers, json={"name": "X"}).json()["id"]
    response = client.post(
        f"/api/bots/{bot_id}/tasks",
        headers=headers,
        json={"task_type_key": "not.a.real.task"},
    )
    assert response.status_code == 400


def test_google_ads_mock_performance_shape():
    adapter = GoogleAdsAdapter(use_mock=True)
    metrics = adapter.fetch_metrics("1234567890", {"lookback_days": 7})
    assert metrics["mock"] is True
    assert metrics["account_id"] == "1234567890"
    assert len(metrics["campaigns"]) >= 1
    assert "spend" in metrics["totals"]
    assert "cpc" in metrics["totals"]
    assert "ctr" in metrics["totals"]
    assert "conversions" in metrics["totals"]


def _seed_bot_with_performance_task(client: TestClient) -> str:
    headers = auth_headers()
    bot = client.post(
        "/api/bots",
        headers=headers,
        json={
            "name": "GA Bot",
            "platform_accounts": {"google_ads": {"customer_id": "1112223333"}},
        },
    ).json()
    client.post(
        f"/api/bots/{bot['id']}/tasks",
        headers=headers,
        json={
            "task_type_key": "google_ads.check_performance",
            "params": {"lookback_days": 7},
        },
    )
    return bot["id"]


def test_run_check_performance_live_and_test_modes(client: TestClient, monkeypatch):
    monkeypatch.setenv("GOOGLE_ADS_USE_MOCK", "true")
    from app.core.config import get_settings

    get_settings.cache_clear()

    headers = auth_headers()
    bot_id = _seed_bot_with_performance_task(client)

    for mode in ("test", "live"):
        runs = client.post(
            f"/api/bots/{bot_id}/run",
            headers=headers,
            json={"mode": mode},
        )
        assert runs.status_code == 200, runs.text
        body = runs.json()
        assert len(body) == 1
        assert body[0]["status"] == "success"
        assert body[0]["mode"] == mode
        assert body[0]["bot_id"] == bot_id
        assert "Google Ads performance" in body[0]["summary"]

    listed = client.get(f"/api/runs?bot_id={bot_id}", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 2

    today = date.today().isoformat()
    log = client.get(f"/api/action-log?bot_id={bot_id}&date={today}", headers=headers)
    assert log.status_code == 200
    kinds = {entry["kind"] for entry in log.json()}
    assert "run" in kinds
    assert "observation" in kinds
    observations = [e for e in log.json() if e["kind"] == "observation"]
    assert observations
    assert observations[0]["data"]["mock"] is True
    assert "campaigns" in observations[0]["data"]


def test_run_requires_google_ads_account(client: TestClient, monkeypatch):
    monkeypatch.setenv("GOOGLE_ADS_USE_MOCK", "true")
    from app.core.config import get_settings

    get_settings.cache_clear()

    headers = auth_headers()
    bot_id = client.post("/api/bots", headers=headers, json={"name": "No GA"}).json()["id"]
    client.post(
        f"/api/bots/{bot_id}/tasks",
        headers=headers,
        json={"task_type_key": "google_ads.check_performance"},
    )
    response = client.post(f"/api/bots/{bot_id}/run", headers=headers, json={"mode": "test"})
    assert response.status_code == 400
    assert "google_ads" in response.json()["detail"]


def test_run_with_no_enabled_tasks(client: TestClient):
    headers = auth_headers()
    bot_id = client.post("/api/bots", headers=headers, json={"name": "Empty"}).json()["id"]
    response = client.post(f"/api/bots/{bot_id}/run", headers=headers, json={"mode": "test"})
    assert response.status_code == 400
