"""Shared pytest fixtures."""

from __future__ import annotations

import base64

import pytest
from fastapi.testclient import TestClient

from app.core import db as db_mod
from app.core.config import get_settings
from app.main import app
from tests.fakes import FakeFirestore


@pytest.fixture(autouse=True)
def clear_caches():
    get_settings.cache_clear()
    get_db = getattr(db_mod, "get_db", None)
    if get_db is not None and hasattr(get_db, "cache_clear"):
        get_db.cache_clear()
    yield
    get_settings.cache_clear()
    if get_db is not None and hasattr(get_db, "cache_clear"):
        get_db.cache_clear()


@pytest.fixture
def fake_db(monkeypatch) -> FakeFirestore:
    store = FakeFirestore()

    def _get_db():
        return store

    monkeypatch.setattr(db_mod, "get_db", _get_db)
    # collection() calls get_db(); patching get_db is enough if collection uses it live
    return store


@pytest.fixture
def client(monkeypatch, fake_db: FakeFirestore):
    monkeypatch.setenv("BASIC_AUTH_USERNAME", "admin")
    monkeypatch.setenv("BASIC_AUTH_PASSWORD", "secret")
    get_settings.cache_clear()
    with TestClient(app) as c:
        yield c


def auth_headers(username: str = "admin", password: str = "secret") -> dict[str, str]:
    token = base64.b64encode(f"{username}:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}"}
