"""Audit trail of important administrative actions. Never store secrets in `detail`."""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog, User

_FORBIDDEN = {"password", "smtp_password", "token", "secret"}


def audit(
    db: Session,
    user: User | None,
    action: str,
    entity_type: str | None = None,
    entity_id: Any = None,
    detail: dict[str, Any] | None = None,
    ip: str | None = None,
) -> None:
    clean = {k: v for k, v in (detail or {}).items() if k.lower() not in _FORBIDDEN}
    db.add(
        AuditLog(
            user_id=user.id if user else None,
            user_email=user.email if user else None,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            detail=clean or None,
            ip_address=ip,
        )
    )
