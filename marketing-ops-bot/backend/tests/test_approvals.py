"""Approval lifecycle tests — the safety boundary between suggest and spend."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.adapters import google_ads as google_ads_mod
from app.adapters.google_ads import GoogleAdsAdapter
from app.core import approvals
from app.core import db as db_mod
from app.core import executor
from app.core.models import Bot, Task
from tests.conftest import auth_headers


@pytest.fixture(autouse=True)
def force_mock_ads(monkeypatch):
    monkeypatch.setenv("GOOGLE_ADS_USE_MOCK", "true")
    from app.core.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _seed_budget_bot(client: TestClient) -> tuple[str, str]:
    headers = auth_headers()
    bot = client.post(
        "/api/bots",
        headers=headers,
        json={
            "name": "Budget Bot",
            "platform_accounts": {"google_ads": {"customer_id": "9998887777"}},
        },
    ).json()
    task = client.post(
        f"/api/bots/{bot['id']}/tasks",
        headers=headers,
        json={
            "task_type_key": "google_ads.propose_budget_shift",
            "params": {"lookback_days": 7, "shift_amount_dollars": 25},
        },
    ).json()
    return bot["id"], task["id"]


def test_run_creates_pending_action_without_calling_execute(client: TestClient, monkeypatch):
    calls: list[tuple] = []

    original = GoogleAdsAdapter.execute_action

    def spy(self, account_id, proposed_action):
        calls.append((account_id, proposed_action))
        return original(self, account_id, proposed_action)

    monkeypatch.setattr(GoogleAdsAdapter, "execute_action", spy)

    headers = auth_headers()
    bot_id, _ = _seed_budget_bot(client)

    runs = client.post(f"/api/bots/{bot_id}/run", headers=headers, json={"mode": "live"})
    assert runs.status_code == 200
    assert runs.json()[0]["status"] == "success"
    assert calls == [], "executor must never call execute_action"

    pending = client.get("/api/proposed-actions?status=pending", headers=headers)
    assert pending.status_code == 200
    actions = pending.json()
    assert len(actions) == 1
    assert actions[0]["status"] == "pending"
    assert actions[0]["action_type"] == "update_budget"
    assert actions[0]["platform"] == "google_ads"
    assert actions[0]["payload"]["amount_dollars"] == 25


def test_reject_does_not_execute(client: TestClient, monkeypatch):
    calls: list = []
    monkeypatch.setattr(
        GoogleAdsAdapter,
        "execute_action",
        lambda self, *a, **k: calls.append(True) or {},
    )

    headers = auth_headers()
    bot_id, _ = _seed_budget_bot(client)
    client.post(f"/api/bots/{bot_id}/run", headers=headers, json={"mode": "live"})
    action_id = client.get("/api/proposed-actions?status=pending", headers=headers).json()[0]["id"]

    rejected = client.post(
        f"/api/proposed-actions/{action_id}/reject",
        headers=headers,
        json={"reviewed_by": "pat"},
    )
    assert rejected.status_code == 200
    body = rejected.json()
    assert body["status"] == "rejected"
    assert body["reviewed_by"] == "pat"
    assert body["reviewed_at"]
    assert body["executed_at"] is None
    assert calls == []


def test_approve_test_mode_simulates_without_adapter_write(client: TestClient, monkeypatch):
    calls: list = []
    monkeypatch.setattr(
        GoogleAdsAdapter,
        "execute_action",
        lambda self, *a, **k: calls.append(True) or {"should": "not run"},
    )

    headers = auth_headers()
    bot_id, _ = _seed_budget_bot(client)
    client.post(f"/api/bots/{bot_id}/run", headers=headers, json={"mode": "test"})
    action_id = client.get("/api/proposed-actions?status=pending", headers=headers).json()[0]["id"]

    approved = client.post(
        f"/api/proposed-actions/{action_id}/approve",
        headers=headers,
        json={"reviewed_by": "pat"},
    )
    assert approved.status_code == 200
    body = approved.json()
    assert body["status"] == "simulated"
    assert body["reviewed_by"] == "pat"
    assert body["executed_at"]
    assert body["result"]["simulated"] is True
    assert body["result"]["payload"]["amount_dollars"] == 25
    assert calls == [], "test mode must not call adapter.execute_action"


def test_approve_live_mode_calls_execute_action(client: TestClient, monkeypatch):
    calls: list[dict] = []

    def fake_execute(self, account_id, proposed_action):
        calls.append({"account_id": account_id, "proposed_action": proposed_action})
        return {"ok": True, "mock": True, "account_id": account_id}

    monkeypatch.setattr(GoogleAdsAdapter, "execute_action", fake_execute)

    headers = auth_headers()
    bot_id, _ = _seed_budget_bot(client)
    client.post(f"/api/bots/{bot_id}/run", headers=headers, json={"mode": "live"})
    action_id = client.get("/api/proposed-actions?status=pending", headers=headers).json()[0]["id"]

    approved = client.post(
        f"/api/proposed-actions/{action_id}/approve",
        headers=headers,
        json={"reviewed_by": "pat"},
    )
    assert approved.status_code == 200
    body = approved.json()
    assert body["status"] == "executed"
    assert body["result"]["ok"] is True
    assert len(calls) == 1
    assert calls[0]["account_id"] == "9998887777"
    assert calls[0]["proposed_action"]["action_type"] == "update_budget"


def test_cannot_approve_or_reject_twice(client: TestClient):
    headers = auth_headers()
    bot_id, _ = _seed_budget_bot(client)
    client.post(f"/api/bots/{bot_id}/run", headers=headers, json={"mode": "test"})
    action_id = client.get("/api/proposed-actions?status=pending", headers=headers).json()[0]["id"]

    assert client.post(f"/api/proposed-actions/{action_id}/approve", headers=headers).status_code == 200
    assert client.post(f"/api/proposed-actions/{action_id}/approve", headers=headers).status_code == 409
    assert client.post(f"/api/proposed-actions/{action_id}/reject", headers=headers).status_code == 409


def test_cannot_reject_then_approve(client: TestClient):
    headers = auth_headers()
    bot_id, _ = _seed_budget_bot(client)
    client.post(f"/api/bots/{bot_id}/run", headers=headers, json={"mode": "test"})
    action_id = client.get("/api/proposed-actions?status=pending", headers=headers).json()[0]["id"]

    assert client.post(f"/api/proposed-actions/{action_id}/reject", headers=headers).status_code == 200
    assert client.post(f"/api/proposed-actions/{action_id}/approve", headers=headers).status_code == 409


def test_action_log_includes_simulated_and_rejected(client: TestClient):
    headers = auth_headers()
    bot_a, _ = _seed_budget_bot(client)
    # second bot for a reject path
    bot_b = client.post(
        "/api/bots",
        headers=headers,
        json={
            "name": "Reject Bot",
            "platform_accounts": {"google_ads": {"customer_id": "111"}},
        },
    ).json()["id"]
    client.post(
        f"/api/bots/{bot_b}/tasks",
        headers=headers,
        json={"task_type_key": "google_ads.propose_budget_shift"},
    )

    client.post(f"/api/bots/{bot_a}/run", headers=headers, json={"mode": "test"})
    client.post(f"/api/bots/{bot_b}/run", headers=headers, json={"mode": "test"})

    actions = client.get("/api/proposed-actions?status=pending", headers=headers).json()
    by_bot = {a["bot_id"]: a["id"] for a in actions}
    client.post(f"/api/proposed-actions/{by_bot[bot_a]}/approve", headers=headers)
    client.post(f"/api/proposed-actions/{by_bot[bot_b]}/reject", headers=headers)

    today = date.today().isoformat()
    log_a = client.get(f"/api/action-log?bot_id={bot_a}&date={today}", headers=headers).json()
    log_b = client.get(f"/api/action-log?bot_id={bot_b}&date={today}", headers=headers).json()

    statuses_a = [
        e["data"]["status"] for e in log_a if e["kind"] == "proposed_action"
    ]
    statuses_b = [
        e["data"]["status"] for e in log_b if e["kind"] == "proposed_action"
    ]
    assert "simulated" in statuses_a
    assert "rejected" in statuses_b


def test_missing_run_fails_closed_to_test_mode(fake_db, monkeypatch):
    """If the parent run is gone, approve must not live-write."""
    calls: list = []
    monkeypatch.setattr(
        GoogleAdsAdapter,
        "execute_action",
        lambda self, *a, **k: calls.append(True) or {},
    )

    # Seed bot + orphan proposed action (run missing)
    bot_ref = db_mod.collection(db_mod.BOTS).document()
    bot_ref.set(
        {
            "name": "Orphan",
            "description": "",
            "platform_accounts": {"google_ads": {"customer_id": "1"}},
            "active": True,
        }
    )
    action_ref = db_mod.collection(db_mod.PROPOSED_ACTIONS).document()
    action_ref.set(
        {
            "run_id": "missing-run",
            "bot_id": bot_ref.id,
            "task_id": "t1",
            "platform": "google_ads",
            "action_type": "update_budget",
            "payload": {"amount_dollars": 10},
            "status": "pending",
            "created_at": __import__("datetime").datetime.now(
                __import__("datetime").timezone.utc
            ),
            "reviewed_by": None,
            "reviewed_at": None,
            "executed_at": None,
            "result": None,
        }
    )

    result = approvals.approve_action(action_ref.id, reviewed_by="safety")
    assert result.status == "simulated"
    assert calls == []


def test_executor_unit_never_invokes_execute_on_action_task(monkeypatch, fake_db):
    calls: list = []
    monkeypatch.setattr(
        GoogleAdsAdapter,
        "execute_action",
        lambda self, *a, **k: calls.append(True) or {},
    )
    monkeypatch.setattr(
        google_ads_mod,
        "get_google_ads_adapter",
        lambda **kw: GoogleAdsAdapter(use_mock=True),
    )

    bot = Bot(
        id="b1",
        name="Unit",
        platform_accounts={"google_ads": {"customer_id": "42"}},
    )
    # Persist bot for any lookups
    db_mod.collection(db_mod.BOTS).document("b1").set(bot.model_dump(exclude={"id"}))

    task = Task(
        id="t1",
        bot_id="b1",
        task_type_key="google_ads.propose_budget_shift",
        params={"shift_amount_dollars": 10},
        schedule="0 * * * *",
        enabled=True,
    )
    db_mod.collection(db_mod.TASKS).document("t1").set(task.model_dump(exclude={"id"}))

    run = executor.run_single_task(bot, task, mode="live")
    assert run.status == "success"
    assert calls == []

    actions = executor.list_proposed_actions(bot_id="b1", status_filter="pending")
    assert len(actions) == 1
    assert actions[0].status == "pending"
