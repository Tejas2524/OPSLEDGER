"""Shared test fixtures: temp database, frozen clock, no LLM keys."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app import clock, config, db, seed

FIXED_NOW = datetime(2026, 12, 30, 6, 0, tzinfo=timezone.utc)


@pytest.fixture()
def conn(tmp_path, monkeypatch):
    """Fresh seeded database with time frozen at FIXED_NOW."""
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(config, "RETRY_BACKOFF_SECONDS", 0.0)
    clock.set_clock(lambda: FIXED_NOW)
    db.init_db()
    connection = db.connect()
    with db.transaction(connection):
        seed.seed(connection)
    yield connection
    connection.close()
    clock.reset_clock()


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """API test client with its own seeded database."""
    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "api.db"))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(config, "RETRY_BACKOFF_SECONDS", 0.0)
    clock.set_clock(lambda: FIXED_NOW)
    with TestClient(app) as test_client:
        yield test_client
    clock.reset_clock()
