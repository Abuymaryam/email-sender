from __future__ import annotations


class AppError(Exception):
    """A domain error that maps directly to an HTTP response with a safe, user-readable message."""

    def __init__(self, detail: str, status_code: int = 400, code: str | None = None):
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code
        self.code = code


class NotFound(AppError):
    def __init__(self, what: str = "Item"):
        super().__init__(f"{what} not found", 404, "not_found")


class Conflict(AppError):
    def __init__(self, detail: str, code: str | None = None):
        super().__init__(detail, 409, code)
