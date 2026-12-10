"""Each account gets its own register. Requires DATABASE_URL."""

import os
import uuid

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="needs DATABASE_URL")


def test_second_account_gets_its_own_register(monkeypatch):
    from app import main
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    client_a = TestClient(main.app)
    client_b = TestClient(main.app)
    first = client_a.post("/api/auth/signup", json={"email": f"o1-{uuid.uuid4().hex[:8]}@example.com", "password": "password-one"})
    second = client_b.post("/api/auth/signup", json={"email": f"o2-{uuid.uuid4().hex[:8]}@example.com", "password": "password-two"})
    assert first.status_code == 200 and second.status_code == 200
    assert first.json()["packageId"] != second.json()["packageId"]
