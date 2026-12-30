from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import client_ip, current_user, paginate
from app.core.db import get_db
from app.core.errors import AppError, NotFound
from app.models import (
    Campaign,
    CampaignRecipient,
    CampaignSender,
    CampaignTemplate,
    EmailJob,
    SenderAccount,
    User,
)
from app.schemas.campaigns import CampaignCreate, CampaignOut, JobOut, StartIn
from app.schemas.common import Page
from app.services import campaigns as svc
from app.services.audit import audit
from app.workers.gateway import kick_dispatcher

router = APIRouter(prefix="/campaigns", tags=["Campaigns"])


def _outs(db: Session, items: list[Campaign]) -> list[CampaignOut]:
    ids = [c.id for c in items]
    counts = svc.campaign_counts(db, ids)
    senders: dict[int, list[int]] = {i: [] for i in ids}
    if ids:
        for cid, aid in db.execute(select(CampaignSender.campaign_id, CampaignSender.sender_account_id).where(CampaignSender.campaign_id.in_(ids))):
            senders[cid].append(aid)
    out = []
    for c in items:
        s = svc.summarise_counts(counts[c.id])
        out.append(
            CampaignOut(
                id=c.id, name=c.name, status=c.status, recipient_list_name=c.recipient_list_name, created_at=c.created_at,
                started_at=c.started_at, completed_at=c.completed_at, sender_account_ids=senders[c.id], **s,
            )
        )
    return out


def _get(db: Session, campaign_id: int) -> Campaign:
    c = db.get(Campaign, campaign_id)
    if c is None:
        raise NotFound("Campaign")
    return c


@router.get("", response_model=Page[CampaignOut])
def list_campaigns(
    q: str | None = None,
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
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


@router.post("", response_model=CampaignOut, status_code=201)
def create_campaign(
    body: CampaignCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> CampaignOut:
    c = svc.create_campaign(
        db, user, name=body.name, recipient_list_id=body.recipient_list_id,
        sender_account_ids=body.sender_account_ids, template_ids=body.template_ids,
    )
    audit(db, user, "campaign_created", "campaign", c.id, {"name": c.name}, client_ip(request))
    db.commit()
    return _outs(db, [c])[0]


@router.get("/{campaign_id}", response_model=CampaignOut)
def get_campaign(campaign_id: int, db: Session = Depends(get_db), _: User = Depends(current_user)) -> CampaignOut:
    return _outs(db, [_get(db, campaign_id)])[0]


@router.get("/{campaign_id}/preview")
def preview_campaign(campaign_id: int, db: Session = Depends(get_db), _: User = Depends(current_user)) -> dict:
    return svc.preview(db, _get(db, campaign_id))


def _transition(name: str, fn, request: Request, db: Session, user: User, campaign_id: int, kick: bool = False) -> CampaignOut:  # noqa: ANN001
    c = fn(db, campaign_id)
    audit(db, user, f"campaign_{name}", "campaign", c.id, {"name": c.name}, client_ip(request))
    db.commit()
    if kick:
        kick_dispatcher()
    return _outs(db, [c])[0]


@router.post("/{campaign_id}/start", response_model=CampaignOut)
def start_campaign(
    campaign_id: int, body: StartIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> CampaignOut:
    if not body.confirm:
        raise AppError("Starting a campaign requires confirmation. Review the summary, then confirm.", 422, "confirmation_required")
    return _transition("started", svc.start, request, db, user, campaign_id, kick=True)


@router.post("/{campaign_id}/pause", response_model=CampaignOut)
def pause_campaign(campaign_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> CampaignOut:
    return _transition("paused", svc.pause, request, db, user, campaign_id)


@router.post("/{campaign_id}/resume", response_model=CampaignOut)
def resume_campaign(campaign_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> CampaignOut:
    return _transition("resumed", svc.resume, request, db, user, campaign_id, kick=True)


@router.post("/{campaign_id}/cancel", response_model=CampaignOut)
def cancel_campaign(campaign_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> CampaignOut:
    return _transition("cancelled", svc.cancel, request, db, user, campaign_id)


@router.delete("/{campaign_id}", status_code=204)
def delete_campaign(campaign_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> Response:
    svc.delete_campaign(db, campaign_id)
    audit(db, user, "campaign_deleted", "campaign", campaign_id, None, client_ip(request))
    db.commit()
    return Response(status_code=204)


@router.get("/{campaign_id}/jobs", response_model=Page[JobOut])
def list_jobs(
    campaign_id: int,
    status: str | None = None,
    q: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(current_user),
) -> Page[JobOut]:
    _get(db, campaign_id)
    base = select(EmailJob).where(EmailJob.campaign_id == campaign_id)
    if status:
        base = base.where(EmailJob.status == status)
    if q:
        base = base.where(EmailJob.recipient_email.ilike(f"%{q.strip().lower()}%"))
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    offset, limit = paginate(page, page_size)
    jobs = list(db.scalars(base.order_by(EmailJob.id).offset(offset).limit(limit)))
    acct = {a.id: a.email for a in db.scalars(select(SenderAccount).where(SenderAccount.id.in_({j.sender_account_id for j in jobs if j.sender_account_id}))).unique()} if jobs else {}
    tpl = dict(
        db.execute(
            select(CampaignRecipient.id, CampaignTemplate.name)
            .join(CampaignTemplate, CampaignTemplate.id == CampaignRecipient.campaign_template_id)
            .where(CampaignRecipient.id.in_([j.campaign_recipient_id for j in jobs]))
        ).all()
    ) if jobs else {}
    items = [
        JobOut(
            id=j.id, recipient_email=j.recipient_email, status=j.status, attempts=j.attempts,
            sender_email=acct.get(j.sender_account_id), template_name=tpl.get(j.campaign_recipient_id),
            sent_at=j.sent_at, last_error=j.last_error, unconfirmed=j.unconfirmed, smtp_code=j.smtp_code, created_at=j.created_at,
        )
        for j in jobs
    ]
    return Page(items=items, total=total, page=page, page_size=limit)


@router.post("/{campaign_id}/jobs/{job_id}/retry", response_model=CampaignOut)
def retry_job(campaign_id: int, job_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> CampaignOut:
    svc.retry_job(db, campaign_id, job_id)
    audit(db, user, "email_retry_requested", "email_job", job_id, {"campaign_id": campaign_id}, client_ip(request))
    db.commit()
    kick_dispatcher()
    return _outs(db, [_get(db, campaign_id)])[0]
