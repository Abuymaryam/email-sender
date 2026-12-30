from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import client_ip, current_user
from app.core.db import get_db
from app.core.security import (
    create_access_token,
    hash_password,
    needs_rehash,
    verify_password,
)
from app.models import User
from app.schemas.auth import ChangePassword, LoginRequest, TokenResponse, UserOut
from app.schemas.common import Message
from app.services.audit import audit

router = APIRouter(prefix="/auth", tags=["Authentication"])

# Used to equalise timing when the user does not exist.
_DUMMY_HASH = hash_password("not-a-real-password")


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    email = body.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if not user or not ok or not user.is_active:
        audit(db, None, "login_failed", "user", None, {"email": email[:255]}, client_ip(request))
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    user.last_login_at = datetime.now(timezone.utc)
    audit(db, user, "login", "user", user.id, None, client_ip(request))
    db.commit()
    token, expires = create_access_token(user.id, user.email)
    return TokenResponse(access_token=token, expires_in=expires, user=UserOut(id=user.id, email=user.email, role=user.role))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)) -> UserOut:
    return UserOut(id=user.id, email=user.email, role=user.role)


@router.post("/change-password", response_model=Message)
def change_password(
    body: ChangePassword, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Message:
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    user.password_hash = hash_password(body.new_password)
    audit(db, user, "password_changed", "user", user.id, None, client_ip(request))
    db.commit()
    return Message(message="Password changed")
