from __future__ import annotations

import re
from datetime import datetime
from typing import Literal

from email_validator import EmailNotValidError, validate_email
from pydantic import BaseModel, Field, field_validator, model_validator

from app.utils.time import is_valid_timezone

_HOST_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9\-\.]{0,251}[A-Za-z0-9])?$")


def _norm_email(v: str) -> str:
    try:
        return validate_email(v.strip(), check_deliverability=False, allow_smtputf8=False).normalized.lower()
    except EmailNotValidError as exc:
        raise ValueError(str(exc)) from exc


class _AccountFields(BaseModel):
    @field_validator("smtp_host", check_fields=False)
    @classmethod
    def _host(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip().lower()
        if not _HOST_RE.match(v):
            raise ValueError("SMTP host must be a valid host name such as smtp.hostinger.com")
        return v

    @field_validator("timezone", check_fields=False)
    @classmethod
    def _tz(cls, v: str | None) -> str | None:
        if v is not None and not is_valid_timezone(v):
            raise ValueError("Unknown timezone. Use an IANA name such as Asia/Karachi or UTC")
        return v


class AccountCreate(_AccountFields):
    name: str | None = Field(default=None, max_length=120)
    email: str
    smtp_host: str = "smtp.hostinger.com"
    smtp_port: int = Field(default=465, ge=1, le=65535)
    encryption: Literal["ssl", "starttls", "none"] = "ssl"
    username: str | None = Field(default=None, max_length=255)  # defaults to the email address
    password: str = Field(min_length=1, max_length=512)
    daily_target: int = Field(default=500, ge=1, le=100_000)
    provider_daily_limit: int | None = Field(default=None, ge=1, le=1_000_000)
    limit_verified: bool = False
    hourly_limit: int | None = Field(default=None, ge=1, le=100_000)
    per_minute_limit: int | None = Field(default=None, ge=1, le=10_000)
    delay_seconds: float = Field(default=3.0, ge=0, le=3600)
    timezone: str = "UTC"

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return _norm_email(v)

    @model_validator(mode="after")
    def _limit_rules(self) -> "AccountCreate":
        if self.limit_verified and self.provider_daily_limit is None:
            raise ValueError("Enter the provider's daily limit before marking it as verified")
        return self


class AccountUpdate(_AccountFields):
    name: str | None = Field(default=None, max_length=120)
    email: str | None = None
    smtp_host: str | None = None
    smtp_port: int | None = Field(default=None, ge=1, le=65535)
    encryption: Literal["ssl", "starttls", "none"] | None = None
    username: str | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, min_length=1, max_length=512)  # omit to keep the stored one
    daily_target: int | None = Field(default=None, ge=1, le=100_000)
    provider_daily_limit: int | None = Field(default=None, ge=1, le=1_000_000)
    limit_verified: bool | None = None
    hourly_limit: int | None = Field(default=None, ge=1, le=100_000)
    per_minute_limit: int | None = Field(default=None, ge=1, le=10_000)
    delay_seconds: float | None = Field(default=None, ge=0, le=3600)
    timezone: str | None = None
    clear_hourly_limit: bool = False
    clear_per_minute_limit: bool = False

    @field_validator("email")
    @classmethod
    def _email(cls, v: str | None) -> str | None:
        return _norm_email(v) if v is not None else v


class AccountOut(BaseModel):
    """Never contains the password or the encrypted password."""

    id: int
    name: str | None
    email: str
    smtp_host: str
    smtp_port: int
    encryption: str
    username: str
    password_set: bool = True
    status: str  # connected | disconnected | authentication_failed | connection_error | disabled
    is_enabled: bool
    last_connected_at: datetime | None
    last_error: str | None
    daily_target: int
    provider_daily_limit: int | None
    limit_verified: bool
    hourly_limit: int | None
    per_minute_limit: int | None
    delay_seconds: float
    timezone: str
    effective_daily_cap: int
    sent_today: int
    remaining_today: int
    failed_total: int
    created_at: datetime


class TestEmailIn(BaseModel):
    to_email: str

    @field_validator("to_email")
    @classmethod
    def _email(cls, v: str) -> str:
        return _norm_email(v)


class ActionResult(BaseModel):
    ok: bool
    message: str
    account: AccountOut | None = None
