import pytest
from fastapi import HTTPException
from app.ratelimit import FailureLimiter


def test_blocks_after_five_failures_in_window():
    limiter = FailureLimiter(max_failures=5, window_seconds=600)
    for _ in range(5):
        limiter.check("unlock:1.2.3.4")
        limiter.record_failure("unlock:1.2.3.4")
    with pytest.raises(HTTPException) as exc:
        limiter.check("unlock:1.2.3.4")
    assert exc.value.status_code == 429


def test_other_clients_are_not_affected():
    limiter = FailureLimiter(max_failures=5, window_seconds=600)
    for _ in range(5):
        limiter.record_failure("unlock:1.2.3.4")
    limiter.check("unlock:5.6.7.8")  # must not raise


def test_signup_invite_guesses_return_429_after_five_wrong_codes(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main

    monkeypatch.setenv("APP_PASSWORD", "correct-invite-code")
    monkeypatch.setattr(main, "_guess_limiter", FailureLimiter(max_failures=5, window_seconds=600))
    client = TestClient(main.app)
    body = {"email": "x@example.com", "password": "long-enough-pw", "inviteCode": "wrong"}
    statuses = [client.post("/api/auth/signup", json=body).status_code for _ in range(6)]
    assert statuses[:5] == [403] * 5
    assert statuses[5] == 429
