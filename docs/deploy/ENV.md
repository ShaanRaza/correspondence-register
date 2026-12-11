# Environment variables

Set these in the Render dashboard. Never commit values to git.

| Variable | Value | Notes |
|---|---|---|
| `DATABASE_URL` | `postgresql://<user>:<password>@<neon-host>/<db>?sslmode=require` | Neon connection string |
| `OPENAI_API_KEY` | `<gemini-api-key>` | Holds the Gemini key; the name is kept for compatibility |
| `OPENAI_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta/openai/` | Points the OpenAI client at Gemini. Confirm in Task 9 |
| `OPENAI_MODEL` | `gemini-3.5-flash-lite` | Confirmed working on 11 Dec 2026. Google retires models for new keys without notice (`gemini-2.5-flash` returned 404); when uploads fail, read the error text in the Upload dialog |
| `APP_PASSWORD` | `<long-random-invite-code>` | Generate with a password manager |
| `ALLOWED_ORIGIN` | `https://correspondence-register.onrender.com` | Public HTTPS URL of the service |
| `PUBLIC_BASE_URL` | `https://correspondence-register.onrender.com` | Same URL |
| `BLOB_BACKEND` | `s3` | Originals and rasters go to object storage |
| `S3_BUCKET` | `correspondance-register` | Private bucket |
| `S3_ENDPOINT_URL` | `https://s3.filebase.io` | Filebase S3 endpoint (not the `.com` IPFS endpoint) |
| `S3_REGION` | `auto` | Filebase's S3 endpoint uses `auto` |
| `AWS_ACCESS_KEY_ID` | `<filebase-access-key-id>` | Scoped to the bucket |
| `AWS_SECRET_ACCESS_KEY` | `<filebase-secret-access-key>` | Scoped to the bucket |
| `MAX_UPLOAD_BYTES` | `26214400` | 25 MB |
| `WEB_CONCURRENCY` | `1` | One worker; the rate limiter is per process |
