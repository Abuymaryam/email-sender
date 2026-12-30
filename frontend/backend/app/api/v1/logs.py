from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import current_user, paginate
from app.core.db import get_db
from app.models import AuditLog, Campaign, EmailLog, User
from app.schemas.common import Page
from app.schemas.misc import AuditOut, LogOut

router = APIRouter(tags=["Logs"])

STATUS_LABELS = {
    "sent": "Sent / Accepted by SMTP server",
    "failed": "Failed",
    "retry": "Retry scheduled",
    "skipped": "Skipped",
    "cancelled": "Cancelled",
    "test": "Test email accepted by SMTP server",
}


@router.get("/logs", response_model=Page[LogOut])
def list_logs(
    status: str | None = None,
    campaign_id: int | None = None,
    sender_account_id: int | None = None,
    q: str | None = Query(None, description="Search the recipient address"),
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(current_user),
) -> Page[LogOut]:
    stmt = select(EmailLog, Campaign.name).join(Campaign, Campaign.id == EmailLog.campaign_id, isouter=True)
    if status:
        stmt = stmt.where(EmailLog.status == status)
    if campaign_id:
        stmt = stmt.where(EmailLog.campaign_id == campaign_id)
    if sender_account_id:
        stmt = stmt.where(EmailLog.sender_account_id == sender_account_id)
    if q:
        stmt = stmt.where(EmailLog.recipient_email.ilike(f"%{q.strip().lower()}%"))
    if date_from:
        stmt = stmt.where(EmailLog.created_at >= date_from)
    if date_to:
        stmt = stmt.where(EmailLog.created_at <= date_to)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    offset, limit = paginate(page, page_size)
    rows = db.execute(stmt.order_by(EmailLog.id.desc()).offset(offset).limit(limit)).all()
    items = [
        LogOut(
            id=l.id, created_at=l.created_at, campaign_id=l.campaign_id, campaign_name=cname, sender_email=l.sender_email,
            recipient_email=l.recipient_email, template_name=l.template_name, status=l.status,
            status_label=STATUS_LABELS.get(l.status, l.status), attempt_no=l.attempt_no, smtp_code=l.smtp_code,
            smtp_response=l.smtp_response, error_message=l.error_message,
        )
        for l, cname in rows
    ]
    return Page(items=items, total=total, page=page, page_size=limit)


@router.get("/audit-logs", response_model=Page[AuditOut])
def audit_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(current_user),
) -> Page[AuditOut]:
    total = db.scalar(select(func.count()).select_from(AuditLog)) or 0
    offset, limit = paginate(page, page_size)
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).offset(offset).limit(limit))
    items = [
        AuditOut(id=a.id, created_at=a.created_at, user_email=a.user_email, action=a.action, entity_type=a.entity_type, entity_id=a.entity_id, detail=a.detail)
        for a in rows
    ]
    return Page(items=items, total=total, page=page, page_size=limit)
