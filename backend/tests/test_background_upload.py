"""Uploads return at once with a job id; the ingest runs in the background and
its progress is read from a status endpoint. Requires DATABASE_URL."""

import os
import threading
import time
import uuid

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

pytestmark = pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="needs DATABASE_URL")

PDF = b"%PDF-1.4\n" + b"x" * 64


def _client(monkeypatch):
    from app import main
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-used")
    client = TestClient(main.app, base_url="https://testserver")
    r = client.post("/api/auth/signup", json={
        "email": f"bg-{uuid.uuid4().hex[:8]}@example.com", "password": "password-bg-1"})
    assert r.status_code == 200
    return client, r.json()["packageId"]


def _wait(client, pkg, job_id, want, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = client.get(f"/api/packages/{pkg}/upload-jobs/{job_id}").json()
        if body["status"] in want:
            return body
        time.sleep(0.05)
    raise AssertionError(f"job never reached {want}: {body}")


def _post(client, pkg):
    return client.post(f"/api/packages/{pkg}/documents",
                       files={"file": ("a.pdf", PDF, "application/pdf")})


def test_upload_returns_immediately_then_completes(monkeypatch):
    from app import main
    from app.pipeline.ingest import IngestResult
    client, pkg = _client(monkeypatch)
    release = threading.Event()

    def slow_ingest(**kwargs):
        release.wait(5)
        return IngestResult(document_sha256="abc", is_duplicate=False,
                            extraction_run_id="run-1", letter_ids=["l1", "l2"],
                            matched_existing=[])

    monkeypatch.setattr(main, "_ingest_blocking", slow_ingest)

    r = _post(client, pkg)
    # Returned while the ingest is still blocked: the request does not wait.
    assert r.status_code == 202
    job_id = r.json()["job_id"]
    assert r.json()["status"] == "processing"
    assert client.get(f"/api/packages/{pkg}/upload-jobs/{job_id}").json()["status"] == "processing"

    release.set()
    body = _wait(client, pkg, job_id, {"done", "failed"})
    assert body["status"] == "done"
    assert body["result"]["letters_found"] == 2
    assert body["result"]["document_sha256"] == "abc"
    assert body["result"]["is_duplicate"] is False


def test_extraction_error_is_reported_on_the_job(monkeypatch):
    from app import main
    from app.pipeline.ingest import IngestResult
    client, pkg = _client(monkeypatch)
    monkeypatch.setattr(main, "_ingest_blocking", lambda **kw: IngestResult(
        document_sha256="abc", is_duplicate=False, extraction_run_id=None,
        letter_ids=[], error="Error code: 429"))

    job_id = _post(client, pkg).json()["job_id"]
    body = _wait(client, pkg, job_id, {"done", "failed"})
    assert body["status"] == "failed"
    assert body["error"] == "Extraction failed: Error code: 429"


def test_http_error_inside_the_job_is_reported(monkeypatch):
    from app import main
    client, pkg = _client(monkeypatch)

    def boom(**kwargs):
        raise HTTPException(status_code=500, detail="OCR invariant violation: x")

    monkeypatch.setattr(main, "_ingest_blocking", boom)
    job_id = _post(client, pkg).json()["job_id"]
    body = _wait(client, pkg, job_id, {"done", "failed"})
    assert body["status"] == "failed"
    assert body["error"] == "OCR invariant violation: x"


def test_unexpected_exception_inside_the_job_is_reported(monkeypatch):
    from app import main
    client, pkg = _client(monkeypatch)

    def boom(**kwargs):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(main, "_ingest_blocking", boom)
    job_id = _post(client, pkg).json()["job_id"]
    body = _wait(client, pkg, job_id, {"done", "failed"})
    assert body["status"] == "failed"
    assert "disk on fire" in body["error"]


def test_database_error_is_reported_in_plain_words(monkeypatch):
    import psycopg
    from app import main
    client, pkg = _client(monkeypatch)

    def boom(**kwargs):
        raise psycopg.errors.DeadlockDetected(
            "deadlock detected\nDETAIL: Process 25363 waits for ShareLock on transaction 28293")

    monkeypatch.setattr(main, "_ingest_blocking", boom)
    job_id = _post(client, pkg).json()["job_id"]
    body = _wait(client, pkg, job_id, {"done", "failed"})
    assert body["status"] == "failed"
    assert "Upload the file again" in body["error"]
    assert "Process 25363" not in body["error"]  # no database internals shown to the user


def test_another_account_cannot_read_the_job(monkeypatch):
    from app import main
    from app.pipeline.ingest import IngestResult
    owner, pkg = _client(monkeypatch)
    monkeypatch.setattr(main, "_ingest_blocking", lambda **kw: IngestResult(
        document_sha256="abc", is_duplicate=False, extraction_run_id=None, letter_ids=[]))
    job_id = _post(owner, pkg).json()["job_id"]

    other, other_pkg = _client(monkeypatch)
    # Same job id, asked through the other account's own package and through the owner's.
    assert other.get(f"/api/packages/{other_pkg}/upload-jobs/{job_id}").status_code == 404
    assert other.get(f"/api/packages/{pkg}/upload-jobs/{job_id}").status_code == 404


def test_signed_out_cannot_read_the_job(monkeypatch):
    from app import main
    client, pkg = _client(monkeypatch)
    anon = TestClient(main.app, base_url="https://testserver")
    r = anon.get(f"/api/packages/{pkg}/upload-jobs/{uuid.uuid4()}")
    assert r.status_code == 401


def test_unknown_job_is_404(monkeypatch):
    client, pkg = _client(monkeypatch)
    assert client.get(f"/api/packages/{pkg}/upload-jobs/{uuid.uuid4()}").status_code == 404


def test_validation_errors_are_still_immediate(monkeypatch):
    client, pkg = _client(monkeypatch)
    r = client.post(f"/api/packages/{pkg}/documents",
                    files={"file": ("x.pdf", b"not a pdf", "application/pdf")})
    assert r.status_code == 400
