"""All database tables.

Design notes
- Statuses are stored as short strings guarded by CHECK constraints (simple to migrate).
- email_jobs holds the live state of every message; email_logs is an append-only history.
- send_slots records every reserved SMTP send per account. Daily / hourly / per-minute
  allowances are computed from it under a row lock on the account, so several workers can
  never over-allocate an account.
- Campaign templates are snapshotted at campaign creation, so editing or deleting a template
  later never changes what an existing campaign sends.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.enums import (
    AccountStatus,
    BodyFormat,
    CampaignStatus,
    Encryption,
    JobStatus,
    LogStatus,
    SuppressionReason,
    check_in,
)

TZ = DateTime(timezone=True)
MAX_TEMPLATES = 10


def _created() -> Mapped[datetime]:
    return mapped_column(TZ, server_default=func.now(), nullable=False)


def _updated() -> Mapped[datetime]:
    return mapped_column(TZ, server_default=func.now(), onupdate=func.now(), nullable=False)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="admin", server_default="admin")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = _created()
    last_login_at: Mapped[datetime | None] = mapped_column(TZ)

    __table_args__ = (CheckConstraint("email = lower(email)", name="ck_users_email_lower"),)


class SenderAccount(Base):
    __tablename__ = "sender_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str | None] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    smtp_host: Mapped[str] = mapped_column(String(255), nullable=False)
    smtp_port: Mapped[int] = mapped_column(Integer, nullable=False)
    encryption: Mapped[str] = mapped_column(String(10), nullable=False)
    username: Mapped[str] = mapped_column(String(255), nullable=False)
    password_encrypted: Mapped[str] = mapped_column(Text, nullable=False)  # Fernet token
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default=AccountStatus.DISCONNECTED.value,
        server_default=AccountStatus.DISCONNECTED.value,
    )
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    last_connected_at: Mapped[datetime | None] = mapped_column(TZ)
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()

    limit: Mapped["SendingLimit"] = relationship(
        back_populates="account", uselist=False, cascade="all, delete-orphan", lazy="joined"
    )

    __table_args__ = (
        CheckConstraint(check_in("status", AccountStatus), name="ck_sender_accounts_status"),
        CheckConstraint(check_in("encryption", Encryption), name="ck_sender_accounts_encryption"),
        CheckConstraint("smtp_port BETWEEN 1 AND 65535", name="ck_sender_accounts_port"),
        CheckConstraint("email = lower(email)", name="ck_sender_accounts_email_lower"),
    )


class SendingLimit(Base):
    __tablename__ = "sending_limits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sender_account_id: Mapped[int] = mapped_column(
        ForeignKey("sender_accounts.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    # The application target (configurable, default 500). NOT a guaranteed provider allowance.
    daily_target: Mapped[int] = mapped_column(Integer, nullable=False, default=500, server_default="500")
    # The provider's real allowance for this mailbox. Must be entered by the administrator.
    provider_daily_limit: Mapped[int | None] = mapped_column(Integer)
    limit_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    hourly_limit: Mapped[int | None] = mapped_column(Integer)
    per_minute_limit: Mapped[int | None] = mapped_column(Integer)
    delay_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=3.0, server_default="3")
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC", server_default="UTC")
    next_free_at: Mapped[datetime | None] = mapped_column(TZ)
    updated_at: Mapped[datetime] = _updated()

    account: Mapped[SenderAccount] = relationship(back_populates="limit")

    __table_args__ = (
        CheckConstraint("daily_target >= 1", name="ck_limits_daily_target"),
        CheckConstraint("provider_daily_limit IS NULL OR provider_daily_limit >= 1", name="ck_limits_provider"),
        CheckConstraint("hourly_limit IS NULL OR hourly_limit >= 1", name="ck_limits_hourly"),
        CheckConstraint("per_minute_limit IS NULL OR per_minute_limit >= 1", name="ck_limits_minute"),
        CheckConstraint("delay_seconds >= 0", name="ck_limits_delay"),
    )


class EmailTemplate(Base):
    __tablename__ = "email_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    body_format: Mapped[str] = mapped_column(String(10), nullable=False, default="text", server_default="text")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()

    __table_args__ = (
        CheckConstraint(check_in("body_format", BodyFormat), name="ck_templates_format"),
        # Case-insensitive unique names
        Index("uq_email_templates_name_lower", func.lower(name), unique=True),
    )


class RecipientList(Base):
    __tablename__ = "recipient_lists"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)  # manual | csv | xlsx
    consent_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    consent_note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _created()

    __table_args__ = (
        CheckConstraint("source IN ('manual', 'csv', 'xlsx')", name="ck_recipient_lists_source"),
        # A list may only exist if the administrator confirmed they are authorised to contact it.
        CheckConstraint("consent_confirmed = true", name="ck_recipient_lists_consent"),
    )


class Recipient(Base):
    __tablename__ = "recipients"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    list_id: Mapped[int] = mapped_column(ForeignKey("recipient_lists.id", ondelete="CASCADE"), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    created_at: Mapped[datetime] = _created()

    __table_args__ = (
        UniqueConstraint("list_id", "email", name="uq_recipients_list_email"),
        CheckConstraint("email = lower(email)", name="ck_recipients_email_lower"),
        Index("ix_recipients_email", "email"),
    )


class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=CampaignStatus.DRAFT.value,
        server_default=CampaignStatus.DRAFT.value,
    )
    recipient_list_id: Mapped[int | None] = mapped_column(ForeignKey("recipient_lists.id", ondelete="SET NULL"))
    recipient_list_name: Mapped[str | None] = mapped_column(String(160))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    rr_cursor: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=4, server_default="4")
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()
    started_at: Mapped[datetime | None] = mapped_column(TZ)
    completed_at: Mapped[datetime | None] = mapped_column(TZ)
    cancelled_at: Mapped[datetime | None] = mapped_column(TZ)

    __table_args__ = (
        CheckConstraint(check_in("status", CampaignStatus), name="ck_campaigns_status"),
        Index("ix_campaigns_status", "status"),
    )


class CampaignTemplate(Base):
    """Immutable snapshot of a template taken when the campaign is created."""

    __tablename__ = "campaign_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False)
    template_id: Mapped[int | None] = mapped_column(ForeignKey("email_templates.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    body_format: Mapped[str] = mapped_column(String(10), nullable=False, default="text", server_default="text")

    __table_args__ = (Index("ix_campaign_templates_campaign", "campaign_id"),)


class CampaignSender(Base):
    __tablename__ = "campaign_senders"

    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), primary_key=True)
    sender_account_id: Mapped[int] = mapped_column(
        ForeignKey("sender_accounts.id", ondelete="CASCADE"), primary_key=True
    )


class CampaignRecipient(Base):
    __tablename__ = "campaign_recipients"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    # The randomly chosen template, saved once and reused for every retry.
    campaign_template_id: Mapped[int] = mapped_column(
        ForeignKey("campaign_templates.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = _created()

    __table_args__ = (
        UniqueConstraint("campaign_id", "email", name="uq_campaign_recipients_campaign_email"),
        Index("ix_campaign_recipients_template", "campaign_template_id"),
    )


class EmailJob(Base):
    __tablename__ = "email_jobs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False)
    campaign_recipient_id: Mapped[int] = mapped_column(
        ForeignKey("campaign_recipients.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    recipient_email: Mapped[str] = mapped_column(String(320), nullable=False)
    status: Mapped[str] = mapped_column(
        String(15), nullable=False, default=JobStatus.PENDING.value, server_default=JobStatus.PENDING.value
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=4, server_default="4")
    next_attempt_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)
    sender_account_id: Mapped[int | None] = mapped_column(ForeignKey("sender_accounts.id", ondelete="SET NULL"))
    slot_id: Mapped[int | None] = mapped_column(BigInteger)
    scheduled_at: Mapped[datetime | None] = mapped_column(TZ)
    sending_started_at: Mapped[datetime | None] = mapped_column(TZ)
    sent_at: Mapped[datetime | None] = mapped_column(TZ)
    last_error: Mapped[str | None] = mapped_column(Text)
    smtp_code: Mapped[int | None] = mapped_column(Integer)
    smtp_response: Mapped[str | None] = mapped_column(String(500))
    message_id: Mapped[str | None] = mapped_column(String(255))
    # True when a connection broke while the message body was being transferred: the server may
    # or may not have accepted it. These are NEVER retried automatically.
    unconfirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()

    __table_args__ = (
        CheckConstraint(check_in("status", JobStatus), name="ck_email_jobs_status"),
        Index("ix_email_jobs_status_next", "status", "next_attempt_at"),
        Index("ix_email_jobs_campaign_status", "campaign_id", "status"),
        Index("ix_email_jobs_sender_status", "sender_account_id", "status"),
        Index("ix_email_jobs_recipient", "recipient_email"),
    )


class SendSlot(Base):
    """One reserved SMTP send for an account at a specific (possibly future) time."""

    __tablename__ = "send_slots"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    sender_account_id: Mapped[int] = mapped_column(
        ForeignKey("sender_accounts.id", ondelete="CASCADE"), nullable=False
    )
    job_id: Mapped[int | None] = mapped_column(BigInteger)  # NULL for test emails
    slot_time: Mapped[datetime] = mapped_column(TZ, nullable=False)
    created_at: Mapped[datetime] = _created()

    __table_args__ = (Index("ix_send_slots_account_time", "sender_account_id", "slot_time"),)


class EmailLog(Base):
    __tablename__ = "email_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("email_jobs.id", ondelete="SET NULL"))
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("campaigns.id", ondelete="SET NULL"))
    sender_account_id: Mapped[int | None] = mapped_column(ForeignKey("sender_accounts.id", ondelete="SET NULL"))
    sender_email: Mapped[str | None] = mapped_column(String(255))
    recipient_email: Mapped[str] = mapped_column(String(320), nullable=False)
    template_id: Mapped[int | None] = mapped_column(Integer)
    template_name: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(15), nullable=False)
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    smtp_code: Mapped[int | None] = mapped_column(Integer)
    smtp_response: Mapped[str | None] = mapped_column(String(500))
    error_message: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint(check_in("status", LogStatus), name="ck_email_logs_status"),
        Index("ix_email_logs_created", "created_at"),
        Index("ix_email_logs_campaign", "campaign_id", "created_at"),
        Index("ix_email_logs_recipient", "recipient_email"),
        Index("ix_email_logs_sender", "sender_account_id", "created_at"),
    )


class SuppressionEntry(Base):
    __tablename__ = "suppression_list"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    reason: Mapped[str] = mapped_column(String(20), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500))
    source_campaign_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = _created()

    __table_args__ = (
        CheckConstraint(check_in("reason", SuppressionReason), name="ck_suppression_reason"),
        CheckConstraint("email = lower(email)", name="ck_suppression_email_lower"),
    )


class ApplicationSetting(Base):
    __tablename__ = "application_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = _updated()


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    user_email: Mapped[str | None] = mapped_column(String(255))
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    ip_address: Mapped[str | None] = mapped_column(String(64))

    __table_args__ = (Index("ix_audit_logs_created", "created_at"),)
