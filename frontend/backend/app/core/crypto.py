"""Encryption of SMTP credentials at rest (Fernet / AES-128-CBC + HMAC-SHA256).

The key lives only in the ENCRYPTION_KEY environment variable, never in the database.
Several comma separated keys may be configured: the first encrypts, all of them decrypt,
which makes key rotation possible without downtime.
"""
from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.core.config import get_settings


class CryptoError(Exception):
    pass


def _cipher() -> MultiFernet:
    return MultiFernet([Fernet(k.encode()) for k in get_settings().encryption_keys])


def encrypt_secret(plaintext: str) -> str:
    return _cipher().encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(token: str) -> str:
    try:
        return _cipher().decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise CryptoError(
            "Stored credential cannot be decrypted with the current ENCRYPTION_KEY. "
            "Re-enter the SMTP password for this account."
        ) from exc


def rotate_secret(token: str) -> str:
    """Re-encrypt a token with the primary key."""
    try:
        return _cipher().rotate(token.encode("ascii")).decode("ascii")
    except InvalidToken as exc:
        raise CryptoError("Cannot rotate: token is not decryptable with the configured keys") from exc
