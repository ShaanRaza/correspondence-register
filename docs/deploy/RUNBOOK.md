# Deployment runbook

Record of what was provisioned. Names and regions only. Secret values live in each provider's dashboard, never in this file or in git.

## Providers

| Role | Provider | Plan | Account owner | Status |
|---|---|---|---|---|
| Postgres (pgvector) | Neon | Free | owner | [x] created  [x] pgvector enabled |
| Web service | Render | Free (upgrade to Starter if smoke test runs out of memory) | owner | [x] created  [x] env vars set  [x] deployed, `/api/health` ok |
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

## End-user smoke test, 11 Dec 2026

Run on the live site as a second Google account, with the fictional `docs/deploy/sample/sample-letter.pdf` only.

- Sign-in with Google: pass. A new account gets its own empty register.
- Upload: pass after three fixes to the environment, none to the code. The storage key was re-entered; `S3_BUCKET` was corrected; the Google key was replaced with one from a project with no unpaid balance (402); `OPENAI_MODEL` moved from `gemini-2.5-flash` to `gemini-3.5-flash-lite` (404, model closed to new keys).
- Result: 1 letter in the register. Letter ref, date, subject, chainage and clause extracted. Parties unresolved, as the sample names none.
- Original PDF download: pass (valid PDF, same size). Page image: pass. Field highlight boxes: present, `exact` validation on chainage.
- Timing: about 25 to 35 seconds of OCR for 2 pages on the free instance, plus a wake-up of up to a minute after idle. A longer letter will take proportionally longer.
- Not checked in the UI: search box. Not checked: a real multi-page letter.

### Pre-launch checks, 11 Dec 2026

Passed on the live site:
- Signed-out requests to letters, original, page image, fields and upload all return 401.
- A signed-in account asking for another account's register, package or upload gets 404.
- A text file, and a non-PDF sent as PDF, are refused with 400 and a plain reason.
- Search (press Enter) finds the letter. Click on a letter opens the viewer; the page image and highlight boxes load.

Findings, not yet fixed:
- The register shows "No documents match these filters." while letters are still loading, so a slow first load reads as an empty register.
- The viewer's field list shows the date as `2024-06-14`; the design rules require `14 Jun 2024`.
- First load of the viewer took about 15 seconds on an idle free instance.
- Not tested: a letter longer than 2 pages; Google sign-in for an account that is not a listed test user (check that the OAuth consent screen is published); the free Gemini daily request cap across many users.

