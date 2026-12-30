from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class SuppressionAddIn(BaseModel):
    text: str = Field(max_length=2_000_000)
    reason: str = "manual"
    note: str | None = Field(default=None, max_length=500)


class SuppressionOut(BaseModel):
    id: int
    email: str
    reason: str
    note: str | None
    created_at: datetime


class SettingsOut(BaseModel):
    settings: dict[str, str]


class SettingsIn(BaseModel):
    settings: dict[str, str]


class LogOut(BaseModel):
    id: int
    created_at: datetime
    campaign_id: int | None
    campaign_name: str | None
    sender_email: str | None
    recipient_email: str
    template_name: str | None
    status: str
    status_label: str
    attempt_no: int
    smtp_code: int | None
    smtp_response: str | None
    error_message: str | None


class AuditOut(BaseModel):
    id: int
    created_at: datetime
    user_email: str | None
    action: str
    entity_type: str | None
    entity_id: str | None
    detail: dict | None
