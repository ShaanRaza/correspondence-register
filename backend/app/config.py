"""Loads configuration from environment variables / backend/.env. Never hard-codes
a credential and never writes one — OPENAI_API_KEY is read from whatever the user
set themselves (shell env or their own .env file), consistent with the rule that
Claude never sees or enters API keys anywhere."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

_BACKEND_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_BACKEND_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    openai_api_key: str | None
    database_url: str
    storage_root: Path
    # Shared-password gate, not real per-user auth: this app has no user model.
    # None means the gate is off (the local-dev default) -- set only when
    # actually deploying somewhere reachable by more than just you.
    app_password: str | None
    allowed_origin: str
    # Google sign-in. Unset simply hides the option -- the app works
    # entirely on email + password without it.
    google_client_id: str | None
    google_client_secret: str | None
    # Public origin, for building the OAuth redirect URI. Derived from the
    # request when unset, which is correct behind Railway's proxy.
    public_base_url: str | None
    # Largest PDF accepted, in bytes. Uploads are read fully into memory, so
    # this bounds the memory one request can take.
    max_upload_bytes: int
    # Where originals and page rasters live: 'local' (container disk, the demo
    # default) or 's3' (any S3-compatible store). Chosen by configuration only.
    blob_backend: str
    s3_bucket: str | None
    s3_endpoint_url: str | None
    s3_region: str


def get_settings() -> Settings:
    return Settings(
        openai_api_key=os.environ.get("OPENAI_API_KEY") or None,
        database_url=os.environ.get(
            "DATABASE_URL", f"postgresql://{os.environ.get('USER', 'postgres')}@localhost:5432/correspondence_register"
        ),
        storage_root=Path(os.environ.get("STORAGE_ROOT", str(_BACKEND_ROOT / "storage"))).resolve(),
        app_password=os.environ.get("APP_PASSWORD") or None,
        allowed_origin=os.environ.get("ALLOWED_ORIGIN", "http://localhost:5173"),
        google_client_id=os.environ.get("GOOGLE_CLIENT_ID") or None,
        google_client_secret=os.environ.get("GOOGLE_CLIENT_SECRET") or None,
        public_base_url=(os.environ.get("PUBLIC_BASE_URL") or "").rstrip("/") or None,
        max_upload_bytes=int(os.environ.get("MAX_UPLOAD_BYTES") or 25 * 1024 * 1024),
        blob_backend=(os.environ.get("BLOB_BACKEND") or "local").strip().lower(),
        s3_bucket=os.environ.get("S3_BUCKET") or None,
        s3_endpoint_url=os.environ.get("S3_ENDPOINT_URL") or None,
        s3_region=os.environ.get("S3_REGION") or "auto",
    )
