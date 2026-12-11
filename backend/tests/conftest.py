"""Shared pytest fixtures for ZENITH AI using an isolated test database."""
import asyncio
import os
from pathlib import Path

TEST_DB_PATH = Path(__file__).resolve().parent.parent / "nexus_test.db"
if TEST_DB_PATH.exists():
    TEST_DB_PATH.unlink()

os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_DB_PATH.as_posix()}"

import pytest
from fastapi.testclient import TestClient

from backend.app.db.session import init_db
from backend.app.main import app


@pytest.fixture(scope="session", autouse=True)
def initialize_database():
    asyncio.run(init_db())
    yield
    if TEST_DB_PATH.exists():
        try:
            TEST_DB_PATH.unlink()
        except OSError:
            pass


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def auth_headers(client: TestClient):
    res = client.post(
        "/api/auth/login",
        json={"email": "demo@zenith.ai", "password": "ZenithDemo2026!"},
    )
    assert res.status_code == 200
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
