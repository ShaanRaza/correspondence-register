# Correspondence Register: Hardening and Deployment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix the security and correctness problems found in the current code, then deploy a private, working instance that can be shown to a prospective client.

**Architecture:** One FastAPI service that serves the API and the built React UI on one origin, backed by PostgreSQL (with pgvector) and a blob store for original PDFs and page rasters. Part A fixes problems in the existing code. Part B moves blob storage off container-local disk and deploys.

**Tech Stack:** Python 3.11, FastAPI, psycopg 3, OpenAI SDK (`gpt-4o-mini` by default), Tesseract (English + Hindi), poppler, React, TypeScript, Vite, PostgreSQL 16+ with pgvector, Docker.

**Spec:** `PRODUCT.md`, `PIPELINE.md`, `STACK.md`, `DATA_MODEL.md`, `db/schema.sql`. Where these disagree with the code, the code is the reference for behaviour and this plan records the fix.

## Global Constraints

- Originals are immutable once written; `LocalBlobStore.put(..., immutable=True)` must keep refusing overwrites (`backend/app/pipeline/storage.py`).
- Every route that returns register content must call an `assert_owns_*` check in `backend/app/auth.py` before reading data.
- The OpenAI key typed in the browser is used for one request and never persisted, logged, or written to disk (`backend/app/main.py`, upload handler).
- No `rm -rf`, no `DROP`, no destructive schema change on an existing database. Bootstrap only adds (`backend/app/bootstrap.py`).
- Session cookies are `httponly`, `secure`, `samesite=lax` (`_set_session_cookie`, `main.py`). Do not weaken them.

## Review Focus

These are the inputs and conditions most likely to bite a real user that no current test exercises. Each line is pinned to a test in the task that owns the code.

1. **Wrong access code repeated many times.** `/api/auth/unlock` and `/api/auth/signup` accept unlimited guesses. Expected: after 5 wrong codes from one client in 10 minutes, respond 429. (Task 1)
2. **Password account and Google account with the same email.** A Google sign-in with a verified email matches an existing password account by email and links to it. Expected: the Google sign-in must not open an account whose password was set by someone else. (Task 2)
3. **Very large upload.** `await file.read()` loads the whole file into memory with no limit. Expected: files over 25 MB return 413 before being read into memory. (Task 3)
4. **Upload of a non-PDF file with a `.pdf` name, or a corrupt PDF.** Expected: a clean 400 or 502 with a message, not a 500. (Task 3)
5. **Backend unreachable or package lookup fails in the browser.** `frontend/src/App.tsx` and `frontend/src/linear-ui/LinearApp.tsx` fall back to fictional fixture letters. Expected: a real register is never silently replaced by fixture data, and the UI says so. (Task 4)
6. **Restart after upload.** Page rasters are on container-local disk. Expected: after a redeploy, click-to-locate still works for every document. (Task 6)
7. **Second account on a shared instance.** The first signup adopts any unowned package (`_create_register_for`). Expected: a second account always gets its own register. (Task 2)

---

## Part A: Problems in the current code

### Task 0: Establish a baseline

**Files:**
- Test: `backend/tests/` (existing)

**Interfaces:**
- Consumes: nothing
- Produces: a recorded baseline of which tests pass before any change

- [ ] **Step 1: Create a local database**

Run:
```bash
createdb correspondence_register_test
psql -d correspondence_register_test -f db/schema.sql
psql -d correspondence_register_test -c "CREATE EXTENSION IF NOT EXISTS pg_trgm;"
```
Expected: no errors. (If `schema.sql` fails on the pgvector extension, install pgvector first or follow `SETUP.md`.)

- [ ] **Step 2: Install backend and run the existing tests**

Run:
```bash
cd backend && python3.11 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
DATABASE_URL=postgresql://$(whoami)@localhost/correspondence_register_test pytest -q
```
Expected: record the pass/fail count in the PR description. Any failure here is pre-existing; do not fix it under this task.

- [ ] **Step 3: Build the frontend**

Run:
```bash
cd frontend && npm ci && npm run build
```
Expected: `dist/` is produced with no TypeScript errors. Record any warnings.

- [ ] **Step 4: Commit nothing.** This task only records a baseline.

---

### Task 1: Rate-limit access-code guesses

**Files:**
- Create: `backend/app/ratelimit.py`
- Modify: `backend/app/main.py` (`signup` at ~line 209, `unlock_uploads` at ~line 431)
- Test: `backend/tests/test_ratelimit.py`

**Interfaces:**
- Consumes: `get_settings().app_password` (existing)
- Produces: `class FailureLimiter` with `check(key: str) -> None` (raises `HTTPException(429)`) and `record_failure(key: str) -> None`, and `reset(key: str) -> None`. Keys are `f"unlock:{client_ip}"` and `f"signup:{client_ip}"`.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_ratelimit.py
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
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd backend && pytest tests/test_ratelimit.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.ratelimit'`

- [ ] **Step 3: Implement `FailureLimiter` in `backend/app/ratelimit.py`**

In-memory, per process. Uses a dict of key to list of failure timestamps, pruned on each call. Thread-safe with a `threading.Lock`. Document in the module docstring that it is per-process, which is correct while the service runs a single worker (`WEB_CONCURRENCY=1`) and must be replaced by a shared store before scaling out.

- [ ] **Step 4: Wire it into `unlock_uploads` and `signup`**

In `unlock_uploads`: call `limiter.check(f"unlock:{client_ip}")` before comparing the code; on mismatch call `limiter.record_failure(...)` before raising 403; on success call `limiter.reset(...)`. Take `client_ip` from `request.client.host`. Do the same in `signup` for the invite code, with key `signup:{client_ip}`.

- [ ] **Step 5: Run the test to verify it passes**

Run: `cd backend && pytest tests/test_ratelimit.py -v`
Expected: PASS (2 tests)

- [ ] **Step 6: Commit**

```bash
git add backend/app/ratelimit.py backend/app/main.py backend/tests/test_ratelimit.py
git commit -m "fix: rate-limit access-code guesses on unlock and signup"
```

---

### Task 2: Close the Google-link and first-account paths

**Files:**
- Modify: `backend/app/main.py` (`google_callback` at ~line 320–400, `_create_register_for` at ~line 160)
- Test: `backend/tests/test_google_link.py`, `backend/tests/test_register_ownership.py`

**Interfaces:**
- Consumes: `FailureLimiter` (not needed here), existing `users` and `packages` tables
- Produces: `google_callback` returns HTTP 409 with a plain message when a verified Google email matches an existing password account that has no `google_sub`. It never creates a session for that account.

- [ ] **Step 1: Write the failing test for auto-link**

```python
# backend/tests/test_google_link.py
def test_google_sign_in_does_not_open_password_account(db_conn, client, fake_google):
    # A password account already exists for the email (created by someone else)
    make_user(db_conn, email="a@example.com", password="attacker-pass", google_sub=None)
    fake_google.verified_email("a@example.com", sub="g-123")
    response = client.get("/api/auth/google/callback?code=x&state=y", cookies=valid_state_cookie())
    assert response.status_code == 409
    assert "cr_session" not in response.cookies
```

Adapt the fixtures to the existing test helpers in `backend/tests/` (check `test_jobs_integration.py` for the pattern).

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd backend && pytest tests/test_google_link.py -v`
Expected: FAIL (currently returns 200 and links the account)

- [ ] **Step 3: Change the lookup in `google_callback`**

Replace `SELECT id FROM users WHERE google_sub = %s OR email = %s` with two lookups: first by `google_sub` (sign in), then, if none, by email. If the email match exists and `google_sub IS NULL`, return 409 with `"An account already exists for this email. Sign in with your password."` Do not link.

- [ ] **Step 4: Write and pass the ownership test**

```python
# backend/tests/test_register_ownership.py
def test_second_account_gets_its_own_register(db_conn, client):
    first = signup(client, "one@example.com", "password-one")
    second = signup(client, "two@example.com", "password-two")
    assert first["packageId"] != second["packageId"]
```

Run it before the change. If it fails, the fix is in `_create_register_for`: only adopt an orphan when the database contains no users yet (`SELECT 1 FROM users LIMIT 1`). Then re-run.

- [ ] **Step 5: Run both test files**

Run: `cd backend && pytest tests/test_google_link.py tests/test_register_ownership.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add backend/app/main.py backend/tests/test_google_link.py backend/tests/test_register_ownership.py
git commit -m "fix: stop auto-linking Google to password accounts; limit orphan adoption"
```

---

### Task 3: Bound uploads and make bad files fail cleanly

**Files:**
- Modify: `backend/app/config.py` (add `max_upload_bytes`, default 25 * 1024 * 1024, env `MAX_UPLOAD_BYTES`)
- Modify: `backend/app/main.py` (`upload_document`, around line 547)
- Test: `backend/tests/test_upload_limits.py`

**Interfaces:**
- Consumes: `Settings.max_upload_bytes` (new)
- Produces: `upload_document` returns 413 when the body exceeds the limit, 400 when the content is not a PDF, and 502 with a message when extraction fails. It never returns a bare 500 for a bad file.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_upload_limits.py
def test_oversize_upload_is_rejected(client, signed_in_unlocked, monkeypatch):
    monkeypatch.setenv("MAX_UPLOAD_BYTES", "1024")
    big = b"%PDF-1.4\n" + b"x" * 2048
    r = client.post(f"/api/packages/{pkg}/documents", files={"file": ("big.pdf", big, "application/pdf")})
    assert r.status_code == 413

def test_non_pdf_bytes_named_pdf_are_rejected(client, signed_in_unlocked):
    r = client.post(f"/api/packages/{pkg}/documents", files={"file": ("x.pdf", b"not a pdf", "application/pdf")})
    assert r.status_code in (400, 502)
    assert r.status_code != 500
```

- [ ] **Step 2: Run to verify failure**

Run: `cd backend && pytest tests/test_upload_limits.py -v`
Expected: FAIL (oversize accepted; or 500 for bad bytes)

- [ ] **Step 3: Implement the limit**

Read at most `max_upload_bytes + 1` bytes: `data = await file.read(settings.max_upload_bytes + 1)`. If `len(data) > max_upload_bytes`, raise `HTTPException(413, "File is larger than 25 MB.")`. Check the `%PDF` magic bytes before calling the pipeline; if missing, raise 400.

- [ ] **Step 4: Run to verify pass**

Run: `cd backend && pytest tests/test_upload_limits.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/config.py backend/app/main.py backend/tests/test_upload_limits.py
git commit -m "fix: cap upload size and reject non-PDF bytes cleanly"
```

---

### Task 4: Stop silent fallback to fixture data

**Files:**
- Modify: `frontend/src/App.tsx` (around lines 20–49)
- Modify: `frontend/src/linear-ui/LinearApp.tsx` (around lines 50–92)
- Modify: `frontend/src/lib/api.ts` (line 13, hard-coded `UPLOAD_PACKAGE_ID`)
- Test: `frontend/src/App.fallback.test.tsx` (new, if the project has a test runner; otherwise a manual check step)

**Interfaces:**
- Consumes: the live API response from `/api/config` and `/api/packages/{id}/letters`
- Produces: when the live fetch fails, the UI shows an error banner `"Could not load your register. Showing no letters."` and renders zero letters. It never renders `fixtureLetters` for a signed-in user.

- [ ] **Step 1: Read the current logic**

Open `frontend/src/App.tsx` lines 20–50. Confirm that `letters = live ? liveLetters : fixtureLetters` falls back to fixtures whenever `live` is false. Note whether `live` is false for a signed-out visitor (fixtures are acceptable only for the logged-out demo, not for a signed-in user).

- [ ] **Step 2: Change the rule**

Show fixtures only when no user is signed in. When signed in and the fetch fails, render an empty register with the error banner. Apply the same rule in `LinearApp.tsx`.

- [ ] **Step 3: Remove the stale package id fallback**

In `frontend/src/lib/api.ts` line 13, replace the hard-coded `"51299903-..."` with `""`, and make the callers handle an empty id by requesting `/api/config`. An empty id must produce an error, not a request to a package that may not exist.

- [ ] **Step 4: Verify**

Run: `cd frontend && npm run build`
Expected: builds with no errors.
Manual check: stop the backend, load the page while signed in, confirm the banner shows and no letters appear.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/App.tsx frontend/src/linear-ui/LinearApp.tsx frontend/src/lib/api.ts
git commit -m "fix: never show fixture letters to a signed-in user when the API fails"
```

---

### Task 5: Make the docs match the code

**Files:**
- Modify: `SETUP.md` (lines 4, 42, 73–80, 88)
- Modify: `STACK.md` (the LLM section, lines ~156–160)
- Modify: `PIPELINE.md` (line 14)
- Modify: `backend/app/pipeline/extract.py` (module docstring, lines 1–8)

**Interfaces:**
- Consumes: the actual provider in `extract.py` (OpenAI SDK, `DEFAULT_MODEL = "gpt-4o-mini"`)
- Produces: docs that name one provider, the one in code

- [ ] **Step 1: Confirm the code's provider**

Run: `grep -n "DEFAULT_MODEL\|from openai" backend/app/pipeline/extract.py`
Expected: `DEFAULT_MODEL = "gpt-4o-mini"` and `from openai import OpenAI`.

- [ ] **Step 2: Update SETUP.md**

Replace every "Gemini" with "OpenAI" (or "OpenAI-compatible key"). Step 5 becomes "Get an OpenAI API key" with the URL `https://platform.openai.com/api-keys`. The browser field is "OpenAI API key". Remove the free-tier claim unless verified.

- [ ] **Step 3: Update STACK.md and PIPELINE.md**

Add a dated note at the top of the LLM section: "Superseded 2026-12-10: extraction uses the OpenAI SDK (`gpt-4o-mini`). See `backend/app/pipeline/extract.py`." Leave the Claude pricing table in place as history.

- [ ] **Step 4: Verify no stale references remain in active docs**

Run: `grep -n -i "gemini" SETUP.md`
Expected: no output.

- [ ] **Step 5: Commit**

```bash
git add SETUP.md STACK.md PIPELINE.md backend/app/pipeline/extract.py
git commit -m "docs: name the actual LLM provider (OpenAI) in setup and stack docs"
```

---

## Part B: Deployment

### Task 6: Move blob storage to object storage

**Files:**
- Modify: `backend/app/pipeline/storage.py` (add `S3BlobStore` matching the `BlobStore` protocol)
- Modify: `backend/app/config.py` (add `blob_backend`, `s3_bucket`, `s3_endpoint_url`, `s3_region`; read `BLOB_BACKEND`, default `local`)
- Modify: `backend/app/main.py` (`download_original` ~line 749–786, `get_page_raster` ~line 827–851): read bytes through the store, not `Path(...).read_bytes()`
- Modify: `backend/app/pipeline/ingest.py` and `backend/app/pipeline/rasterize.py`: write through the store and record the `s3://` URI
- Modify: `backend/pyproject.toml` (add `boto3`)
- Test: `backend/tests/test_blob_store.py` (uses `moto` or a local MinIO container)

**Interfaces:**
- Consumes: `BlobStore` protocol (`put`, `get`, `uri`, `exists`) from `storage.py`
- Produces: `S3BlobStore(bucket, endpoint_url, region)` with the same key layout as `LocalBlobStore` (`documents/{sha[:2]}/{sha}`, `derived/{version}/{sha}/page-NNN.png`). `get_blob_store(settings)` returns the right class.

- [ ] **Step 1: Write the failing round-trip test**

```python
# backend/tests/test_blob_store.py
from app.pipeline.storage import S3BlobStore, original_key, sha256_hex

def test_put_then_get_round_trip(s3_bucket):
    store = S3BlobStore(bucket=s3_bucket, endpoint_url=None, region="ap-south-1")
    data = b"%PDF-1.4 test"
    key = original_key(sha256_hex(data))
    store.put(key, data)
    assert store.get(key) == data
    assert store.exists(key)

def test_immutable_put_refuses_overwrite(s3_bucket):
    store = S3BlobStore(bucket=s3_bucket, endpoint_url=None, region="ap-south-1")
    store.put("documents/aa/aa00", b"one")
    import pytest
    with pytest.raises(FileExistsError):
        store.put("documents/aa/aa00", b"two")
```

- [ ] **Step 2: Run to verify failure**

Run: `cd backend && pytest tests/test_blob_store.py -v`
Expected: FAIL with `ImportError: cannot import name 'S3BlobStore'`

- [ ] **Step 3: Implement `S3BlobStore`**

Use `head_object` for `exists` and for the immutability check in `put`. Use `put_object` with the bytes. `uri(key)` returns `s3://{bucket}/{key}`. `get` raises `FileNotFoundError` on `NoSuchKey`, matching `LocalBlobStore`.

- [ ] **Step 4: Run to verify pass**

Run: `cd backend && pytest tests/test_blob_store.py -v`
Expected: PASS

- [ ] **Step 5: Switch the two read routes to the store**

In `download_original` and `get_page_raster`, replace `Path(row[0].removeprefix("file://")).read_bytes()` with `get_blob_store(settings).get(key)`, where the key is recovered from the stored URI. Keep the `assert_owns_document` checks first. Keep the 404 for missing objects.

- [ ] **Step 6: Commit**

```bash
git add backend/app/pipeline/storage.py backend/app/config.py backend/app/main.py backend/app/pipeline/ingest.py backend/app/pipeline/rasterize.py backend/pyproject.toml backend/tests/test_blob_store.py
git commit -m "feat: add S3-compatible blob store so originals and rasters survive redeploys"
```

---

### Task 7: Choose hosting and provision the services

**Files:**
- Create: `docs/deploy/RUNBOOK.md` (the record of what was provisioned, with no secrets in it)

**Interfaces:**
- Consumes: decisions from the owner (below)
- Produces: a database URL, a bucket, and a web service, each owned by the account holder

- [ ] **Step 1: Confirm the owner's choices** (the owner does these, not the agent)

- Database: Neon free plan (permanent, pgvector included) or a paid Postgres. Confirm pgvector is enabled: `CREATE EXTENSION IF NOT EXISTS vector;`.
- Web service: Render (Docker, root `Dockerfile`), or Railway if it is still on a free trial. Note that the free Render web tier spins down when idle and has about 512 MB of memory, which may not be enough for Tesseract plus a 25 MB PDF. Test with a real document before relying on it.
- Blob storage: Cloudflare R2 (S3-compatible, 10 GB free) or AWS S3.
- AI key: an OpenAI key with a spending limit set in the OpenAI dashboard.

- [ ] **Step 2: Create the buckets and database** (owner, in the provider dashboards)

- [ ] **Step 3: Record the provisioning without secrets**

Write `docs/deploy/RUNBOOK.md` with provider names, region, and the names (not values) of the environment variables.

- [ ] **Step 4: Commit the runbook**

```bash
git add docs/deploy/RUNBOOK.md
git commit -m "docs: record hosting choices and environment variable names"
```

---

### Task 8: Configure the service and deploy

**Files:**
- Modify: `Dockerfile` (no change expected; confirm `CMD` uses `${PORT}`)
- Create: `docs/deploy/ENV.md` (variable names, purpose, and example values with placeholders)

**Interfaces:**
- Consumes: the variables below, set in the host's dashboard
- Produces: a running service at a public HTTPS URL

Environment variables to set in the host dashboard (never in git):

| Variable | Value |
|---|---|
| `DATABASE_URL` | Neon connection string with `sslmode=require` |
| `OPENAI_API_KEY` | owner's key (optional; users can enter their own in the Upload panel) |
| `APP_PASSWORD` | a long random invite code |
| `ALLOWED_ORIGIN` | the public HTTPS URL of the service |
| `PUBLIC_BASE_URL` | the same public HTTPS URL |
| `BLOB_BACKEND` | `s3` |
| `S3_BUCKET`, `S3_ENDPOINT_URL`, `S3_REGION` | from Task 7 |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | bucket credentials, scoped to that bucket only |
| `MAX_UPLOAD_BYTES` | `26214400` (25 MB) |

- [ ] **Step 1: Write `docs/deploy/ENV.md`** with the table above and placeholder values.

- [ ] **Step 2: Deploy from the root `Dockerfile`**

Set the health check path to `/api/health`. Set `WEB_CONCURRENCY=1`.

- [ ] **Step 3: Confirm the service boots**

Run: `curl -s https://<service-url>/api/health`
Expected: a 200 response with the health payload. Check the logs for `[bootstrap] schema applied` on a fresh database, or `[bootstrap] ... skipping` on an existing one.

- [ ] **Step 4: Commit**

```bash
git add docs/deploy/ENV.md
git commit -m "docs: list deployment environment variables and placeholders"
```

---

### Task 9: Smoke test the live deployment

**Files:** none changed

**Interfaces:**
- Consumes: the live URL, `APP_PASSWORD`, and one sample PDF from the 10-document demo set (never a real client letter)
- Produces: a pass/fail record in `docs/deploy/RUNBOOK.md`

- [ ] **Step 1: Sign up with the invite code**

Expected: 200 and a `cr_session` cookie marked `Secure`, `HttpOnly`, `SameSite=Lax`. A wrong invite code returns 403, and six wrong codes return 429 (Task 1).

- [ ] **Step 2: Unlock uploads and upload one sample PDF**

Expected: the document appears in the register within a few minutes, with letters, dates and chainages extracted.

- [ ] **Step 3: Check click-to-locate and the original**

Open a letter's extracted value. Expected: the page image loads and the value is highlighted. Download the original: the bytes match the SHA-256 shown in the UI.

- [ ] **Step 4: Redeploy and repeat Step 3**

Trigger a redeploy. Expected: the same page image and original still load (Task 6).

- [ ] **Step 5: Record the result**

Write the outcome, date and version to `docs/deploy/RUNBOOK.md`.

- [ ] **Step 6: Commit**

```bash
git add docs/deploy/RUNBOOK.md
git commit -m "docs: record smoke test results for live deployment"
```

---

## Plan notes

- Part A can be done in any order except Task 0 comes first. Tasks 1–3 touch `main.py`, so do them one at a time to avoid merge conflicts.
- Task 6 changes the storage path. Do it after Part A so the fixes are tested against the current storage code first.
- The owner (not the agent) creates accounts, sets secrets, and approves spend. The agent writes code and docs only.
- Do not show this deployment to anyone outside the intended audience until Tasks 1, 2, and 3 pass. Upload is the only action that spends the owner's API credit.
