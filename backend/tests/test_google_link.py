"""Google sign-in must not open an account that was created with a password
under the same email. Requires DATABASE_URL pointing at a migrated database."""

import os
import uuid

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="needs DATABASE_URL")


class _Resp:
    def __init__(self, status, payload):
        self.status_code = status
        self._payload = payload

    def json(self):
        return self._payload


class _FakeGoogle:
    def __init__(self, info):
        self.info = info

    def __call__(self, *a, **k):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def post(self, url, data=None):
        return _Resp(200, {"access_token": "tok"})

    def get(self, url, headers=None):
        return _Resp(200, self.info)


@pytest.fixture
def google_env(monkeypatch):
    from app import main
    from app.config import get_settings
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "cid")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "secret")
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    return main


def _fake(monkeypatch, main, email, sub):
    fake = _FakeGoogle({"email": email, "email_verified": True, "sub": sub})
    monkeypatch.setattr(main.httpx, "Client", fake)


def _callback(client, state_nonce="n1"):
    client.cookies.set("cr_oauth_state", state_nonce)
    return client.get(f"/api/auth/google/callback?code=x&state={state_nonce}:")


def test_google_sign_in_does_not_open_password_account(google_env, monkeypatch):
    main = google_env
    email = f"link-{uuid.uuid4().hex[:8]}@example.com"
    TestClient(main.app).post("/api/auth/signup", json={"email": email, "password": "attacker-pass-1"})
    _fake(monkeypatch, main, email, sub=f"g-{uuid.uuid4().hex[:8]}")
    response = _callback(TestClient(main.app))
    assert response.status_code == 409
    assert "cr_session" not in response.cookies
    # The app has no password sign-in screen, so the message must not send the user to one.
    assert "password" not in response.json()["detail"].lower()
    assert "owner" in response.json()["detail"].lower()


def test_google_sign_in_still_works_for_an_already_linked_account(google_env, monkeypatch):
    main = google_env
    email = f"linked-{uuid.uuid4().hex[:8]}@example.com"
    sub = f"g-{uuid.uuid4().hex[:8]}"
    # First sign-in creates a Google-only account (no password exists yet).
    _fake(monkeypatch, main, email, sub=sub)
    first = _callback(TestClient(main.app))
    assert first.status_code == 200
    # The same Google identity signs in again.
    second = _callback(TestClient(main.app))
    assert second.status_code == 200
