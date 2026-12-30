from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class TemplateIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    subject: str = Field(min_length=1, max_length=300)
    body: str = Field(min_length=1, max_length=200_000)
    body_format: Literal["text", "html"] = "text"
    is_active: bool = True


class TemplateUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    subject: str | None = Field(default=None, min_length=1, max_length=300)
    body: str | None = Field(default=None, min_length=1, max_length=200_000)
    body_format: Literal["text", "html"] | None = None
    is_active: bool | None = None


class TemplateOut(BaseModel):
    id: int
    name: str
    subject: str
    body: str
    body_format: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class TemplatePreviewIn(BaseModel):
    subject: str = Field(max_length=300)
    body: str = Field(max_length=200_000)
    body_format: Literal["text", "html"] = "text"
    sample_email: str = "recipient@example.com"


class TemplatePreviewOut(BaseModel):
    subject: str
    body: str
    body_format: str
