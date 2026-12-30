from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.api.v1 import api_router
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.errors import AppError
from app.core.logging import setup_logging
from app.core.ratelimit import limiter
from app.core.security import hash_password
from app.models import User

log = logging.getLogger(__name__)


def seed_admin() -> None:
    """Creates the first administrator from ADMIN_EMAIL / ADMIN_PASSWORD when no user exists."""
    s = get_settings()
    if not (s.admin_email and s.admin_password):
        return
    with SessionLocal() as db:
        if db.scalar(select(User.id).limit(1)) is None:
            db.add(User(email=s.admin_email.strip().lower(), password_hash=hash_password(s.admin_password), role="admin"))
            db.commit()
            log.info("Created initial administrator %s", s.admin_email)


@asynccontextmanager
async def lifespan(_: FastAPI):
    setup_logging()
    try:
        seed_admin()
    except Exception:  # noqa: BLE001 - e.g. migrations not applied yet
        log.exception("Could not seed the administrator (have the migrations been applied?)")
    yield


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title="Email Sender API",
        version="1.0.0",
        description="Outbound-only email sender using authenticated SMTP accounts. All endpoints except /public and /health need a Bearer token.",
        docs_url="/docs" if s.enable_docs else None,
        redoc_url="/redoc" if s.enable_docs else None,
        openapi_url="/openapi.json" if s.enable_docs else None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origins_list,
        allow_credentials=False,  # bearer tokens in a header: no cookies are used
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
        max_age=600,
    )

    @app.middleware("http")
    async def security_and_rate_limit(request: Request, call_next):  # noqa: ANN001
        ip = request.client.host if request.client else "unknown"
        path = request.url.path
        if request.method != "OPTIONS" and not path.startswith(("/health", "/api/v1/health")):
            if path.endswith("/auth/login") and request.method == "POST":
                allowed = limiter.allow(f"login:{ip}", s.login_rate_limit_per_minute)
            else:
                allowed = limiter.allow(f"api:{ip}", s.rate_limit_per_minute)
            if not allowed:
                return JSONResponse({"detail": "Too many requests. Please slow down and try again shortly."}, status_code=429, headers={"Retry-After": "60"})
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if path.startswith("/api/") and not path.startswith("/api/v1/public"):
            response.headers.setdefault("Cache-Control", "no-store")
        if s.is_production:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(_: Request, exc: AppError):  # noqa: ANN202
        return JSONResponse({"detail": exc.detail, "code": exc.code}, status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_: Request, exc: RequestValidationError):  # noqa: ANN202
        errors = []
        for e in exc.errors():
            loc = ".".join(str(p) for p in e.get("loc", []) if p not in ("body", "query", "path"))
            errors.append({"field": loc, "message": str(e.get("msg", "Invalid value")).removeprefix("Value error, ")})
        return JSONResponse({"detail": "Please correct the highlighted fields.", "errors": errors}, status_code=422)

    @app.exception_handler(Exception)
    async def unhandled(_: Request, exc: Exception):  # noqa: ANN202
        log.exception("Unhandled error: %s", type(exc).__name__)
        return JSONResponse({"detail": "Something went wrong on the server. Please try again."}, status_code=500)

    app.include_router(api_router)

    @app.get("/health", include_in_schema=False)
    def root_health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
