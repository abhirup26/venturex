# VentureX Security Controls

This page summarizes the implemented controls and the known residual risk for operators.

## Authentication and sessions

- Passwords are hashed with PBKDF2-HMAC and per-user salts. Password comparison uses constant-time checks.
- Sessions use random tokens stored hashed in the database, sent in an HttpOnly, SameSite=Lax cookie (`Secure` in production/TLS).
- TLS 1.2 and 1.3 with HSTS, HTTP-to-HTTPS redirect, CSP, X-Frame-Options, X-Content-Type-Options, Referrer-Policy and Permissions-Policy headers. The nginx frontend sets CSP for the React site. When the backend serves the built frontend directly (single-service trial), the backend sets the same CSP for HTML responses.
- Logout revokes the session. Password change and password reset revoke all existing sessions for that user. Expired and revoked sessions are rejected.
- Failed logins are rate limited, logged and counted in metrics.

## Authorization

- Roles: `viewer`, `analyst`, `business_manager`, `admin`, `super_admin`.
- Backend permission checks are authoritative on every route. Frontend controls hide or disable actions that the API forbids.
- Viewers cannot change business data. Analysts cannot access admin-only functions. Only super admins can manage protected super-admin accounts, and the last active super admin cannot be demoted or deleted.

## Request protection

- Cookie-authenticated state-changing requests require a matching CSRF header plus a same-origin `Origin` when present.
- CORS allows only configured origins, with credentials.
- Rate limits are stored in PostgreSQL and shared across the process: auth 20 per 15 minutes, sensitive operations 30 per minute, general API 600 per minute. Health endpoints are exempt.
- Request bodies are limited (10 MB by default; restore uploads use the configured restore limit).
- SQL queries use SQLAlchemy parameter binding. User text is rendered by React escaping. File uploads validate extension, size, UUID/CSV structure, and source/type; backup verify rejects path traversal.
- Trusted proxy headers are accepted only from configured proxy networks.
- Production mode disables `/docs`, `/redoc` and `/openapi.json`, validates strong secrets, requires Secure cookies, enabled auth and a single backend worker, and emits JSON logs.

## Connection pool separation

Security middleware (session lookup, rate limiting, health ping) uses a dedicated small database pool, separate from the request pool. This prevents a saturated request pool from blocking the event loop and leaking request connections.

## Secrets

- Secrets live only in `.env` or environment variables and are never returned by API responses or written to logs.
- `.env` and certificate files are ignored by git.
- Rotate `POSTGRES_PASSWORD`, `VENTUREX_COOKIE_SECRET`, bootstrap admin password and `VENTUREX_MONITORING_TOKEN` before production use.

## Dependency audit

- Frontend dependencies: `npm audit` and `npm audit --omit=dev` both report 0 vulnerabilities. Dev-only test tooling (vitest 5.1.2, jsdom 31.3.0) was upgraded and CI runs Node 22.
- Python runtime lock: `pip-audit -r requirements.lock` reports one known issue:
  - **Pillow 13.0.0 – CVE-2026-137940.** No fixed upstream version exists.
  - ReportLab imports Pillow and fails without it; ReportLab 5.2.0 requires Pillow >= 13.0.0. Removing Pillow breaks PDF report generation.
  - Status: **NOT FIXED**. Compensating controls: PDF generation uses only local report data; VentureX does not accept, process or transform untrusted images; uploads are restricted to CSV/XLSX/JSON/backup files; keep the backend private behind nginx. Watch Pillow releases and upgrade as soon as a patched version is available.

## Production checklist

- Set `VENTUREX_APP_ENV=production` (the TLS override does this).
- Use long random values for `VENTUREX_COOKIE_SECRET` and `VENTUREX_MONITORING_TOKEN`.
- Set `VENTUREX_PUBLIC_ORIGIN`, `VENTUREX_CORS_ORIGINS`, `VENTUREX_COOKIE_SECURE=true`.
- Use real TLS certificates for a real domain. Self-signed certificates are for local checks only.
- Limit public ports to 80 and 443. Never publish 5432 or 8000.
- Copy backups off-host and test a restore on a disposable stack.
