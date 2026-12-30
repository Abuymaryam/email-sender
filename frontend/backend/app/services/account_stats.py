"""Usage figures shown next to each sender account."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import EmailJob, EmailLog, JobStatus, LogStatus, SenderAccount
from app.schemas.accounts import AccountOut
from app.services import capacity
from app.utils.time import local_day_bounds, utcnow


def serialise_accounts(db: Session, accounts: list[SenderAccount], now: datetime | None = None) -> list[AccountOut]:
    now = now or utcnow()
    ids = [a.id for a in accounts]
    failed: dict[int, int] = {}
    if ids:
        failed = dict(
            db.execute(
                select(EmailLog.sender_account_id, func.count())
                .where(EmailLog.status == LogStatus.FAILED.value, EmailLog.sender_account_id.in_(ids))
                .group_by(EmailLog.sender_account_id)
            ).all()
        )
    out: list[AccountOut] = []
    for a in accounts:
        lim = a.limit
        start, end = local_day_bounds(now, lim.timezone)
        sent_today = (
            db.scalar(
                select(func.count()).select_from(EmailJob).where(
                    EmailJob.sender_account_id == a.id,
                    EmailJob.status == JobStatus.SENT.value,
                    EmailJob.sent_at >= start,
                    EmailJob.sent_at < end,
                )
            )
            or 0
        )
        planner = capacity.make_planner(db, a, now)
        out.append(
            AccountOut(
                id=a.id, name=a.name, email=a.email, smtp_host=a.smtp_host, smtp_port=a.smtp_port,
                encryption=a.encryption, username=a.username, password_set=bool(a.password_encrypted),
                status="disabled" if not a.is_enabled else a.status,
                is_enabled=a.is_enabled, last_connected_at=a.last_connected_at, last_error=a.last_error,
                daily_target=lim.daily_target, provider_daily_limit=lim.provider_daily_limit,
                limit_verified=lim.limit_verified, hourly_limit=lim.hourly_limit,
                per_minute_limit=lim.per_minute_limit, delay_seconds=lim.delay_seconds, timezone=lim.timezone,
                effective_daily_cap=planner.limits.effective_daily_cap,
                sent_today=sent_today, remaining_today=planner.remaining_today(now),
                failed_total=failed.get(a.id, 0), created_at=a.created_at,
            )
        )
    return out
