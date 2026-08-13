"""Smoke tests for the backend skeleton (step 1)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import auth_headers


def test_health_is_public(client: TestClient):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "marketing-ops-bot"


def test_ping_requires_auth(client: TestClient):
    response = client.get("/api/ping")
    assert response.status_code == 401
    assert "WWW-Authenticate" in response.headers


def test_ping_rejects_bad_credentials(client: TestClient):
    response = client.get("/api/ping", headers=auth_headers(password="wrong"))
    assert response.status_code == 401


def test_ping_accepts_valid_credentials(client: TestClient):
    response = client.get("/api/ping", headers=auth_headers())
    assert response.status_code == 200
    assert response.json() == {"message": "pong"}
