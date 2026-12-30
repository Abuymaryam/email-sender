from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import client_ip, current_user
from app.core.db import get_db
from app.core.errors import Conflict, NotFound
from app.models import MAX_TEMPLATES, EmailTemplate, User
from app.schemas.templates import TemplateIn, TemplateOut, TemplatePreviewIn, TemplatePreviewOut, TemplateUpdate
from app.services.audit import audit
from app.services.messages import clean_header, render_text, unsubscribe_url

router = APIRouter(prefix="/templates", tags=["Email templates"])


def _out(t: EmailTemplate) -> TemplateOut:
    return TemplateOut(
        id=t.id, name=t.name, subject=t.subject, body=t.body, body_format=t.body_format,
        is_active=t.is_active, created_at=t.created_at, updated_at=t.updated_at,
    )


def _get(db: Session, template_id: int) -> EmailTemplate:
    t = db.get(EmailTemplate, template_id)
    if t is None:
        raise NotFound("Template")
    return t


def _name_taken(db: Session, name: str, exclude_id: int | None = None) -> bool:
    q = select(func.count()).select_from(EmailTemplate).where(func.lower(EmailTemplate.name) == name.strip().lower())
    if exclude_id:
        q = q.where(EmailTemplate.id != exclude_id)
    return bool(db.scalar(q))


@router.get("", response_model=list[TemplateOut])
def list_templates(db: Session = Depends(get_db), _: User = Depends(current_user)) -> list[TemplateOut]:
    return [_out(t) for t in db.scalars(select(EmailTemplate).order_by(EmailTemplate.id))]


@router.post("", response_model=TemplateOut, status_code=201)
def create_template(
    body: TemplateIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> TemplateOut:
    if (db.scalar(select(func.count()).select_from(EmailTemplate)) or 0) >= MAX_TEMPLATES:
        raise Conflict(f"You can have at most {MAX_TEMPLATES} email templates. Delete one before adding another.", "max_templates")
    if _name_taken(db, body.name):
        raise Conflict("A template with this name already exists.")
    t = EmailTemplate(
        name=body.name.strip(), subject=body.subject.strip(), body=body.body, body_format=body.body_format, is_active=body.is_active
    )
    db.add(t)
    try:
        db.flush()
    except DBAPIError as exc:  # the database trigger is the final guard against races
        db.rollback()
        if "MAX_TEMPLATES_REACHED" in str(exc):
            raise Conflict(f"You can have at most {MAX_TEMPLATES} email templates.", "max_templates") from exc
        if isinstance(exc, IntegrityError):
            raise Conflict("A template with this name already exists.") from exc
        raise
    audit(db, user, "template_created", "template", t.id, {"name": t.name}, client_ip(request))
    db.commit()
    return _out(t)


@router.post("/preview", response_model=TemplatePreviewOut)
def preview_unsaved(body: TemplatePreviewIn, _: User = Depends(current_user)) -> TemplatePreviewOut:
    unsub = unsubscribe_url(body.sample_email, None)
    return TemplatePreviewOut(
        subject=clean_header(render_text(body.subject, email=body.sample_email, unsub_url=unsub)),
        body=render_text(body.body, email=body.sample_email, unsub_url=unsub),
        body_format=body.body_format,
    )


@router.get("/{template_id}", response_model=TemplateOut)
def get_template(template_id: int, db: Session = Depends(get_db), _: User = Depends(current_user)) -> TemplateOut:
    return _out(_get(db, template_id))


@router.patch("/{template_id}", response_model=TemplateOut)
def update_template(
    template_id: int, body: TemplateUpdate, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> TemplateOut:
    t = _get(db, template_id)
    data = body.model_dump(exclude_unset=True)
    if "name" in data and _name_taken(db, data["name"], exclude_id=t.id):
        raise Conflict("A template with this name already exists.")
    for k, v in data.items():
        if v is not None:
            setattr(t, k, v.strip() if k in ("name", "subject") else v)
    audit(db, user, "template_updated", "template", t.id, {"fields": sorted(data)}, client_ip(request))
    db.commit()
    db.refresh(t)
    return _out(t)


@router.post("/{template_id}/preview", response_model=TemplatePreviewOut)
def preview_saved(
    template_id: int, sample_email: str = "recipient@example.com", db: Session = Depends(get_db), _: User = Depends(current_user)
) -> TemplatePreviewOut:
    t = _get(db, template_id)
    unsub = unsubscribe_url(sample_email, None)
    return TemplatePreviewOut(
        subject=clean_header(render_text(t.subject, email=sample_email, unsub_url=unsub)),
        body=render_text(t.body, email=sample_email, unsub_url=unsub),
        body_format=t.body_format,
    )


@router.delete("/{template_id}", status_code=204)
def delete_template(template_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> Response:
    t = _get(db, template_id)
    audit(db, user, "template_deleted", "template", t.id, {"name": t.name}, client_ip(request))
    db.delete(t)  # existing campaigns keep their own saved copy
    db.commit()
    return Response(status_code=204)
