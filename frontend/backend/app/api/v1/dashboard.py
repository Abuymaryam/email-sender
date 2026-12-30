from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import current_user, paginate
from app.api.v1.campaigns import _outs
from app.core.db import get_db
from app.models import AccountStatus, Campaign, EmailJob, JobStatus, Recipient, RecipientList, SenderAccount, User
from app.schemas.accounts import AccountOut
from app.schemas.campaigns import CampaignOut
from app.schemas.common import Page
from app.services.account_stats import serialise_accounts

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/overview")
def overview(db: Session = Depends(get_db), _: User = Depends(current_user)) -> dict:
    """Every number below is computed from the database on each request."""
    status_counts = dict(db.execute(select(EmailJob.status, func.count()).group_by(EmailJob.status)).all())
    total_campaigns = db.scalar(select(func.count()).select_from(Campaign)) or 0
    total_recipients = db.scalar(select(func.count()).select_from(EmailJob)) or 0
    list_recipients = db.scalar(select(func.count()).select_from(Recipient)) or 0
    accounts = list(db.scalars(select(SenderAccount)).unique())
    connected = sum(1 for a in accounts if a.is_enabled and a.status == AccountStatus.CONNECTED.value)
    disabled = sum(1 for a in accounts if not a.is_enabled)
    g = lambda *keys: sum(status_counts.get(k.value, 0) for k in keys)  # noqa: E731
    return {
        "total_campaigns": total_campaigns,
        "running_campaigns": db.scalar(select(func.count()).select_from(Campaign).where(Campaign.status == "running")) or 0,
        "total_recipients": total_recipients,
        "recipients_in_lists": list_recipients,
        "recipient_lists": db.scalar(select(func.count()).select_from(RecipientList)) or 0,
        "emails_sent": g(JobStatus.SENT),
        "emails_pending": g(JobStatus.PENDING, JobStatus.QUEUED, JobStatus.SENDING),
        "emails_failed": g(JobStatus.FAILED),
        "emails_skipped": g(JobStatus.SKIPPED),
        "connected_accounts": connected,
        "disabled_accounts": disabled,
        "total_accounts": len(accounts),
    }


@router.get("/accounts", response_model=list[AccountOut])
def account_stats(db: Session = Depends(get_db), _: User = Depends(current_user)) -> list[AccountOut]:
    accounts = list(db.scalars(select(SenderAccount).order_by(SenderAccount.id)).unique())
    return serialise_accounts(db, accounts)


@router.get("/campaigns", response_model=Page[CampaignOut])
def campaign_stats(
    q: str | None = None,
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(current_user),
) -> Page[CampaignOut]:
    stmt = select(Campaign)
    if q:
        stmt = stmt.where(Campaign.name.ilike(f"%{q.strip()}%"))
    if status:
        stmt = stmt.where(Campaign.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    offset, limit = paginate(page, page_size)
    items = list(db.scalars(stmt.order_by(Campaign.id.desc()).offset(offset).limit(limit)))
    return Page(items=_outs(db, items), total=total, page=page, page_size=limit)
