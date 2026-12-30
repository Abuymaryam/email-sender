from __future__ import annotations

from enum import StrEnum


class AccountStatus(StrEnum):
    # "Disabled" is not stored here: it is derived from SenderAccount.is_enabled.
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    AUTHENTICATION_FAILED = "authentication_failed"
    CONNECTION_ERROR = "connection_error"


class Encryption(StrEnum):
    SSL = "ssl"
    STARTTLS = "starttls"
    NONE = "none"  # only allowed when ALLOW_INSECURE_SMTP=true (local mock servers)


class JobStatus(StrEnum):
    PENDING = "pending"
    QUEUED = "queued"
    SENDING = "sending"
    SENT = "sent"  # shown as "Sent / Accepted by SMTP server"
    FAILED = "failed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"


ACTIVE_JOB_STATUSES = (JobStatus.PENDING, JobStatus.QUEUED, JobStatus.SENDING)


class LogStatus(StrEnum):
    SENT = "sent"
    FAILED = "failed"
    RETRY = "retry"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"
    TEST = "test"


class CampaignStatus(StrEnum):
    DRAFT = "draft"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class SuppressionReason(StrEnum):
    UNSUBSCRIBED = "unsubscribed"
    HARD_BOUNCE = "hard_bounce"
    MANUAL = "manual"
    INVALID = "invalid"
    COMPLAINT = "complaint"


class BodyFormat(StrEnum):
    TEXT = "text"
    HTML = "html"


def _in(values: type[StrEnum]) -> str:
    return ", ".join(f"'{v.value}'" for v in values)


def check_in(column: str, values: type[StrEnum]) -> str:
    return f"{column} IN ({_in(values)})"
