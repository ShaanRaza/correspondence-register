"""Upload size cap and magic-byte check. Requires DATABASE_URL."""

import os
import uuid

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="needs DATABASE_URL")


@pytest.fixture
def signed_in(monkeypatch):
    from app import main
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-used")
    # Session cookies are Secure, so the test client must speak HTTPS to send them.
    client = TestClient(main.app, base_url="https://testserver")
    r = client.post("/api/auth/signup", json={
        "email": f"up-{uuid.uuid4().hex[:8]}@example.com", "password": "password-up-1"})
    assert r.status_code == 200
    return client, r.json()["packageId"]


def test_oversize_upload_is_rejected(signed_in, monkeypatch):
    client, pkg = signed_in
    monkeypatch.setenv("MAX_UPLOAD_BYTES", "1024")
    big = b"%PDF-1.4\n" + b"x" * 2048
    r = client.post(f"/api/packages/{pkg}/documents",
                    files={"file": ("big.pdf", big, "application/pdf")})
    assert r.status_code == 413


def test_non_pdf_bytes_named_pdf_are_rejected(signed_in):
    client, pkg = signed_in
    r = client.post(f"/api/packages/{pkg}/documents",
                    files={"file": ("x.pdf", b"not a pdf", "application/pdf")})
    assert r.status_code == 400
