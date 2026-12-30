"""Password hashing, JWT access tokens and signed unsubscribe tokens."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings

_hasher = PasswordHasher()
ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def create_access_token(user_id: int, email: str) -> tuple[str, int]:
    s = get_settings()
    expires = datetime.now(timezone.utc) + timedelta(minutes=s.access_token_expire_minutes)
    payload = {"sub": str(user_id), "email": email, "exp": expires, "typ": "access"}
    return jwt.encode(payload, s.secret_key, algorithm=ALGORITHM), s.access_token_expire_minutes * 60


def decode_access_token(token: str) -> dict:
    """Raises jwt.PyJWTError on any problem (expired, bad signature, wrong type)."""
    payload = jwt.decode(token, get_settings().secret_key, algorithms=[ALGORITHM])
    if payload.get("typ") != "access":
        raise jwt.InvalidTokenError("wrong token type")
    return payload


# --- Unsubscribe tokens -------------------------------------------------------------
# Format: base64url(json payload) "." base64url(HMAC-SHA256). They do not expire, because
# an unsubscribe link in an old email must keep working. They contain only the address and
# campaign id and are signed with a key derived from SECRET_KEY.

def _unsub_key() -> bytes:
    return hashlib.sha256(b"unsubscribe-v1:" + get_settings().secret_key.encode()).digest()


def _b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def make_unsubscribe_token(email: str, campaign_id: int | None) -> str:
    body = _b64e(json.dumps({"e": email, "c": campaign_id}, separators=(",", ":")).encode())
    sig = _b64e(hmac.new(_unsub_key(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def parse_unsubscribe_token(token: str) -> tuple[str, int | None] | None:
    try:
        body, sig = token.split(".", 1)
        expected = _b64e(hmac.new(_unsub_key(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            return None
        data = json.loads(_b64d(body))
        email = data["e"]
        if not isinstance(email, str) or "@" not in email:
            return None
        campaign_id = data.get("c")
        return email, campaign_id if isinstance(campaign_id, int) else None
    except Exception:  # noqa: BLE001 - any malformed token is simply invalid
        return None
