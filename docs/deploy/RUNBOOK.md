# Deployment runbook

Record of what was provisioned. Names and regions only. Secret values live in each provider's dashboard, never in this file or in git.

## Providers

| Role | Provider | Plan | Account owner | Status |
|---|---|---|---|---|
| Postgres (pgvector) | Neon | Free | owner | [x] created  [x] pgvector enabled |
| Web service | Render | Free (upgrade to Starter if smoke test runs out of memory) | owner | [x] created  [ ] env vars set  [ ] deployed, `/api/health` ok |
| Originals and page rasters | Filebase (S3-compatible, `s3.filebase.io`) | Free tier, no card | owner | [ ] account created  [ ] private bucket created  [ ] bucket-scoped key created |
| Extraction model | Google Gemini API | Free tier | owner | [ ] key created |

## Records to fill in (no values)

- Neon project: `Correspondance Register` (ID `patient-mud-14082578`), AWS Asia Pacific 1 (Singapore), free plan, default branch `production`, no IP restrictions
- Render service: ID `srv-dcd6ap6q1p3s739ps280`, URL `https://correspondence-register.onrender.com` (repo `ShaanRaza/correspondence-register`, root `Dockerfile`, health check `/api/health`)
- Filebase bucket name: `correspondance-register` (private; default)
- Filebase access key label: ____ (scoped to the bucket)
- Gemini key label: ____

## Storage limits

- Free tier: 5 GB stored and 5 GB of egress per month. No card is required, and there are no overage charges.
- Over the storage cap, uploads fail with 403, and existing files stay in place. Filebase's docs describe the bandwidth cap inconsistently (some pages say reads fail, others say the account goes read-only). Check the bucket usage page in the Task 9 smoke test and before any real use.

## Data policy

- The Gemini free tier may use prompts to improve Google's products.
- Only sample or demo PDFs go through the free Gemini key. Real client letters do not, until the owner moves to a paid tier or another provider and records that change here.
- Keep the Filebase bucket private. Do not create public buckets.

## Provisioning steps

- [ ] Neon: create project, run `CREATE EXTENSION IF NOT EXISTS vector;`, copy connection string into Render as `DATABASE_URL` (with `sslmode=require`).
- [ ] Filebase: create private bucket, create an access key limited to that bucket, copy into Render as `S3_*` and `AWS_*` variables.
- [ ] Gemini: create key in Google AI Studio, set spending limit if offered, copy into Render as `OPENAI_API_KEY`.
- [ ] Render: create the web service from the repo's root `Dockerfile`, then set variables from `ENV.md`.

## Uploads run in the background (11 Dec 2026)

`POST /api/packages/{id}/documents` now validates the file, returns `202` with a `job_id`, and runs the ingest on a background thread. The page polls `GET /api/packages/{id}/upload-jobs/{job_id}` every 3 s until the job is `done` or `failed`. Reason: a real scan took 100+ s per page on the free instance, and the browser dropped the connection ("Load failed") before the request finished.

- Job state is kept in process memory. A restart or deploy during an upload loses the job record; the status endpoint then answers 404 and the page says the upload was interrupted. Nothing half-extracted is published, so uploading the file again is safe.
- Failed or finished jobs are dropped after 6 hours; at most 500 are held.
- Speed is unchanged. Set `RASTER_DPI=200` on Render to cut OCR time by about half (accuracy tradeoff on small print).

## Upload speed, measured (13 Dec 2026)

Same fictional 10-page letter, 200 DPI: 44 s on a 2-core workspace (about 4 s per page: 0.9 s render, 3.5 s tesseract), against more than 7 minutes unfinished on the Render free instance. A real one-page letter took 104 s and 249 s there. The code is not the bottleneck; the free instance's CPU is. The upload panel tells people to expect 1 to 4 minutes per page.

## Concurrent uploads into one package deadlocked (13 Dec 2026)

Symptom: with several files uploading at once, most failed with `DeadlockDetected ... while locking tuple in relation "packages"`.

Cause: each upload inserts an `extraction_runs` row first, which holds a key-share lock on its `packages` row until commit. The later serial allocation used `SELECT ... FOR UPDATE` on that row, which conflicts with another upload's key-share lock, so two uploads waited on each other.

Fix: `_allocate_serial` in `backend/app/pipeline/ingest.py` now uses one `UPDATE ... RETURNING`, which queues instead of deadlocking. Test: `backend/tests/test_serial_allocation_concurrency.py`. Database errors in an upload job now show "The database could not save this file. Upload the file again." instead of the raw message; the raw message goes to the server log.
