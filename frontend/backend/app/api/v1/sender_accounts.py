from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import client_ip, current_user
from app.core.crypto import encrypt_secret
from app.core.db import get_db
from app.core.errors import AppError, Conflict, NotFound
from app.models import (
    AccountStatus,
    Campaign,
    CampaignSender,
    CampaignStatus,
    SenderAccount,
    SendingLimit,
    User,
)
from app.schemas.accounts import AccountCreate, AccountOut, AccountUpdate, ActionResult, TestEmailIn
from app.services import settings_store
from app.services.account_stats import serialise_accounts
from app.services.audit import audit
from app.workers.gateway import run_smtp_task
from app.workers.tasks import send_test_email, verify_sender_account

router = APIRouter(prefix="/sender-accounts", tags=["Sender accounts"])


def _get(db: Session, account_id: int) -> SenderAccount:
    a = db.get(SenderAccount, account_id)
    if a is None:
        raise NotFound("Sender account")
    return a


def _out(db: Session, account: SenderAccount) -> AccountOut:
    return serialise_accounts(db, [account])[0]


def _verify(db: Session, account: SenderAccount) -> tuple[bool, str]:
    db.commit()  # the worker reads the saved account
    result = run_smtp_task(verify_sender_account, account.id)
    db.refresh(account)
    return bool(result.get("ok")), str(result.get("message", ""))


@router.get("", response_model=list[AccountOut])
def list_accounts(db: Session = Depends(get_db), _: User = Depends(current_user)) -> list[AccountOut]:
    accounts = list(db.scalars(select(SenderAccount).order_by(SenderAccount.id)).unique())
    return serialise_accounts(db, accounts)


@router.post("", response_model=ActionResult, status_code=201)
def create_account(
    body: AccountCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> ActionResult:
    if db.scalar(select(func.count()).select_from(SenderAccount).where(SenderAccount.email == body.email)):
        raise Conflict("A sender account with this email address already exists.")
    defaults = settings_store.get_all(db)
    account = SenderAccount(
        name=body.name,
        email=body.email,
        smtp_host=body.smtp_host,
        smtp_port=body.smtp_port,
        encryption=body.encryption,
        username=(body.username or body.email).strip(),
        password_encrypted=encrypt_secret(body.password),
        status=AccountStatus.DISCONNECTED.value,
        limit=SendingLimit(
            daily_target=body.daily_target,
            provider_daily_limit=body.provider_daily_limit,
            limit_verified=body.limit_verified,
            hourly_limit=body.hourly_limit,
            per_minute_limit=body.per_minute_limit,
            delay_seconds=body.delay_seconds,
            timezone=body.timezone or defaults["default_timezone"],
        ),
    )
    db.add(account)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict("A sender account with this email address already exists.") from exc
    audit(db, user, "sender_account_created", "sender_account", account.id, {"email": account.email}, client_ip(request))
    ok, message = _verify(db, account)
    return ActionResult(ok=ok, message=message, account=_out(db, account))


@router.get("/{account_id}", response_model=AccountOut)
def get_account(account_id: int, db: Session = Depends(get_db), _: User = Depends(current_user)) -> AccountOut:
    return _out(db, _get(db, account_id))


@router.patch("/{account_id}", response_model=ActionResult)
def update_account(
    account_id: int, body: AccountUpdate, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> ActionResult:
    a = _get(db, account_id)
    data = body.model_dump(exclude_unset=True)
    connection_changed = False
    if "email" in data and data["email"] and data["email"] != a.email:
        if db.scalar(select(func.count()).select_from(SenderAccount).where(SenderAccount.email == data["email"])):
            raise Conflict("Another sender account already uses this email address.")
        a.email = data["email"]
        connection_changed = True
    for field in ("smtp_host", "smtp_port", "encryption", "username"):
        if data.get(field) is not None and data[field] != getattr(a, field):
            setattr(a, field, data[field].strip() if isinstance(data[field], str) else data[field])
            connection_changed = True
    if data.get("name") is not None or "name" in data:
        a.name = data.get("name")
    if data.get("password"):
        a.password_encrypted = encrypt_secret(data["password"])
        connection_changed = True
    lim = a.limit
    for field in ("daily_target", "provider_daily_limit", "delay_seconds", "timezone"):
        if data.get(field) is not None:
            setattr(lim, field, data[field])
    if "limit_verified" in data and data["limit_verified"] is not None:
        lim.limit_verified = data["limit_verified"]
    if data.get("hourly_limit") is not None:
        lim.hourly_limit = data["hourly_limit"]
    if data.get("clear_hourly_limit"):
        lim.hourly_limit = None
    if data.get("per_minute_limit") is not None:
        lim.per_minute_limit = data["per_minute_limit"]
    if data.get("clear_per_minute_limit"):
        lim.per_minute_limit = None
    if lim.limit_verified and lim.provider_daily_limit is None:
        raise AppError("Enter the provider's daily limit before marking it as verified.", 422)
    if connection_changed:
        a.status = AccountStatus.DISCONNECTED.value  # must be re-verified before it can send again
    audit(db, user, "sender_account_updated", "sender_account", a.id,
          {"fields": sorted(k for k in data if k != "password"), "password_changed": bool(data.get("password"))}, client_ip(request))
    db.flush()
    if connection_changed:
        ok, message = _verify(db, a)
        return ActionResult(ok=ok, message=message, account=_out(db, a))
    db.commit()
    return ActionResult(ok=True, message="Account updated.", account=_out(db, a))


@router.post("/{account_id}/test-connection", response_model=ActionResult)
def test_connection(
    account_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> ActionResult:
    a = _get(db, account_id)
    ok, message = _verify(db, a)
    audit(db, user, "sender_account_tested", "sender_account", a.id, {"ok": ok}, client_ip(request))
    db.commit()
    return ActionResult(ok=ok, message=message, account=_out(db, a))


@router.post("/{account_id}/send-test", response_model=ActionResult)
def send_test(
    account_id: int, body: TestEmailIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> ActionResult:
    a = _get(db, account_id)
    db.commit()
    result = run_smtp_task(send_test_email, a.id, body.to_email)
    audit(db, user, "test_email_sent", "sender_account", a.id, {"ok": bool(result.get("ok")), "to": body.to_email}, client_ip(request))
    db.commit()
    db.refresh(a)
    return ActionResult(ok=bool(result.get("ok")), message=str(result.get("message", "")), account=_out(db, a))


def _set_enabled(account_id: int, enabled: bool, request: Request, db: Session, user: User) -> ActionResult:
    a = _get(db, account_id)
    a.is_enabled = enabled
    audit(db, user, "sender_account_enabled" if enabled else "sender_account_disabled", "sender_account", a.id, None, client_ip(request))
    db.commit()
    return ActionResult(ok=True, message="Account enabled." if enabled else "Account disabled.", account=_out(db, a))


@router.post("/{account_id}/enable", response_model=ActionResult)
def enable(account_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> ActionResult:
    return _set_enabled(account_id, True, request, db, user)


@router.post("/{account_id}/disable", response_model=ActionResult)
def disable(account_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> ActionResult:
    return _set_enabled(account_id, False, request, db, user)


@router.post("/{account_id}/disconnect", response_model=ActionResult)
def disconnect(account_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> ActionResult:
    a = _get(db, account_id)
    a.status = AccountStatus.DISCONNECTED.value
    audit(db, user, "sender_account_disconnected", "sender_account", a.id, None, client_ip(request))
    db.commit()
    return ActionResult(ok=True, message="Account disconnected. Run Test Connection to connect it again.", account=_out(db, a))


@router.delete("/{account_id}", status_code=204)
def delete_account(account_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> Response:
    a = _get(db, account_id)
    in_use = db.scalar(
        select(func.count())
        .select_from(CampaignSender)
        .join(Campaign, Campaign.id == CampaignSender.campaign_id)
        .where(CampaignSender.sender_account_id == a.id, Campaign.status.in_([CampaignStatus.RUNNING.value, CampaignStatus.PAUSED.value]))
    )
    if in_use:
        raise Conflict("This account is used by a running or paused campaign. Cancel those campaigns first.")
    audit(db, user, "sender_account_deleted", "sender_account", a.id, {"email": a.email}, client_ip(request))
    db.delete(a)
    db.commit()
    return Response(status_code=204)
