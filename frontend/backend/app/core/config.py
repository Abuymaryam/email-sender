"""Application configuration, loaded from environment variables (or a local .env file).

Nothing secret is hard-coded here. Required secrets have no default on purpose, so the
application refuses to start with a clear error if they are missing.
"""
from __future__ import annotations

from functools import lru_cache

from cryptography.fernet import Fernet
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore"
    )

    # --- General -----------------------------------------------------------------
    env: str = "development"  # development | production | test
    log_level: str = "INFO"
    enable_docs: bool = True

    # --- Infrastructure ----------------------------------------------------------
    database_url: str = "postgresql+psycopg://emailsender:emailsender@localhost:5432/emailsender"
    redis_url: str = "redis://localhost:6379/0"

    # --- Secrets (no defaults: must be provided) -----------------------------------
    secret_key: str = Field(min_length=32)
    # One or more Fernet keys, comma separated. The FIRST key encrypts new data; all keys
    # can decrypt, which allows key rotation.
    encryption_key: str

    # --- Auth ----------------------------------------------------------------------
    access_token_expire_minutes: int = 480
    admin_email: str | None = None
    admin_password: str | None = None

    # --- HTTP ----------------------------------------------------------------------
    cors_origins: str = "http://localhost:5173"
    # Public URL of the API, used to build unsubscribe links inside emails.
    public_base_url: str = "http://localhost:8000"
    rate_limit_backend: str = "memory"  # memory | redis
    rate_limit_per_minute: int = 240
    login_rate_limit_per_minute: int = 10

    # --- Uploads -------------------------------------------------------------------
    max_upload_mb: int = 5
    max_import_rows: int = 200_000

    # --- SMTP ----------------------------------------------------------------------
    smtp_timeout_seconds: int = 30
    # When true, Test Connection / Send Test Email run inside the Celery worker so the web
    # service never needs outbound SMTP access (Render free web services block it).
    smtp_via_worker: bool = True
    smtp_worker_wait_seconds: int = 45
    smtp_tls_verify: bool = True
    # Allows unencrypted SMTP. Only for local mock servers; refused in production.
    allow_insecure_smtp: bool = False

    # --- Queue / dispatcher -----------------------------------------------------------
    celery_eager: bool = False  # run tasks inline (used by the automated tests)
    dispatch_interval_seconds: int = 10
    dispatch_batch_size: int = 200
    dispatch_horizon_seconds: int = 60
    maintenance_interval_seconds: int = 60

    @field_validator("database_url")
    @classmethod
    def _normalise_database_url(cls, v: str) -> str:
        # Render / Heroku style URLs use postgres:// or postgresql://
        if v.startswith("postgres://"):
            v = "postgresql://" + v[len("postgres://") :]
        if v.startswith("postgresql://"):
            v = "postgresql+psycopg://" + v[len("postgresql://") :]
        return v

    @field_validator("encryption_key")
    @classmethod
    def _validate_encryption_key(cls, v: str) -> str:
        keys = [k.strip() for k in v.split(",") if k.strip()]
        if not keys:
            raise ValueError("ENCRYPTION_KEY must contain at least one Fernet key")
        for k in keys:
            try:
                Fernet(k.encode())
            except Exception as exc:  # noqa: BLE001
                raise ValueError(
                    "ENCRYPTION_KEY is not a valid Fernet key. Generate one with: "
                    "python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
                ) from exc
        return ",".join(keys)

    @model_validator(mode="after")
    def _production_checks(self) -> "Settings":
        if self.env == "production":
            if self.allow_insecure_smtp:
                raise ValueError("ALLOW_INSECURE_SMTP must be false in production")
            if not self.smtp_tls_verify:
                raise ValueError("SMTP_TLS_VERIFY must be true in production")
            if "change-me" in self.secret_key.lower():
                raise ValueError("SECRET_KEY still has the placeholder value")
            if self.public_base_url.startswith("http://localhost"):
                raise ValueError("PUBLIC_BASE_URL must be the public https URL of the API in production")
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    @property
    def encryption_keys(self) -> list[str]:
        return self.encryption_key.split(",")

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
