# Environment variables

Set these in the Render dashboard. Never commit values to git.

| Variable | Value | Notes |
|---|---|---|
| `DATABASE_URL` | `postgresql://<user>:<password>@<neon-host>/<db>?sslmode=require` | Neon connection string |
| `OPENAI_API_KEY` | `<gemini-api-key>` | Holds the Gemini key; the name is kept for compatibility |
| `OPENAI_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta/openai/` | Points the OpenAI client at Gemini. Confirm in Task 9 |
| `OPENAI_MODEL` | `<gemini-model-name>` | Set to the Gemini model confirmed in Task 9 |
| `APP_PASSWORD` | `<long-random-invite-code>` | Generate with a password manager |
| `ALLOWED_ORIGIN` | `https://<service-url>` | Public HTTPS URL of the service |
| `PUBLIC_BASE_URL` | `https://<service-url>` | Same URL |
| `BLOB_BACKEND` | `s3` | Originals and rasters go to object storage |
| `S3_BUCKET` | `<r2-bucket-name>` | |
| `S3_ENDPOINT_URL` | `https://<account-id>.r2.cloudflarestorage.com` | R2 endpoint from the dashboard |
| `S3_REGION` | `auto` | R2 uses `auto` |
| `AWS_ACCESS_KEY_ID` | `<r2-access-key-id>` | Scoped to the bucket |
| `AWS_SECRET_ACCESS_KEY` | `<r2-secret-access-key>` | Scoped to the bucket |
| `MAX_UPLOAD_BYTES` | `26214400` | 25 MB |
| `WEB_CONCURRENCY` | `1` | One worker; the rate limiter is per process |
