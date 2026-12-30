from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import client_ip, current_user, paginate
from app.core.db import get_db
from app.core.errors import AppError, NotFound
from app.models import SuppressionEntry, SuppressionReason, User
from app.schemas.common import Page
from app.schemas.misc import SettingsIn, SettingsOut, SuppressionAddIn, SuppressionOut
from app.services import settings_store
from app.services.audit import audit
from app.services.suppression import add_suppression
from app.utils.emails import parse_text

router = APIRouter(tags=["Settings & suppression"])


@router.get("/settings", response_model=SettingsOut)
def get_settings_endpoint(db: Session = Depends(get_db), _: User = Depends(current_user)) -> SettingsOut:
    return SettingsOut(settings=settings_store.get_all(db))


@router.put("/settings", response_model=SettingsOut)
def put_settings(body: SettingsIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> SettingsOut:
    result = settings_store.update(db, body.settings)
    audit(db, user, "settings_updated", "settings", None, {"keys": sorted(body.settings)}, client_ip(request))
    db.commit()
    return SettingsOut(settings=result)


@router.get("/suppression", response_model=Page[SuppressionOut])
def list_suppression(
    q: str | None = None,
    reason: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(current_user),
) -> Page[SuppressionOut]:
    stmt = select(SuppressionEntry)
    if q:
        stmt = stmt.where(SuppressionEntry.email.ilike(f"%{q.strip().lower()}%"))
    if reason:
        stmt = stmt.where(SuppressionEntry.reason == reason)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    offset, limit = paginate(page, page_size)
    rows = db.scalars(stmt.order_by(SuppressionEntry.id.desc()).offset(offset).limit(limit))
    return Page(
        items=[SuppressionOut(id=r.id, email=r.email, reason=r.reason, note=r.note, created_at=r.created_at) for r in rows],
        total=total, page=page, page_size=limit,
    )


@router.post("/suppression")
def add_to_suppression(body: SuppressionAddIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    try:
        reason = SuppressionReason(body.reason)
    except ValueError:
        raise AppError("Unknown reason.", 422) from None
    parsed = parse_text(body.text)
    added = sum(1 for e in parsed.valid if add_suppression(db, e, reason, body.note))
    audit(db, user, "suppression_added", "suppression", None, {"added": added}, client_ip(request))
    db.commit()
    return {"added": added, "already_present": len(parsed.valid) - added, "invalid": len(parsed.invalid)}


@router.delete("/suppression/{entry_id}", status_code=204)
def remove_from_suppression(entry_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> Response:
    e = db.get(SuppressionEntry, entry_id)
    if e is None:
        raise NotFound("Suppression entry")
    audit(db, user, "suppression_removed", "suppression", e.id, {"email": e.email, "reason": e.reason}, client_ip(request))
    db.delete(e)
    db.commit()
    return Response(status_code=204)
