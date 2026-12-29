"""
Environment-driven configuration.

Every value can be overridden with a ``VENTUREX_``-prefixed environment
variable (or a ``.env`` file in ``backend/``), for example::

    VENTUREX_DATABASE_URL=sqlite:////absolute/path/venturex.db
    VENTUREX_REPORTS_DIR=/absolute/path/reports
    VENTUREX_CORS_ORIGINS=http://localhost:5173,http://localhost:4173
    VENTUREX_COOKIE_SECRET=<long random string>
    VENTUREX_COOKIE_SECURE=true
"""

from __future__ import annotations

import ipaddress
import os
import re
import secrets
import sys
from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = BACKEND_ROOT / "data" / "venturex.db"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="VENTUREX_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # SQLAlchemy URL. Defaults to the Part 2 database file.
    database_url: str = "sqlite:///" + str(DEFAULT_DB_PATH)

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, value):
        """Rewrite provider URLs that SQLAlchemy 2 does not accept.

        Render and some other hosts hand out ``postgres://`` URLs. SQLAlchemy 2
        only accepts ``postgresql://`` (with psycopg2).
        """
        if isinstance(value, str):
            if value.startswith("postgres://"):
                return "postgresql://" + value[len("postgres://"):]
            if value.startswith("postgresql+psycopg://"):
                return "postgresql+psycopg2://" + value[len("postgresql+psycopg://"):]
        return value
    # Folder for generated report files. The test suite points this at a temp folder.
    reports_dir: str = str(BACKEND_ROOT / "reports")
    db_echo: bool = False
    sqlite_timeout_seconds: int = 15

    cors_origins: str = "http://localhost:5173,http://localhost:5173,http://localhost:4173,http://127.0.0.1:5173"
    api_prefix: str = "/api"
    ml_retrain_api_key: str = ""
    enforce_auth: bool = True
    ml_cache_ttl_seconds: int = 300
    ml_request_timeout_seconds: int = 30

    default_page_size: int = 50
    max_page_size: int = 200

    # Cookie session settings. Tokens stay in HttpOnly cookies, never in JS.
    cookie_name: str = "venturex_session"
    csrf_cookie_name: str = "venturex_csrf"
    csrf_header_name: str = "X-CSRF-Token"
    cookie_secure: bool = False
    session_hours: int = 8
    # Secret used to derive the CSRF token from the session token. Set it in
    # every real deployment; when empty a random process secret is used.
    cookie_secret: str = ""

    # Environment name. Set to "production" for real deployments. Production
    # refuses to start with weak secrets, insecure cookies or disabled auth.
    app_env: str = "development"

    # Persistent rate limits (stored in the database, shared by all workers).
    rate_limit_window_seconds: int = 60
    rate_limit_max_requests: int = 600
    auth_rate_limit_window_seconds: int = 900
    auth_rate_limit_max_requests: int = 20
    # Sensitive operations: admin endpoints, user management, password change.
    sensitive_rate_limit_window_seconds: int = 60
    sensitive_rate_limit_max_requests: int = 30

    # Bootstrap admin account. Created only when both values are provided.
    bootstrap_admin_username: str = ""
    bootstrap_admin_email: str = ""
    bootstrap_admin_password: str = ""

    # One-time administrator recovery. When the username and a PBKDF2 password
    # hash with its salt are all set, startup sets that password on the account
    # (or creates it as super admin when it does not exist yet). Only a hash is
    # stored in the environment, never the plain password. Remove these values
    # after the password has been recovered.
    recovery_admin_username: str = ""
    recovery_admin_password_hash: str = ""
    recovery_admin_password_salt: str = ""

    # Maximum size of a database restore upload.
    max_restore_bytes: int = 100 * 1024 * 1024

    # Logging: "text" or "json". Empty means JSON in production, text elsewhere.
    log_format: str = ""

    # Background report scheduler. Disabled by default in development; the
    # Docker deployment enables it. Due schedules run in the background and
    # their result is stored on the schedule row for monitoring.
    scheduler_enabled: bool = False
    scheduler_poll_seconds: int = 60
    # A failed scheduled run is retried up to this many times, then the
    # schedule returns to its normal frequency. The next-run field doubles as
    # an execution lease, so two workers cannot run the same due schedule.
    scheduler_max_retries: int = 3
    scheduler_retry_minutes: int = 5

    # Automatic database backups run in the background loop.
    backup_schedule_enabled: bool = False
    backup_interval_hours: float = 24.0
    backup_retention_count: int = 14
    backup_stale_after_hours: float = 26.0

    # Shared maintenance coordination. A state file and lock in the shared
    # reports volume block all workers, and a stale state expires after this.
    maintenance_lock_timeout_seconds: int = 900

    # Bearer token for monitoring scrapers (Prometheus format). Empty disables
    # token access; admins can always read the JSON metrics endpoint.
    monitoring_token: str = ""

    # The bundled deployment supports one backend worker. Production rejects
    # a larger worker count instead of pretending multi-worker safety exists.
    supported_workers: int = 1

    # Trust X-Real-IP only when the direct peer is in this list of trusted
    # reverse-proxy networks. Keep False when clients connect directly.
    trust_proxy_headers: bool = False
    trusted_proxy_cidrs: str = "127.0.0.1/32,::1/128"

    @property
    def trusted_proxy_networks(self) -> List[ipaddress.IPv4Network | ipaddress.IPv6Network]:
        networks = []
        for item in self.trusted_proxy_cidrs.split(","):
            item = item.strip()
            if not item:
                continue
            try:
                networks.append(ipaddress.ip_network(item, strict=False))
            except ValueError:
                continue
        return networks

    # Render trial: serve the built React site from the same origin as the API.
    serve_frontend: bool = False
    frontend_dist: str = ""

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() == "production"

    def validate_runtime(self) -> List[str]:
        """Check configuration before startup.

        Returns development warnings. Raises ``RuntimeError`` when a production
        deployment would be insecure.
        """
        warnings: List[str] = []
        secret = self.cookie_secret.strip()
        weak_secret = (
            not secret
            or len(secret) < 32
            or secret.lower().startswith(("replace-", "change-me", "changeme"))
        )
        bootstrap_password = self.bootstrap_admin_password or ""
        errors: List[str] = []
        if self.is_production:
            if self.enforce_auth is False:
                errors.append("VENTUREX_ENFORCE_AUTH must be true in production.")
            if weak_secret:
                errors.append(
                    "VENTUREX_COOKIE_SECRET must be set to at least 32 random characters."
                )
            if not self.cookie_secure:
                errors.append(
                    "VENTUREX_COOKIE_SECURE must be true in production (serve the site over HTTPS)."
                )
            if bootstrap_password and len(bootstrap_password) < 12:
                errors.append(
                    "VENTUREX_BOOTSTRAP_ADMIN_PASSWORD must be at least 12 characters in production."
                )
            if self.trust_proxy_headers and not self.trusted_proxy_networks:
                errors.append(
                    "VENTUREX_TRUSTED_PROXY_CIDRS must list the reverse proxy network when proxy headers are trusted."
                )
            workers = requested_workers()
            if workers > self.supported_workers:
                errors.append(
                    "Only one backend worker is supported (drain and maintenance state are process-local). "
                    f"Requested {workers} workers. Use --workers {self.supported_workers}."
                )
            if errors:
                raise RuntimeError(
                    "Insecure production configuration: " + " ".join(errors)
                )
        else:
            if weak_secret and self.enforce_auth:
                warnings.append(
                    "VENTUREX_COOKIE_SECRET is not set to a strong value; "
                    "a random per-process secret is used, so sessions and CSRF fail across restarts. "
                    "Set a stable secret in every multi-worker or production deployment."
                )
            workers = requested_workers()
            if workers > self.supported_workers:
                warnings.append(
                    f"{workers} backend workers were requested; only one worker is supported. "
                    "Restore draining and maintenance blocking work across processes, but the "
                    "in-process drain counts only the worker that runs the restore."
                )
        return warnings

    @property
    def cors_origin_list(self) -> List[str]:
        origins = [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]
        # Render sets RENDER_EXTERNAL_URL to the service's public HTTPS URL. Add
        # it so same-origin CSRF checks work on the free trial URL.
        external = os.environ.get("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
        if external and external not in origins:
            origins.append(external)
        return origins

    @property
    def sqlite_file_path(self) -> Path:
        """Filesystem path for a ``sqlite:///`` URL (used for existence checks)."""
        prefix = "sqlite:///"
        if self.database_url.startswith(prefix):
            return Path(self.database_url[len(prefix):]).expanduser()
        return DEFAULT_DB_PATH

    @property
    def effective_cookie_secret(self) -> str:
        return self.cookie_secret or _PROCESS_COOKIE_SECRET


# Random per-process fallback keeps local development working without a secret.
# It must never be used in production because sessions cannot be verified by
# another worker after a restart.
_PROCESS_COOKIE_SECRET = secrets.token_hex(32)

def requested_workers() -> int:
    """Worker count requested through common environment variables or argv."""
    counts: List[int] = []
    for key in ("WEB_CONCURRENCY", "UVICORN_WORKERS"):
        raw = os.environ.get(key, "").strip()
        if raw.isdigit():
            counts.append(int(raw))
    match = re.search(r"--workers(?:=|\s+)(\d+)", " ".join(sys.argv))
    if match:
        counts.append(int(match.group(1)))
    return max(counts) if counts else 1


settings = Settings()
