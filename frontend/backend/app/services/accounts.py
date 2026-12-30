"""Sender-account operations that talk to SMTP (run inside the Celery worker by default)."""
from __future__ import annotations

from sqlalchemy import select

from app.core.crypto import CryptoError, decrypt_secret
from app.core.db import session_scope
from app.core.errors import AppError, NotFound
from app.models import (
    AccountStatus,
    EmailLog,
    LogStatus,
    SenderAccount,
    SendSlot,
)
from app.services import capacity, smtp
from app.services.messages import build_message
from app.utils.time import utcnow


def smtp_config(account: SenderAccount) -> smtp.SmtpConfig:
    return smtp.SmtpConfig(
        host=account.smtp_host,
        port=account.smtp_port,
        encryption=account.encryption,
        username=account.username,
        password=decrypt_secret(account.password_encrypted),
    )


def verify_account_now(account_id: int) -> dict:
    """Authenticate against the account's SMTP server and store the resulting status.
    The account only becomes 'connected' when authentication really succeeded."""
    with session_scope() as db:
        account = db.get(SenderAccount, account_id)
        if account is None:
            raise NotFound("Sender account")
        try:
            cfg = smtp_config(account)
        except CryptoError as exc:
            account.status = AccountStatus.AUTHENTICATION_FAILED.value
            account.last_error = str(exc)
            return {"ok": False, "status": account.status, "message": str(exc)}

    result = smtp.run(smtp.verify(cfg))

    with session_scope() as db:
        account = db.get(SenderAccount, account_id)
        if account is None:
            raise NotFound("Sender account")
        account.status = result.status.value
        if result.ok:
            account.last_connected_at = utcnow()
            account.last_error = None
        else:
            account.last_error = result.message
        return {"ok": result.ok, "status": account.status, "message": result.message}


def send_test_email_now(account_id: int, to_email: str) -> dict:
    """Sends a clearly labelled test message through the account. It consumes one unit of the
    account's allowance, exactly like a real email."""
    now = utcnow()
    with session_scope() as db:
        account = db.scalar(
            select(SenderAccount).where(SenderAccount.id == account_id).with_for_update(of=SenderAccount)
        )
        if account is None:
            raise NotFound("Sender account")
        if not account.is_enabled:
            raise AppError("This account is disabled. Enable it before sending a test email.", 409)
        planner = capacity.make_planner(db, account, now, ignore_delay=True)
        when = planner.plan_next(now, now)
        if when is None:
            raise AppError(
                "This account has no remaining sending allowance right now (daily, hourly or per-minute limit reached).", 409
            )
        db.add(SendSlot(sender_account_id=account.id, job_id=None, slot_time=when))
        try:
            cfg = smtp_config(account)
        except CryptoError as exc:
            raise AppError(str(exc), 409) from exc
        msg, _ = build_message(
            from_email=account.email,
            from_name=account.name,
            to_email=to_email,
            subject="Test email from your Email Sender",
            body=(
                "This is a test message confirming that this sender account can send email through the "
                "application. No action is needed."
            ),
            body_format="text",
            campaign_id=None,
            is_test=True,
        )
        email, aid = account.email, account.id

    result = smtp.run(smtp.send(cfg, msg, email, to_email))

    with session_scope() as db:
        account = db.get(SenderAccount, aid)
        ok = result.outcome == smtp.Outcome.SENT
        if result.outcome == smtp.Outcome.AUTH_FAILED and account:
            account.status = AccountStatus.AUTHENTICATION_FAILED.value
            account.last_error = result.error
        db.add(
            EmailLog(
                sender_account_id=aid,
                sender_email=email,
                recipient_email=to_email,
                status=LogStatus.TEST.value if ok else LogStatus.FAILED.value,
                smtp_code=result.code,
                smtp_response=result.response,
                error_message=None if ok else result.error,
                template_name="(test email)",
            )
        )
    if ok:
        return {"ok": True, "message": f"Test email accepted by the SMTP server for {to_email}. Check that inbox (and spam folder)."}
    return {"ok": False, "message": result.error or "The test email could not be sent."}
