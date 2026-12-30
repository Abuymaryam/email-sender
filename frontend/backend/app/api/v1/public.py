"""Public endpoints (no login): unsubscribe page and health checks."""
from __future__ import annotations

import html

from fastapi import APIRouter, Depends, Response
from fastapi.responses import HTMLResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import parse_unsubscribe_token
from app.models import SuppressionReason
from app.services.suppression import add_suppression

router = APIRouter(tags=["Public"])

_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>Unsubscribe</title>
<style>body{{font-family:system-ui,sans-serif;background:#f8fafc;color:#0f172a;display:flex;min-height:100vh;align-items:center;justify-content:center;margin:0}}
.card{{background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:32px;max-width:420px;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
button{{background:#0f172a;color:#fff;border:0;border-radius:8px;padding:10px 18px;font-size:15px;cursor:pointer}}h1{{font-size:20px;margin-top:0}}p{{line-height:1.5}}</style>
</head><body><div class="card">{body}</div></body></html>"""

_HEADERS = {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'", "Cache-Control": "no-store"}


def _page(body: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse(_PAGE.format(body=body), status_code=status, headers=_HEADERS)


@router.get("/public/unsubscribe/{token}", response_class=HTMLResponse)
def unsubscribe_page(token: str) -> HTMLResponse:
    # GET only shows a confirmation button. Unsubscribing happens on POST so that link
    # scanners and prefetchers cannot unsubscribe people by accident.
    parsed = parse_unsubscribe_token(token)
    if not parsed:
        return _page("<h1>Link not valid</h1><p>This unsubscribe link is invalid or damaged.</p>", 400)
    email, _ = parsed
    return _page(
        f"<h1>Unsubscribe</h1><p>Stop all emails to <strong>{html.escape(email)}</strong>?</p>"
        f'<form method="post" action=""><button type="submit">Yes, unsubscribe me</button></form>'
    )


@router.post("/public/unsubscribe/{token}", response_class=HTMLResponse)
def unsubscribe_confirm(token: str, db: Session = Depends(get_db)) -> HTMLResponse:
    # Also the target of RFC 8058 one-click unsubscribe (List-Unsubscribe-Post).
    parsed = parse_unsubscribe_token(token)
    if not parsed:
        return _page("<h1>Link not valid</h1><p>This unsubscribe link is invalid or damaged.</p>", 400)
    email, campaign_id = parsed
    add_suppression(db, email, SuppressionReason.UNSUBSCRIBED, note="Unsubscribed via email link", campaign_id=campaign_id)
    db.commit()
    return _page(f"<h1>You are unsubscribed</h1><p><strong>{html.escape(email)}</strong> will not receive further emails from us.</p>")


@router.get("/health")
def health() -> dict:
    """Liveness: the process is up."""
    return {"status": "ok"}


@router.get("/health/ready")
def ready(response: Response, db: Session = Depends(get_db)) -> dict:
    """Readiness: database and Redis are reachable. Returns 503 otherwise."""
    checks: dict[str, str] = {}
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:  # noqa: BLE001
        checks["database"] = "unreachable"
    try:
        import redis

        redis.Redis.from_url(get_settings().redis_url, socket_connect_timeout=2, socket_timeout=2).ping()
        checks["redis"] = "ok"
    except Exception:  # noqa: BLE001
        checks["redis"] = "unreachable"
    healthy = all(v == "ok" for v in checks.values())
    if not healthy:
        response.status_code = 503
    return {"status": "ok" if healthy else "degraded", **checks}
