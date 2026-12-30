from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class CampaignCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    recipient_list_id: int
    sender_account_ids: list[int] = Field(min_length=1, max_length=50)
    template_ids: list[int] | None = None  # default: every active template


class StartIn(BaseModel):
    confirm: bool = False


class CampaignOut(BaseModel):
    id: int
    name: str
    status: str
    recipient_list_name: str | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    total: int
    sent: int
    pending: int
    failed: int
    skipped: int
    cancelled: int
    progress: float
    sender_account_ids: list[int] = []


class JobOut(BaseModel):
    id: int
    recipient_email: str
    status: str
    attempts: int
    sender_email: str | None
    template_name: str | None
    sent_at: datetime | None
    last_error: str | None
    unconfirmed: bool
    smtp_code: int | None
    created_at: datetime
