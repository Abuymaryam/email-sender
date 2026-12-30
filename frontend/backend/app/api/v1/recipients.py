from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile
from sqlalchemy import func, insert, select
from sqlalchemy.orm import Session

from app.api.deps import client_ip, current_user, paginate
from app.core.db import get_db
from app.core.errors import AppError, NotFound
from app.models import Recipient, RecipientList, User
from app.schemas.common import Page
from app.schemas.recipients import (
    DuplicateOut,
    ImportResult,
    ImportTextIn,
    InvalidOut,
    RecipientListOut,
    RecipientOut,
    SheetOut,
    TextIn,
    ValidationOut,
)
from app.services import recipients_import as imp
from app.services.audit import audit
from app.services.suppression import suppressed_subset
from app.utils.emails import ValidationResult

router = APIRouter(prefix="/recipients", tags=["Recipients"])

PREVIEW_LIMIT = 200
LIST_LIMIT = 2000


def _validation_out(db: Session, r: ValidationResult, insp: imp.FileInspection | None = None) -> ValidationOut:
    suppressed = suppressed_subset(db, r.valid) if r.valid else set()
    return ValidationOut(
        total_rows=r.total_rows,
        valid_count=len(r.valid),
        invalid_count=len(r.invalid),
        duplicate_count=len(r.duplicates),
        suppressed_count=len(suppressed),
        valid_preview=r.valid[:PREVIEW_LIMIT],
        invalid=[InvalidOut(value=i.value, line=i.line, reason=i.reason) for i in r.invalid[:LIST_LIMIT]],
        duplicates=[DuplicateOut(email=d.email, line=d.line) for d in r.duplicates[:LIST_LIMIT]],
        truncated=len(r.invalid) > LIST_LIMIT or len(r.duplicates) > LIST_LIMIT,
        file_type=insp.file_type if insp else None,
        sheets=[SheetOut(name=s.name, columns=s.columns) for s in insp.sheets] if insp else None,
        selected_sheet=insp.selected_sheet if insp else None,
        selected_column=insp.selected_column if insp else None,
        columns=insp.columns if insp else None,
        has_header=insp.has_header if insp else None,
    )


def _list_out(db: Session, lst: RecipientList) -> RecipientListOut:
    n = db.scalar(select(func.count()).select_from(Recipient).where(Recipient.list_id == lst.id)) or 0
    return RecipientListOut(id=lst.id, name=lst.name, source=lst.source, recipient_count=n, consent_note=lst.consent_note, created_at=lst.created_at)


def _persist_list(
    db: Session, user: User, request: Request, name: str, source: str, valid: list[str], consent_note: str | None
) -> RecipientList:
    if not valid:
        raise AppError("There are no valid email addresses to import.", 422)
    lst = RecipientList(name=name.strip(), source=source, consent_confirmed=True, consent_note=consent_note, created_by=user.id)
    db.add(lst)
    db.flush()
    for i in range(0, len(valid), 5000):
        db.execute(insert(Recipient), [{"list_id": lst.id, "email": e} for e in valid[i : i + 5000]])
    audit(db, user, "recipient_list_created", "recipient_list", lst.id,
          {"name": lst.name, "source": source, "count": len(valid), "consent_note": consent_note}, client_ip(request))
    return lst


def _require_consent(confirmed: bool) -> None:
    if not confirmed:
        raise AppError(
            "You must confirm that you are authorised to contact these recipients (consent or another lawful basis) "
            "before importing them.", 422, "consent_required",
        )


# ---- validation (nothing is saved) -------------------------------------------------
@router.post("/validate-text", response_model=ValidationOut)
def validate_text(body: TextIn, db: Session = Depends(get_db), _: User = Depends(current_user)) -> ValidationOut:
    return _validation_out(db, imp.inspect_text(body.text))


@router.post("/validate-file", response_model=ValidationOut)
async def validate_file(
    file: UploadFile = File(...),
    sheet: str | None = Form(None),
    column: int | None = Form(None),
    has_header: bool | None = Form(None),
    db: Session = Depends(get_db),
    _: User = Depends(current_user),
) -> ValidationOut:
    data = await _read_limited(file)
    insp = imp.inspect_file(file.filename or "", data, sheet, column, has_header)
    return _validation_out(db, insp.result, insp)


async def _read_limited(file: UploadFile) -> bytes:
    from app.core.config import get_settings

    limit = get_settings().max_upload_bytes
    data = await file.read(limit + 1)  # never read more than the limit + 1 byte
    if len(data) > limit:
        raise AppError(f"File is too large. The limit is {get_settings().max_upload_mb} MB.", 413)
    return data


# ---- import (saves a recipient list) ------------------------------------------------
@router.post("/import-text", response_model=ImportResult, status_code=201)
def import_text(
    body: ImportTextIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> ImportResult:
    _require_consent(body.consent_confirmed)
    result = imp.inspect_text(body.text)
    lst = _persist_list(db, user, request, body.name, "manual", result.valid, body.consent_note)
    db.commit()
    return ImportResult(list=_list_out(db, lst), validation=_validation_out(db, result))


@router.post("/import-file", response_model=ImportResult, status_code=201)
async def import_file(
    request: Request,
    file: UploadFile = File(...),
    name: str = Form(..., min_length=1, max_length=160),
    consent_confirmed: bool = Form(False),
    consent_note: str | None = Form(None),
    sheet: str | None = Form(None),
    column: int | None = Form(None),
    has_header: bool | None = Form(None),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> ImportResult:
    _require_consent(consent_confirmed)
    data = await _read_limited(file)
    insp = imp.inspect_file(file.filename or "", data, sheet, column, has_header)
    lst = _persist_list(db, user, request, name, insp.file_type, insp.result.valid, (consent_note or None))
    db.commit()
    return ImportResult(list=_list_out(db, lst), validation=_validation_out(db, insp.result, insp))


# ---- lists ---------------------------------------------------------------------------
@router.get("/lists", response_model=list[RecipientListOut])
def list_lists(db: Session = Depends(get_db), _: User = Depends(current_user)) -> list[RecipientListOut]:
    rows = db.execute(
        select(RecipientList, func.count(Recipient.id))
        .join(Recipient, Recipient.list_id == RecipientList.id, isouter=True)
        .group_by(RecipientList.id)
        .order_by(RecipientList.id.desc())
    ).all()
    return [
        RecipientListOut(id=l.id, name=l.name, source=l.source, recipient_count=n, consent_note=l.consent_note, created_at=l.created_at)
        for l, n in rows
    ]


@router.get("/lists/{list_id}/recipients", response_model=Page[RecipientOut])
def list_recipients(
    list_id: int,
    q: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(current_user),
) -> Page[RecipientOut]:
    if db.get(RecipientList, list_id) is None:
        raise NotFound("Recipient list")
    stmt = select(Recipient).where(Recipient.list_id == list_id)
    if q:
        stmt = stmt.where(Recipient.email.ilike(f"%{q.strip().lower()}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    offset, limit = paginate(page, page_size)
    rows = db.scalars(stmt.order_by(Recipient.id).offset(offset).limit(limit))
    return Page(items=[RecipientOut(id=r.id, email=r.email, created_at=r.created_at) for r in rows], total=total, page=page, page_size=limit)


@router.delete("/lists/{list_id}/recipients/{recipient_id}", status_code=204)
def remove_recipient(list_id: int, recipient_id: int, db: Session = Depends(get_db), _: User = Depends(current_user)) -> Response:
    r = db.scalar(select(Recipient).where(Recipient.id == recipient_id, Recipient.list_id == list_id))
    if r is None:
        raise NotFound("Recipient")
    db.delete(r)
    db.commit()
    return Response(status_code=204)


@router.delete("/lists/{list_id}", status_code=204)
def delete_list(list_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> Response:
    lst = db.get(RecipientList, list_id)
    if lst is None:
        raise NotFound("Recipient list")
    audit(db, user, "recipient_list_deleted", "recipient_list", lst.id, {"name": lst.name}, client_ip(request))
    db.delete(lst)  # campaigns keep their own copy of recipients
    db.commit()
    return Response(status_code=204)
