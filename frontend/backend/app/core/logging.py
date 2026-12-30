"""Logging setup with a filter that masks anything that looks like a secret."""
from __future__ import annotations

import logging
import re
import sys

from app.core.config import get_settings

_PATTERNS = [
    # Bearer tokens first, so "Authorization: Bearer <token>" hides the token itself
    (re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9\-._~+/]+=*"), r"\1***"),
    # key=value / key: value style secrets
    (re.compile(r"(?i)(password|passwd|pwd|secret|token|authorization|api[_-]?key)(['\"]?\s*[:=]\s*['\"]?)(?!\*\*\*|bearer\s)([^\s'\",;]+)"), r"\1\2***"),
    # Fernet tokens
    (re.compile(r"gAAAA[A-Za-z0-9_\-]{20,}={0,2}"), "***fernet***"),
    # Credentials embedded in URLs: scheme://user:pass@host
    (re.compile(r"(?i)([a-z][a-z0-9+.\-]*://[^:/\s]+:)([^@/\s]+)(@)"), r"\1***\3"),
]


def redact(text: str) -> str:
    for pattern, repl in _PATTERNS:
        text = pattern.sub(repl, text)
    return text


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            record.msg = redact(record.getMessage())
            record.args = ()
        except Exception:  # noqa: BLE001
            pass
        return True


def setup_logging() -> None:
    level = getattr(logging, get_settings().log_level.upper(), logging.INFO)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler.addFilter(RedactingFilter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    logging.getLogger("uvicorn.access").handlers = [handler]
