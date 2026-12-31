"""
VentureX — FastAPI backend entry point (Part 3).

Business Intelligence API over the Part 2 SQLite database.

Route modules
-------------
  /api/health                     — health + database connectivity
  /api/overview/*                 — dashboard KPIs, trends, city & category performance
  /api/revenue/*                  — revenue summary, monthly, daily, by city, by category
  /api/customers/*                — directory, summary, segments, top, retention
  /api/products/*                 — catalogue, performance, categories, low performers
  /api/marketing/*                — campaigns, discount analysis, campaign ROI
  /api/finance/*                  — P&L summary, profitability, monthly expenses
  /api/cities/*                   — directory, performance, comparison

Interactive documentation: /docs (Swagger UI) and /redoc.
"""

import asyncio
import logging
import re
import secrets
import time
import uuid
from pathlib import Path
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, Dict, List

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import settings
from app.core.errors import AppError
from app.core.logging_config import configure_logging
from app.database import seed_data_if_empty
from app.database.session import SecuritySessionLocal, check_database, get_db, engine
from app.database import sa_models as _db_models
from app.routes import (
    admin,
    ai_assistant,
    auth,
    business_intelligence,
    cities,
    decision_intelligence,
    enterprise,
    feedback,
    customers,
    data,
    datasets,
    expansion,
    financial,
    marketing,
    market,
    ml,
    overview,
    product_costs,
    products,
    recommendations,
    reports,
    revenue,
    scheduler,
    search,
    settings as settings_routes,
)


logger = logging.getLogger(__name__)
configure_logging()

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


async def _scheduler_loop() -> None:
    """Run due report schedules and automatic backups in the background."""
    from app.database.session import SessionLocal
    from app.services import backup_service, scheduler_service

    while True:
        try:
            def _tick():
                with SessionLocal() as db:
                    results = (
                        scheduler_service.run_due_schedules(db)
                        if settings.scheduler_enabled
                        else []
                    )
                backup_result = (
                    backup_service.run_scheduled_backup_if_due()
                    if settings.backup_schedule_enabled
                    else {"ran": False}
                )
                return results, backup_result

            results, backup_result = await asyncio.to_thread(_tick)
            if results:
                logger.info(
                    "scheduler_tick",
                    extra={"event": "scheduler_tick", "ran": len(results),
                           "failed": sum(1 for item in results if not item.get("executed"))},
                )
            if backup_result.get("ran"):
                logger.info(
                    "auto_backup_tick",
                    extra={
                        "event": "auto_backup_tick",
                        "success": bool(backup_result.get("success")),
                        "backup": backup_result.get("backup"),
                        "error": backup_result.get("error"),
                    },
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Background scheduler tick failed")
        await asyncio.sleep(max(5, settings.scheduler_poll_seconds))


def _run_alembic_migrations() -> None:
    """Run Alembic migrations and raise a clear error on any failure."""
    backend_root = Path(__file__).resolve().parents[1]
    alembic_ini = backend_root / "alembic.ini"
    if not alembic_ini.exists():
        raise RuntimeError(f"Alembic config not found: {alembic_ini}")
    from alembic import command
    from alembic.config import Config
    alembic_cfg = Config(str(alembic_ini))
    alembic_cfg.set_main_option("sqlalchemy.url", settings.database_url)
    alembic_cfg.set_main_option("script_location", str(backend_root / "alembic"))
    logger.info("Running Alembic migrations")
    try:
        command.upgrade(alembic_cfg, "head")
    except Exception as exc:
        logger.exception("Alembic migration failed")
        raise RuntimeError(f"Alembic migration failed: {exc}") from exc
    logger.info("Alembic migrations complete")


@asynccontextmanager
async def lifespan(app: FastAPI):
    from sqlalchemy.orm import Session as _Session, sessionmaker
    # Wait briefly for the database, then apply schema migrations.
    for attempt in range(1, 11):
        try:
            _run_alembic_migrations()
            break
        except Exception as exc:
            if attempt == 10:
                logger.exception("Database migration could not complete after %s attempts", attempt)
                raise
            logger.warning("Migration attempt %s failed (%s). Retrying...", attempt, exc)
            await asyncio.sleep(2)
    # Demo data is seeded after migrations so every table exists on both databases.
    if check_database() is None:
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, seed_data_if_empty)
    _db_models.Base.metadata.create_all(bind=engine)
    app.state.db = engine
    app.state.db_session_maker = sessionmaker(bind=engine)
    for warning in settings.validate_runtime():
        logger.warning(warning)
    # Create the first super admin only from explicit environment settings.
    if settings.bootstrap_admin_username and settings.bootstrap_admin_password:
        try:
            from app.database.sa_models import User
            from app.services.auth_service import create_user
            with _Session(engine) as _db:
                if _db.query(User).count() == 0:
                    create_user(
                        _db,
                        settings.bootstrap_admin_username.strip(),
                        settings.bootstrap_admin_email.strip()
                        or f"{settings.bootstrap_admin_username.strip()}@venturex.local",
                        settings.bootstrap_admin_password,
                        role="super_admin",
                    )
                    logger.info("Bootstrap super admin account created")
        except Exception:
            logger.exception("Could not create the bootstrap admin account")
    elif settings.enforce_auth:
        logger.info(
            "No bootstrap admin credentials are configured. "
            "Set VENTUREX_BOOTSTRAP_ADMIN_USERNAME and VENTUREX_BOOTSTRAP_ADMIN_PASSWORD to create the first admin."
        )
    # One-time lockout recovery from an environment-supplied password hash.
    if (
        settings.recovery_admin_username.strip()
        and settings.recovery_admin_password_hash.strip()
        and settings.recovery_admin_password_salt.strip()
    ):
        try:
            from app.services.auth_service import recover_admin_password
            with _Session(engine) as _db:
                recovery_result = recover_admin_password(
                    _db,
                    settings.recovery_admin_username,
                    settings.recovery_admin_password_hash,
                    settings.recovery_admin_password_salt,
                )
            logger.warning(
                "Administrator recovery finished (%s) for username=%s. "
                "Remove the VENTUREX_RECOVERY_ADMIN_* variables now.",
                recovery_result,
                settings.recovery_admin_username.strip(),
            )
        except Exception:
            logger.exception("Administrator recovery failed")
    scheduler_task = None
    if settings.scheduler_enabled or settings.backup_schedule_enabled:
        scheduler_task = asyncio.create_task(_scheduler_loop())
        logger.info(
            "Background scheduler started",
            extra={
                "event": "scheduler_started",
                "poll_seconds": settings.scheduler_poll_seconds,
                "scheduler_enabled": bool(settings.scheduler_enabled),
                "backup_schedule_enabled": bool(settings.backup_schedule_enabled),
            },
        )
    try:
        yield
    finally:
        if scheduler_task is not None:
            scheduler_task.cancel()
            try:
                await scheduler_task
            except (asyncio.CancelledError, Exception):
                pass


OPENAPI_TAGS = [
    {"name": "health", "description": "Service and database health."},
    {"name": "overview", "description": "Dashboard-level KPIs and performance summaries."},
    {"name": "revenue", "description": "Revenue analytics with consistent accounting rules."},
    {"name": "customers", "description": "Customer activity, RFM segments and retention."},
    {"name": "products", "description": "Product and category performance."},
    {"name": "marketing", "description": "Discounts, campaigns and attributed ROI."},
    {"name": "finance", "description": "P&L, profitability and operating expenses."},
    {"name": "cities", "description": "City performance and comparison."},
    {"name": "market expansion", "description": "Market expansion, opportunity scoring, competitive intelligence and market-research import."},
    {"name": "business recommendations", "description": "Data-driven business recommendations, priority scoring, status management and impact analysis."},
]

app = FastAPI(
    title="VentureX API",
    description=(
        "Business Growth & Market Intelligence API for QuickBite.\n\n"
        "All figures are computed from the synthetic demo database created in Part 2. "
        "Only completed, non-returned orders count as sales. Metrics that cannot be "
        "computed reliably are returned as null rather than estimated.\n\n"
        "Shared filters on analytics endpoints: `start_date`, `end_date`, `city_id`, "
        "`category`, `order_status`, `segment`."
    ),
    version="3.0.0",
    lifespan=lifespan,
    openapi_tags=OPENAPI_TAGS,
    # Interactive docs are disabled in production to reduce exposed surface.
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)

# Compress JSON and bundled frontend assets above 1 KB.
app.add_middleware(GZipMiddleware, minimum_size=1024)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


PUBLIC_PATHS = {
    "/api/health",
    "/api/ready",
    "/api/auth/register",
    "/api/auth/login",
    "/api/auth/logout",
    # /auth/me reports the current session (user or null) so clients can check
    # their own sign-in state without an error response.
    "/api/auth/me",
    "/api/auth/password-reset/request",
    "/api/auth/password-reset/confirm",
}


def _public_path(path: str) -> bool:
    """Return True for a public route, including its leading/trailing slash forms."""
    stripped = path.rstrip("/") or "/"
    candidates = {path, stripped}
    # Routes are mounted with a leading slash in the path, but some routers are
    # registered with the prefix already included and re-issued a trailing slash.
    candidates.add("/api" + stripped)
    return any(candidate in PUBLIC_PATHS for candidate in candidates)

# Content-Security-Policy for the built React site. It matches the policy in
# frontend/security_headers.conf (used by nginx).
FRONTEND_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; font-src 'self' data:; connect-src 'self'; "
    "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
)

# These endpoints do not use an existing session for authentication, so a
# CSRF token cannot be checked before the request is processed.
CSRF_EXEMPT_PATHS = {
    "/api/auth/login",
    "/api/auth/register",
    "/api/auth/password-reset/request",
    "/api/auth/password-reset/confirm",
}

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

VIEWER_ALLOWED_WRITES = {
    "/api/auth/logout",
    "/api/auth/password-change",
    "/api/ai/ask",
    "/api/decision-intelligence/what-if",
    "/api/enterprise/simulate",
    "/api/finance/scenario",
    "/api/market/calculate-scores",
    "/api/market/import/preview",
    "/api/reports/preview",
    "/api/reports/export-data",
    "/api/reports/generate",
}


def _client_ip(request: Request) -> str:
    from app.services import auth_service

    return auth_service.client_ip(request)


def _error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"success": False, "data": None, "error": {"code": code, "message": message}},
    )


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        response.headers.setdefault("Cache-Control", "no-store")
    elif request.url.path not in {"/docs", "/redoc"} and response.headers.get("content-type", "").startswith("text/html"):
        # The bundled nginx config sets this header too. When the backend serves
        # the built frontend itself (single-service deploy), HTML needs the same
        # policy. API docs pages are excluded because they load Swagger assets.
        response.headers.setdefault("Content-Security-Policy", FRONTEND_CSP)
    if settings.cookie_secure:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


@app.middleware("http")
async def enforce_authentication(request, call_next):
    if not request.url.path.startswith("/api/"):
        return await call_next(request)

    from app.database.session import get_db
    from app.services import auth_service

    method = request.method.upper()
    token, source = auth_service.request_token(request)

    # CSRF protection for cookie-authenticated state changes. Bearer clients
    # are not cookies, so cross-site forms cannot trigger them.
    if (
        source == "cookie"
        and method not in SAFE_METHODS
        and request.url.path not in CSRF_EXEMPT_PATHS
    ):
        if not auth_service.csrf_valid(request, token):
            return _error_response(
                403,
                "csrf_failed",
                "Missing or invalid CSRF token.",
            )
        origin = request.headers.get("origin")
        if origin and origin not in settings.cors_origin_list:
            return _error_response(403, "forbidden_origin", "Request origin is not allowed.")

    # A monitoring scraper may use a dedicated bearer token for the Prometheus
    # endpoint. The token never grants access to any other API path.
    if request.url.path == "/api/admin/system/metrics/prometheus" and settings.monitoring_token:
        authorization = request.headers.get("authorization", "")
        if authorization.lower().startswith("bearer "):
            candidate = authorization.split(" ", 1)[1].strip()
            if secrets.compare_digest(candidate, settings.monitoring_token):
                request.state.monitoring_authorized = True
                return await call_next(request)

    if not settings.enforce_auth:
        return await call_next(request)

    if _public_path(request.url.path):
        return await call_next(request)

    # Use the dedicated security pool so a saturated request pool cannot block
    # the event loop while request sessions are waiting to be finalized.
    db = SecuritySessionLocal()
    try:
        user = auth_service.get_user_for_token(db, token) if token else None
    finally:
        db.close()
    if user is None:
        return _error_response(401, "unauthorized", "Authentication required.")
    # Viewers are read-only: block state-changing API calls except safe
    # calculation/preview/export helpers.
    if method not in SAFE_METHODS and user.role == "viewer":
        if request.url.path not in VIEWER_ALLOWED_WRITES:
            return _error_response(
                403,
                "forbidden",
                "This action requires a role with write access.",
            )
    return await call_next(request)


@app.middleware("http")
async def ml_request_handler(request, call_next):
    started = time.perf_counter()
    if request.url.path.startswith("/api/ml/"):
        try:
            response = await asyncio.wait_for(call_next(request), timeout=settings.ml_request_timeout_seconds)
        except asyncio.TimeoutError:
            response = JSONResponse(
                status_code=504,
                content={"success": False, "data": None, "error": {"code": "timeout", "message": "ML request timed out."}},
            )
    else:
        response = await call_next(request)
    response.headers["X-Response-Time-Ms"] = str(round((time.perf_counter() - started) * 1000, 2))
    return response


# --------------------------------------------------------------- basic API guards

AUTH_LIMIT_PATHS = {
    "/api/auth/login",
    "/api/auth/register",
    "/api/auth/password-reset/request",
    "/api/auth/password-reset/confirm",
}


@app.middleware("http")
async def request_size_and_rate_limit(request: Request, call_next):
    path = request.url.path
    content_length = request.headers.get("content-length")
    # Backup restores may legitimately be large; all other requests stay small.
    body_limit = (
        settings.max_restore_bytes + 1024 * 1024
        if path == "/api/admin/restore"
        else 10 * 1024 * 1024
    )
    if content_length and content_length.isdigit() and int(content_length) > body_limit:
        return _error_response(413, "request_too_large", "Request body exceeds the allowed limit.")
    if path.startswith("/api/"):
        from app.services import rate_limit_service

        client_ip = _client_ip(request)
        is_login = path == "/api/auth/login" and request.method == "POST"
        # Every login attempt, including failed ones, uses the auth bucket.
        # The bucket does not reset after a successful sign-in.
        if is_login or path in AUTH_LIMIT_PATHS:
            bucket = f"auth:{client_ip}"
            max_requests = settings.auth_rate_limit_max_requests
            window = settings.auth_rate_limit_window_seconds
            limit_message = "Too many authentication attempts. Try again later."
        elif path.startswith("/api/admin/") or path in {
            "/api/auth/users",
            "/api/auth/password-change",
        } or path.startswith("/api/auth/users/"):
            bucket = f"sensitive:{client_ip}"
            max_requests = settings.sensitive_rate_limit_max_requests
            window = settings.sensitive_rate_limit_window_seconds
            limit_message = "Too many sensitive operations. Try again later."
        else:
            bucket = f"api:{client_ip}"
            max_requests = settings.rate_limit_max_requests
            window = settings.rate_limit_window_seconds
            limit_message = "Too many requests. Try again later."
        allowed, retry_after = await asyncio.to_thread(
            rate_limit_service.check_rate_limit, bucket, max_requests, window
        )
        if not allowed:
            response = _error_response(429, "rate_limited", limit_message)
            response.headers["Retry-After"] = str(retry_after)
            return response
    return await call_next(request)


@app.middleware("http")
async def maintenance_and_access_log(request: Request, call_next):
    """Outermost gate: maintenance mode, request counting and access logs."""
    from app.services import maintenance_service, observability_service

    path = request.url.path
    health_path = path in {"/api/health", "/api/ready"}
    tracked = False
    if not health_path:
        if not maintenance_service.maintenance.request_started():
            response = _error_response(
                503,
                "maintenance_mode",
                "The service is in maintenance mode for a database restore. Try again shortly.",
            )
            response.headers["Retry-After"] = "30"
            return response
        tracked = True
    request_id_header = request.headers.get("x-request-id", "")
    request_id = request_id_header if _REQUEST_ID_RE.match(request_id_header) else uuid.uuid4().hex
    started = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        duration_ms = (time.perf_counter() - started) * 1000
        if tracked:
            maintenance_service.maintenance.request_finished()
        if path.startswith("/api/"):
            observability_service.record_request(status_code, request.method, path, duration_ms)
        logger.info(
            "request",
            extra={
                "event": "request",
                "request_id": request_id,
                "method": request.method,
                "path": path,
                "status": status_code,
                "duration_ms": round(duration_ms, 2),
                "client_ip": _client_ip(request),
            },
        )


# --------------------------------------------------------------- error shapes


def _error(status_code: int, code: str, message: str, details: Any = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "success": False,
            "data": None,
            "error": {"code": code, "message": message, "details": details},
        },
    )


@app.exception_handler(AppError)
async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
    return _error(exc.status_code, exc.code, exc.message, exc.details)


@app.exception_handler(RequestValidationError)
async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    return _error(
        422,
        "invalid_request",
        "Request validation failed.",
        jsonable_encoder(exc.errors()),
    )


@app.exception_handler(SQLAlchemyError)
async def handle_database_error(_request: Request, exc: SQLAlchemyError) -> JSONResponse:
    return _error(
        503,
        "database_error",
        "The database could not complete this request.",
        {"type": exc.__class__.__name__},
    )


HTTP_CODES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "request_too_large",
    422: "invalid_request",
    429: "rate_limited",
}


@app.exception_handler(StarletteHTTPException)
async def handle_http_error(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = HTTP_CODES.get(exc.status_code, "http_error")
    return _error(exc.status_code, code, str(exc.detail))


@app.exception_handler(Exception)
async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
    from app.services import observability_service

    observability_service.record_unhandled_error()
    logger.exception("Unhandled error while processing request")
    return _error(500, "internal_error", "The server could not complete this request.")


# ------------------------------------------------------------------- routers

app.include_router(overview.router, prefix="/api")
app.include_router(revenue.router, prefix="/api")
app.include_router(customers.router, prefix="/api")
app.include_router(products.router, prefix="/api")
app.include_router(marketing.router, prefix="/api")
app.include_router(financial.router, prefix="/api")
app.include_router(cities.router, prefix="/api")

# Kept from Part 1/2 placeholders — outside Part 3 scope, not yet DB-backed.
app.include_router(expansion.router, prefix="/api")
app.include_router(recommendations.router, prefix="/api")
app.include_router(data.router, prefix="/api")
app.include_router(reports.router, prefix="/api")
app.include_router(scheduler.router, prefix="/api")
app.include_router(search.router, prefix="/api")
app.include_router(settings_routes.router, prefix="/api")

# Part 9 — market expansion & competitive intelligence (real DB-backed).
app.include_router(market.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(ai_assistant.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
app.include_router(product_costs.router, prefix="/api")
app.include_router(business_intelligence.router, prefix="/api")
app.include_router(decision_intelligence.router, prefix="/api")
app.include_router(enterprise.router, prefix="/api")
app.include_router(feedback.router, prefix="/api")
app.include_router(ml.router, prefix="/api")
app.include_router(datasets.router, prefix="/api")


# -------------------------------------------------------------------- health


@app.get("/api/health", tags=["health"], summary="Health check")
def health() -> Dict[str, Any]:
    from app.services import maintenance_service

    in_maintenance = maintenance_service.maintenance.active
    error = check_database()
    if error:
        return JSONResponse(
            status_code=503,
            content={
                "success": False,
                "status": "unavailable",
                "service": "venturex",
                "database": "unavailable",
                "maintenance": in_maintenance,
                "message": error,
                "checked_at": datetime.utcnow().isoformat() + "Z",
            },
        )
    return {
        "success": True,
        "status": "maintenance" if in_maintenance else "ok",
        "service": "venturex",
        "version": app.version,
        "database": "connected",
        "maintenance": in_maintenance,
        "checked_at": datetime.utcnow().isoformat() + "Z",
    }


@app.get("/api/ready", tags=["health"], summary="Readiness check")
def ready() -> Dict[str, Any]:
    from app.services import maintenance_service

    if maintenance_service.maintenance.active:
        return JSONResponse(
            status_code=503,
            content={
                "success": False,
                "status": "not_ready",
                "maintenance": True,
                "message": "Database restore in progress.",
            },
        )
    error = check_database()
    if error:
        return JSONResponse(status_code=503, content={"success": False, "status": "not_ready", "message": error})
    return {"success": True, "status": "ready", "database": "connected"}


# ------------------------------------------------------- built frontend (trial)


def _mount_frontend() -> None:
    """Serve the built React site from the API origin when enabled.

    One origin keeps the HttpOnly SameSite=Lax session cookie working on hosts
    such as Render, where two separate services are cross-site.
    """
    if not settings.serve_frontend:
        return
    dist = (
        Path(settings.frontend_dist).expanduser()
        if settings.frontend_dist
        else Path(__file__).resolve().parents[2] / "frontend" / "dist"
    ).resolve()
    index = dist / "index.html"
    if not index.is_file():
        logger.warning("VENTUREX_SERVE_FRONTEND is on but no build was found at %s", dist)
        return
    class _CachedStaticFiles(StaticFiles):
        """Serve Vite hashed assets with a one-year immutable cache header."""

        async def get_response(self, *args, **kwargs):
            response = await super().get_response(*args, **kwargs)
            if response.status_code == 200:
                response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            return response

    assets = dist / "assets"
    if assets.is_dir():
        app.mount(
            "/assets",
            _CachedStaticFiles(directory=str(assets)),
            name="frontend-assets",
        )

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        candidate = (dist / full_path).resolve()
        if candidate.is_file() and (candidate == dist or dist in candidate.parents):
            # Public files such as the favicon can be cached briefly; the SPA
            # shell must always be revalidated so new deploys load at once.
            headers = {"Cache-Control": "public, max-age=3600"}
            return FileResponse(candidate, headers=headers)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


_mount_frontend()
