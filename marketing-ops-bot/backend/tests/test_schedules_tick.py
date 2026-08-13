"""Schedules collection + /internal/tick (30-minute slot model)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.core import db as db_mod
from app.core import schedules as schedules_service
from app.core.config import get_settings
from tests.conftest import auth_headers


@pytest.fixture(autouse=True)
def mock_ads(monkeypatch):
    monkeypatch.setenv("GOOGLE_ADS_USE_MOCK", "true")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("INTERNAL_TICK_TOKEN", "tick-secret")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _seed_bot_task(client: TestClient) -> tuple[str, str]:
    headers = auth_headers()
    bot = client.post(
        "/api/bots",
        headers=headers,
        json={
            "name": "Sched Bot",
            "platform_accounts": {"google_ads": {"customer_id": "123"}},
        },
    ).json()
    task = client.post(
        f"/api/bots/{bot['id']}/tasks",
        headers=headers,
        json={"task_type_key": "google_ads.check_performance", "params": {"lookback_days": 7}},
    ).json()
    return bot["id"], task["id"]


def test_schedule_crud(client: TestClient):
    headers = auth_headers()
    bot_id, task_id = _seed_bot_task(client)

    created = client.post(
        "/api/schedules",
        headers=headers,
        json={
            "bot_id": bot_id,
            "task_id": task_id,
            "every_n_slots": 2,
            "mode": "test",
            "label": "every hour",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["every_n_slots"] == 2
    assert body["enabled"] is True
    assert body["next_run_at"]

    listed = client.get(f"/api/schedules?bot_id={bot_id}", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    patched = client.patch(
        f"/api/schedules/{body['id']}",
        headers=headers,
        json={"enabled": False, "every_n_slots": 4},
    )
    assert patched.status_code == 200
    assert patched.json()["enabled"] is False
    assert patched.json()["every_n_slots"] == 4

    assert client.delete(f"/api/schedules/{body['id']}", headers=headers).status_code == 204
    assert client.get(f"/api/schedules/{body['id']}", headers=headers).status_code == 404


def test_advance_next_run_alignment():
    base = datetime(2026, 7, 31, 15, 17, 45, tzinfo=timezone.utc)
    aligned = schedules_service.align_to_slot(base)
    assert aligned == datetime(2026, 7, 31, 15, 0, tzinfo=timezone.utc)
    nxt = schedules_service.advance_next_run(base, every_n_slots=2)
    assert nxt == datetime(2026, 7, 31, 16, 0, tzinfo=timezone.utc)


def test_tick_runs_due_and_advances(client: TestClient):
    headers = auth_headers()
    bot_id, task_id = _seed_bot_task(client)

    past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    sched = client.post(
        "/api/schedules",
        headers=headers,
        json={
            "bot_id": bot_id,
            "task_id": task_id,
            "every_n_slots": 1,
            "mode": "test",
            "next_run_at": past,
        },
    ).json()

    # Tick requires token, not basic auth
    bad = client.post("/internal/tick")
    assert bad.status_code == 401

    tick = client.post("/internal/tick", headers={"X-Tick-Token": "tick-secret"})
    assert tick.status_code == 200, tick.text
    body = tick.json()
    assert body["due_count"] == 1
    assert len(body["ran"]) == 1
    assert body["ran"][0]["status"] == "success"
    assert body["ran"][0]["schedule_id"] == sched["id"]

    updated = client.get(f"/api/schedules/{sched['id']}", headers=headers).json()
    assert updated["last_run_at"]
    assert updated["next_run_at"] > past

    # Second tick should not re-run (next_run_at in the future)
    tick2 = client.post("/internal/tick", headers={"X-Tick-Token": "tick-secret"})
    assert tick2.json()["due_count"] == 0
    assert tick2.json()["ran"] == []


def test_tick_skips_inactive_bot_but_advances(client: TestClient):
    headers = auth_headers()
    bot_id, task_id = _seed_bot_task(client)
    client.patch(f"/api/bots/{bot_id}", headers=headers, json={"active": False})

    past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    sched = client.post(
        "/api/schedules",
        headers=headers,
        json={
            "bot_id": bot_id,
            "task_id": task_id,
            "every_n_slots": 1,
            "next_run_at": past,
        },
    ).json()

    tick = client.post("/internal/tick", headers={"X-Tick-Token": "tick-secret"})
    assert tick.status_code == 200
    assert tick.json()["ran"] == []
    assert tick.json()["skipped"][0]["reason"] == "bot_inactive"

    updated = client.get(f"/api/schedules/{sched['id']}", headers=headers).json()
    assert updated["next_run_at"] > past


def test_delete_bot_cascades_schedules(client: TestClient):
    headers = auth_headers()
    bot_id, task_id = _seed_bot_task(client)
    sched_id = client.post(
        "/api/schedules",
        headers=headers,
        json={"bot_id": bot_id, "task_id": task_id, "every_n_slots": 1},
    ).json()["id"]

    assert client.delete(f"/api/bots/{bot_id}", headers=headers).status_code == 204
    assert client.get(f"/api/schedules/{sched_id}", headers=headers).status_code == 404


def test_task_schedule_string_not_required_for_tick(client: TestClient, fake_db):
    """Tick uses schedules collection only — task.schedule cron is unused."""
    headers = auth_headers()
    bot_id, task_id = _seed_bot_task(client)
    # Ensure schedules collection is what drives execution
    assert list(fake_db.collection(db_mod.SCHEDULES).stream()) == []
    client.post(
        "/api/schedules",
        headers=headers,
        json={
            "bot_id": bot_id,
            "task_id": task_id,
            "every_n_slots": 1,
            "next_run_at": (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat(),
        },
    )
    tick = client.post("/internal/tick", headers={"X-Tick-Token": "tick-secret"})
    assert len(tick.json()["ran"]) == 1
