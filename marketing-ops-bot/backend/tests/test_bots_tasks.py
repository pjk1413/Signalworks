"""Bot and Task CRUD API tests (step 2)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import auth_headers


def test_create_and_list_bots(client: TestClient):
    headers = auth_headers()
    created = client.post(
        "/api/bots",
        headers=headers,
        json={
            "name": "Acme Ads",
            "description": "Primary ad bot",
            "platform_accounts": {"google_ads": {"customer_id": "123"}},
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["id"]
    assert body["name"] == "Acme Ads"
    assert body["active"] is True
    assert body["platform_accounts"]["google_ads"]["customer_id"] == "123"
    assert body["created_at"]
    assert body["updated_at"]

    listed = client.get("/api/bots", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["id"] == body["id"]


def test_get_update_delete_bot(client: TestClient):
    headers = auth_headers()
    bot_id = client.post("/api/bots", headers=headers, json={"name": "Temp"}).json()["id"]

    got = client.get(f"/api/bots/{bot_id}", headers=headers)
    assert got.status_code == 200
    assert got.json()["name"] == "Temp"

    patched = client.patch(
        f"/api/bots/{bot_id}",
        headers=headers,
        json={"name": "Renamed", "active": False},
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "Renamed"
    assert patched.json()["active"] is False

    deleted = client.delete(f"/api/bots/{bot_id}", headers=headers)
    assert deleted.status_code == 204

    missing = client.get(f"/api/bots/{bot_id}", headers=headers)
    assert missing.status_code == 404


def test_bot_not_found(client: TestClient):
    headers = auth_headers()
    assert client.get("/api/bots/does-not-exist", headers=headers).status_code == 404
    assert client.patch("/api/bots/does-not-exist", headers=headers, json={"name": "x"}).status_code == 404
    assert client.delete("/api/bots/does-not-exist", headers=headers).status_code == 404


def test_task_crud_scoped_to_bot(client: TestClient):
    headers = auth_headers()
    bot_id = client.post("/api/bots", headers=headers, json={"name": "Task Bot"}).json()["id"]

    created = client.post(
        f"/api/bots/{bot_id}/tasks",
        headers=headers,
        json={
            "task_type_key": "google_ads.check_performance",
            "params": {"lookback_days": 7},
            "schedule": "0 */6 * * *",
        },
    )
    assert created.status_code == 201
    task = created.json()
    assert task["bot_id"] == bot_id
    assert task["task_type_key"] == "google_ads.check_performance"
    assert task["params"]["lookback_days"] == 7
    assert task["enabled"] is True

    listed = client.get(f"/api/bots/{bot_id}/tasks", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    patched = client.patch(
        f"/api/tasks/{task['id']}",
        headers=headers,
        json={"enabled": False, "schedule": "0 9 * * *"},
    )
    assert patched.status_code == 200
    assert patched.json()["enabled"] is False
    assert patched.json()["schedule"] == "0 9 * * *"

    deleted = client.delete(f"/api/tasks/{task['id']}", headers=headers)
    assert deleted.status_code == 204
    assert client.get(f"/api/bots/{bot_id}/tasks", headers=headers).json() == []


def test_create_task_requires_existing_bot(client: TestClient):
    headers = auth_headers()
    response = client.post(
        "/api/bots/missing-bot/tasks",
        headers=headers,
        json={"task_type_key": "google_ads.check_performance"},
    )
    assert response.status_code == 404


def test_delete_bot_cascades_tasks(client: TestClient):
    headers = auth_headers()
    bot_id = client.post("/api/bots", headers=headers, json={"name": "Cascade"}).json()["id"]
    task_id = client.post(
        f"/api/bots/{bot_id}/tasks",
        headers=headers,
        json={"task_type_key": "google_ads.check_performance"},
    ).json()["id"]

    assert client.delete(f"/api/bots/{bot_id}", headers=headers).status_code == 204
    assert client.patch(f"/api/tasks/{task_id}", headers=headers, json={"enabled": True}).status_code == 404


def test_bots_require_auth(client: TestClient):
    assert client.get("/api/bots").status_code == 401
    assert client.post("/api/bots", json={"name": "Nope"}).status_code == 401
