# Deployment runbook

Record of what was provisioned. Names and regions only. Secret values live in each provider's dashboard, never in this file or in git.

## Providers

| Role | Provider | Plan | Account owner | Status |
|---|---|---|---|---|
| Postgres (pgvector) | Neon | Free | owner | [ ] created  [ ] pgvector enabled |
| Web service | Render | Free (upgrade to Starter if smoke test runs out of memory) | owner | [ ] created |
| Originals and page rasters | Cloudflare R2 | Free tier | owner | [ ] bucket created  [ ] bucket-scoped key created |
| Extraction model | Google Gemini API | Free tier | owner | [ ] key created |

## Records to fill in (no values)

- Neon project name and region: ____
- Render service name: ____ (repo `ShaanRaza/correspondence-register`, root `Dockerfile`, health check `/api/health`)
- R2 bucket name: ____ (S3 endpoint is the account-specific R2 URL, shown in the R2 dashboard)
- R2 key name: ____ (scoped to the bucket only)
- Gemini key label: ____

## Data policy

- The Gemini free tier may use prompts to improve Google's products.
- Only sample or demo PDFs go through the free Gemini key. Real client letters do not, until the owner moves to a paid tier or another provider and records that change here.

## Provisioning steps

- [ ] Neon: create project, run `CREATE EXTENSION IF NOT EXISTS vector;`, copy connection string into Render as `DATABASE_URL` (with `sslmode=require`).
- [ ] R2: create bucket, create an access key limited to that bucket, copy into Render as `S3_*` and `AWS_*` variables.
- [ ] Gemini: create key in Google AI Studio, set spending limit if offered, copy into Render as `OPENAI_API_KEY`.
- [ ] Render: create the web service from the repo's root `Dockerfile`, then set variables from `ENV.md`.
