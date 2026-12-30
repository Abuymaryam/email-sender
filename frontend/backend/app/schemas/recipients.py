from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class TextIn(BaseModel):
    text: str = Field(max_length=20_000_000)


class ImportTextIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    text: str = Field(max_length=20_000_000)
    consent_confirmed: bool
    consent_note: str | None = Field(default=None, max_length=2000)


class InvalidOut(BaseModel):
    value: str
    line: int
    reason: str


class DuplicateOut(BaseModel):
    email: str
    line: int


class SheetOut(BaseModel):
    name: str
    columns: list[str]


class ValidationOut(BaseModel):
    total_rows: int
    valid_count: int
    invalid_count: int
    duplicate_count: int
    suppressed_count: int
    valid_preview: list[str]
    invalid: list[InvalidOut]
    duplicates: list[DuplicateOut]
    truncated: bool = False
    # only for files
    file_type: str | None = None
    sheets: list[SheetOut] | None = None
    selected_sheet: str | None = None
    selected_column: int | None = None
    columns: list[str] | None = None
    has_header: bool | None = None


class RecipientListOut(BaseModel):
    id: int
    name: str
    source: str
    recipient_count: int
    consent_note: str | None
    created_at: datetime


class ImportResult(BaseModel):
    list: RecipientListOut
    validation: ValidationOut


class RecipientOut(BaseModel):
    id: int
    email: str
    created_at: datetime
