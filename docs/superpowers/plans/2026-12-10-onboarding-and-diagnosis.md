# Signed-in loading fix, sign-in guidance, and end-user smoke test Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (inline, recommended for this size) or superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Find and fix why a signed-in user sees "Loading…" on the live site, make the sign-in screen and empty register explain what to do, and prove an end user can get through sign-in, upload, view, and download.

**Architecture:** Frontend-only changes in `frontend/src/AuthGate.tsx` and the empty-state of the register views, plus one backend copy fix in `backend/app/main.py`. No schema changes. The diagnosis task comes first because the cause is not yet known. The smoke test runs on the deployed site after the PR is merged to `main` and Render auto-deploys.

**Tech Stack:** React, TypeScript, Vite (frontend); FastAPI, psycopg, pytest (backend); Render auto-deploy from `main`; built-in browser for the smoke test.

**Spec:** This plan is the spec. The user-facing requirements are: (1) the live site works for a signed-in user; (2) a visitor can tell what to do without help; (3) an end user can complete sign-in, upload, view and download.

## Global Constraints

- Backend suite stays green: `sh .superpowers/sdd/<workspace>/test-all.sh` must report all passing (currently 36 passed).
- Frontend stays type-clean and buildable: `npm run build` in `frontend/` must succeed (there is no frontend test runner; this is the existing ruling).
- No real client correspondence in tests, screenshots, demo data or the smoke test. Use a generated sample PDF only.
- No secrets (keys, connection strings, OAuth secrets) in the repo, in docs, or in chat.
- Copy must not mention "password", "invite code" or "not configured" in a way that confuses a visitor. Owner-only setup details belong in `docs/deploy/`, not in the UI.
- Follow `CLAUDE.md`, `PRODUCT.md` and `DESIGN.md`: factual labels, no onboarding or tutorial tone, no illustrations, no modals over data, no tooltips carrying data, light mode only, desktop only at 1366×768 minimum. Run `/impeccable audit` on every touched screen.
- Work happens on a branch cut from `main`, merged by the user via PR. Nothing is pushed to `main` directly.

## Review Focus

1. A signed-in account with zero letters shows a blank register. Expected: the factual label `No letters in this register.` beside the upload control.
2. The Google-account-already-exists case returns the message "Sign in with your password." That is wrong for this app, because no password sign-in exists in the UI. Expected: a message that says the account was created another way and points to the owner.
3. A stranger's upload of a non-PDF or an oversized file. Expected: the existing 400/413 message is shown in the upload panel, not a silent failure.
4. Back/forward navigation and the cached page after sign-out. Expected: signed-out users see the sign-in screen, not a stale register.
5. The sign-in card and empty register at the 1366×768 minimum. Expected: text wraps; no horizontal scroll; the Google button fully visible.

Each line above gets a test in its owning task below.

---

### Task 1: Diagnose and fix the stuck "Loading…" for a signed-in user

**Files:**
- Modify: `frontend/src/AuthGate.tsx` (only if the cause is here)
- Modify: `frontend/src/linear-ui/LinearApp.tsx` or `frontend/src/App.tsx` (only if the cause is in the register load)
- Test: `frontend/` has no runner; verify with `npm run build` and the browser check in Step 4.

**Interfaces:**
- Consumes: `fetchSession()` in `frontend/src/lib/api.ts` (returns `Session`, times out after 8000 ms, falls back to `DEFAULT_SESSION`).
- Produces: nothing for later tasks, except a confirmed root cause recorded in the commit message.

- [ ] **Step 1: Reproduce in the built-in browser and capture console and network**

Load `https://correspondence-register.onrender.com/` in the built-in browser while signed in. Load the browser's console tools (`mcp__remote-devices__Claude_Browser__read_console_messages`, `read_network_requests`). Record every failed request and console error.

Expected: either a failing request (with status and URL) or a JavaScript exception. If neither, record that and move to Step 2.

- [ ] **Step 2: Check the server side for the same requests**

Run in the built-in browser: `/api/auth/me`, `/api/config`, and the register letters endpoint the app calls on load. Expected: all 200 for the signed-in session. If any returns 5xx or hangs, the cause is server-side; fix it with a backend test that reproduces the status first.

- [ ] **Step 3: Fix the root cause with a regression check**

Implement the smallest change that removes the cause. If the cause is a frontend exception on load, reproduce it with `npm run build` plus a manual load, then fix it. If it is a hang in `fetchSession` or the register fetch, confirm the timeout path renders something visible (a message, not a blank "Loading…").

Run: `cd frontend && npm run build` — Expected: build succeeds.

- [ ] **Step 4: Verify in the browser**

Reload the live site after the PR is merged and Render has deployed. Expected: the register renders with the signed-in account's packageId. Record the result in `docs/deploy/RUNBOOK.md` under a new "Verified" line.

- [ ] **Step 5: Commit**

```bash
git add frontend/src
git commit -m "fix: <root cause in one line>"
```

---

### Task 2: Sign-in screen explains what to do

**Files:**
- Modify: `frontend/src/AuthGate.tsx` (sign-in card, lines roughly 85–117)
- Modify: `backend/app/main.py` (the 409 message in the Google callback, around line 376)
- Test: `backend/tests/test_google_link.py` (new assertion for the message text)

**Interfaces:**
- Consumes: `session.googleEnabled` (already in `Session`, from `/api/auth/me`).
- Produces: the message string `"An account already exists for this email. Contact the owner to recover it."` (used by the test below).

- [ ] **Step 1: Write the failing test for the 409 copy**

In `backend/tests/test_google_link.py`, add:

```python
def test_existing_email_conflict_does_not_send_user_to_a_password_form(...):
    # Use the same fixture pattern as test_google_sign_in_does_not_open_password_account.
    r = client.get("/api/auth/google/callback?...")  # same setup as the existing 409 test
    assert r.status_code == 409
    assert "password" not in r.json()["detail"].lower()
```

- [ ] **Step 2: Run it to verify it fails**

Run: `cd backend && pytest tests/test_google_link.py -v -k password_form`
Expected: FAIL, because the current detail contains "password".

- [ ] **Step 3: Change the message in `backend/app/main.py`**

Replace the detail string at the 409 with: `"An account already exists for this email. Contact the owner to recover it."`

Run the test again. Expected: PASS.

- [ ] **Step 4: Rewrite the sign-in card in `frontend/src/AuthGate.tsx`**

Keep the sign-in card's heading and its one-line description as factual labels, for example `Correspondence Register` and `Sign in with Google to open your register.` When `session.googleEnabled` is false, show `Sign-in unavailable. Contact the register owner.` The owner-facing setup detail moves to `docs/deploy/RUNBOOK.md`. No steps list and no tutorial copy.

Keep the invite field behaviour unchanged (it only appears when `needsInvite` is true).

Run: `cd frontend && npm run build` — Expected: build succeeds.

- [ ] **Step 5: Check the card at 1366×768**

In the built-in browser, load the sign-in card at 1366×768. Expected: text wraps, nothing overlaps, the Google button is fully visible. Record the check in the commit message.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/AuthGate.tsx backend/app/main.py backend/tests/test_google_link.py
git commit -m "feat: explain sign-in steps and fix misleading conflict message"
```

---

### Task 3: Factual empty state for an empty register

**Files:**
- Modify: `frontend/src/linear-ui/LinearApp.tsx` (the empty state when `letters.length === 0`)
- Modify: `frontend/src/App.tsx` only if the classic UI is still reachable (`#classic`)

**Interfaces:**
- Consumes: the existing `letters` array in both apps.
- Produces: nothing for later tasks.

- [ ] **Step 1: Find the current empty markup**

Find where `letters` renders and what shows when it is empty. Record the component and line in the commit message.

- [ ] **Step 2: Replace it with the factual label**

Show `No letters in this register.` in the register's body text style, with the existing upload control beside it. No panel, no illustration, no steps. CLAUDE.md voice: labels, not sentences of guidance.

- [ ] **Step 3: Check at 1366×768**

Capture an empty register at 1366×768 in the built-in browser. Expected: the label and upload control are visible, with no overlap with the toolbar.

Run: `cd frontend && npm run build` — Expected: build succeeds.

- [ ] **Step 4: Commit**

```bash
git add frontend/src
git commit -m "feat: factual empty-register label"
```

---

### Task 4: Upload errors are visible to the user

**Files:**
- Modify: `frontend/src/linear-ui/LinearApp.tsx` (the upload handler's error path)
- Test: manual browser check, because there is no frontend runner; backend 400/413 behaviour is already covered by `backend/tests/test_upload_limits.py`.

**Interfaces:**
- Consumes: the backend responses `400 "That file is not a PDF."` and `413 "That file is too large to process."`.
- Produces: nothing for later tasks.

- [ ] **Step 1: Trace the upload error path**

Find where the upload response's `detail` is read. Confirm the message reaches the upload status area.

- [ ] **Step 2: Fix any path that drops the message**

If a path swallows the error, show `detail` in the upload status line.

- [ ] **Step 3: Check both errors in the browser**

Upload a `.txt` file renamed to `.pdf` (expect the "not a PDF" message). Upload a file over 25 MB (expect the "too large" message). Capture the status line for each.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/linear-ui/LinearApp.tsx
git commit -m "fix: show upload rejection reasons to the user"
```

---

### Task 5: End-user smoke test on the live site

**Files:**
- Modify: `docs/deploy/RUNBOOK.md` (record results; no values)
- Create: `docs/deploy/sample/sample-letter.pdf` (generated, two pages, fictional text only; no real correspondence)

**Interfaces:**
- Consumes: the live site and a Google account that is **not** the owner's main account (or a second account the owner signs in with). The owner chooses the account; the agent does not create accounts.
- Produces: the recorded result in `docs/deploy/RUNBOOK.md`.

- [ ] **Step 1: Generate the sample PDF**

Create a two-page fictional letter with a date, a reference number and a sentence about a delivery. Save to `docs/deploy/sample/sample-letter.pdf`. Verify with `pdfinfo` that it has two pages.

- [ ] **Step 2: Sign in as an end user**

In a fresh browser profile (or the owner's second Google account), open the live site and sign in with Google. Expected: the new account sees the empty-register label (Task 3).

- [ ] **Step 3: Upload, view, search, download**

Upload `sample-letter.pdf`. Expected: at least one letter appears. Click a letter; expected: the page image and the extracted fields show. Search for the reference number; expected: the letter is found. Download the original; expected: the same PDF comes back.

- [ ] **Step 4: Record results**

Add to `docs/deploy/RUNBOOK.md` a dated "Smoke test" section listing each step as pass or fail, with the failing message if any. No account emails, keys or URLs with tokens.

- [ ] **Step 5: Commit**

```bash
git add docs/deploy/RUNBOOK.md docs/deploy/sample/sample-letter.pdf
git commit -m "docs: record end-user smoke test results"
```

---

### Task 6: Final check and PR

**Files:** none changed unless a check fails.

- [ ] **Step 1: Run the backend suite**

Run: `sh .superpowers/sdd/<workspace>/test-all.sh`
Expected: all passing.

- [ ] **Step 2: Run the frontend build**

Run: `cd frontend && npm run build`
Expected: success.

- [ ] **Step 3: Review against Review Focus**

Check each of the five items against the code and the browser checks above. Record each as "covered by <test or check>" in the PR description.

- [ ] **Step 4: Open the PR**

Push the branch and open a PR into `main`. The user merges; Render auto-deploys.

---

## Open questions for the owner

- **Decision needed:** you asked for a home page or tutorial. `CLAUDE.md`, `PRODUCT.md` and `DESIGN.md` ban onboarding tone and tutorial-style empty states. This plan follows those documents and uses factual labels. To allow a tutorial, the documents must change in the same commit, and that is your call.
- Which Google account will run the Task 5 smoke test?
