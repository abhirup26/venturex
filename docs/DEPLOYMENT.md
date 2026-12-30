# VentureX Deployment, HTTPS and Recovery Guide

This guide covers production deployment of the bundled Docker stack: nginx with React at the edge, FastAPI in the private network, PostgreSQL 16.

## 1. Files

| File | Purpose |
|---|---|
| `docker-compose.yml` | Base stack (HTTP on port 5173 for local use) |
| `docker-compose.tls.yml` | HTTPS override: ports 80 and 443, TLS nginx config, production backend settings |
| `frontend/nginx.conf` | HTTP nginx config (local development) |
| `frontend/nginx.tls.conf` | HTTPS nginx config with HTTP to HTTPS redirect and HSTS |
| `frontend/security_headers.conf` | Shared security headers |
| `.env.example` | All environment variables |

## 2. Required configuration

Copy `.env.example` to `.env` and set these values. Never commit `.env`.

- `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` – strong database credentials.
- `VENTUREX_COOKIE_SECRET` – at least 32 random characters. Generate with:
  `python3 -c "import secrets; print(secrets.token_hex(32))"`
- `VENTUREX_BOOTSTRAP_ADMIN_USERNAME`, `VENTUREX_BOOTSTRAP_ADMIN_PASSWORD` – the first super admin. Use at least 12 characters. No default account exists.
- `VENTUREX_PUBLIC_ORIGIN` – public HTTPS origin, for example `https://venturex.example.com` (used by the TLS override).
- `VENTUREX_COOKIE_SECURE` – `false` for local HTTP, set to `true` by the TLS override automatically.

The TLS override sets `VENTUREX_APP_ENV=production`. In production the backend refuses to start when:
- authentication is disabled,
- the cookie secret is missing, short (under 32 characters) or a placeholder,
- Secure cookies are off,
- the bootstrap admin password is under 12 characters,
- proxy headers are trusted without a trusted proxy network.

## 3. HTTPS deployment

1. Point a DNS name (for example `venturex.example.com`) to the server.
2. Get a valid certificate for that name. For example with Let's Encrypt and Certbot:
   ```
   sudo certbot certonly --standalone -d venturex.example.com
   ```
   Or copy your organization's certificate.
3. Place the files in `venturex/certs/` (ignored by git):
   - `certs/fullchain.pem`
   - `certs/privkey.pem`
4. Start the stack with TLS:
   ```
   cd venturex
   VENTUREX_PUBLIC_ORIGIN=https://venturex.example.com \
     docker compose -f docker-compose.yml -f docker-compose.tls.yml up -d --build
   ```
5. Verify:
   ```
   curl -I https://venturex.example.com/            # 200, HSTS and CSP headers
   curl -I http://venturex.example.com/             # 301 redirect to HTTPS
   curl https://venturex.example.com/api/health     # status ok
   ```
   The session cookie must show `Secure; HttpOnly; SameSite=Lax`.
6. Do not publish port 8000 for the backend. It is reachable only through nginx on the private compose network. Ports 80 and 443 are the only public ports.

### Certificate renewal

Certbot renews certificates with a cron job or systemd timer. Add a deploy hook that copies the renewed files and reloads nginx:

```
# /etc/letsencrypt/renewal-hooks/deploy/venturex.sh
#!/bin/sh
cp /etc/letsencrypt/live/venturex.example.com/fullchain.pem /opt/venturex/certs/fullchain.pem
cp /etc/letsencrypt/live/venturex.example.com/privkey.pem /opt/venturex/certs/privkey.pem
docker compose -f /opt/venturex/docker-compose.yml -f /opt/venturex/docker-compose.tls.yml \
  exec -T frontend nginx -s reload
```

Test a renewal with `sudo certbot renew --dry-run`.

### Local HTTPS test without a public domain

Use `certbot --standalone` only with a real domain. For a local check you can create a self-signed certificate (for example `openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj "/CN=localhost" ...`). Browsers warn about self-signed certificates; this only proves the TLS configuration works. It is not a valid public certificate.

## 4. Local development (no HTTPS)

The base stack stays on HTTP:
```
cd venturex
docker compose up -d --build
```
Open `http://localhost:5173`. There is no redirect to HTTPS in this mode, and cookies are HttpOnly and SameSite=Lax without the Secure flag.

## 5. Reverse proxy and client IP

- The backend has no published port.
- nginx overwrites `X-Real-IP` with the real peer address and sends only that peer in `X-Forwarded-For`.
- The backend accepts `X-Real-IP` only when `VENTUREX_TRUST_PROXY_HEADERS=true` and the direct peer is in `VENTUREX_TRUSTED_PROXY_CIDRS` (compose default `172.16.0.0/12`). Other peers cannot spoof their address.
- Rate limit buckets per client IP: general API (600/min), sensitive operations (30/min), authentication (20 per 15 minutes).

## 6. PostgreSQL backup and restore

- Backups use `pg_dump --format=custom`. Files end in `.dump` and are stored in `/data/reports/backups` inside the `backend_data` volume.
- Each backup has a `.metadata.json` sidecar with format, size, SHA-256, creation time and tool version.
- A legacy JSON table dump is still available: `POST /api/admin/backup?format=json`. Restore accepts `.json` as well.
- Only admins with `backup.manage` can create, list or restore backups.

### Restore validation

Before the live database changes, the backend:
1. reads the archive with `pg_restore --list` and checks every required table,
2. restores it into a temporary verification database and checks the tables and an active super admin account,
3. writes a safety backup of the live database,
4. restores the live database with `pg_restore --single-transaction --exit-on-error`.

The temporary database is always dropped. The database user needs permission to create a temporary database (the compose PostgreSQL superuser has it).

### Manual recovery from a backup file

Run a restore during a maintenance window (other clients can hold table locks):

```
docker compose exec backend sh -c 'pg_restore --clean --if-exists --no-owner --no-privileges \
  --single-transaction --exit-on-error \
  --dbname "$VENTUREX_DATABASE_URL" /data/reports/backups/venturex_backup_YYYYMMDD_HHMMSS.dump'
```

Or upload the file in the web interface: Backup Management -> Restore database, and confirm. Restart the backend after a manual restore.

### Backup files and retention

Copy important backups outside the Docker volume. The `backend_data` volume holds backups and generated reports; `pg_data` holds the database. Removing a volume deletes its data.

## 7. First start

- On an empty database, Alembic migrations run at startup, demo data is seeded, and the bootstrap super admin is created from the environment values.
- Change the bootstrap admin password after the first sign-in (Profile menu). The environment value is only used when no users exist.
- Check `/api/health` and `/api/ready`, or open System Status in the interface.

## 8. Automatic Let's Encrypt certificates

`docker-compose.letsencrypt.yml` runs Certbot next to the TLS stack.

1. Point the domain to the server and open ports 80 and 443.
2. Set `VENTUREX_PUBLIC_ORIGIN`, `VENTUREX_PUBLIC_HOST` and `VENTUREX_CERTBOT_EMAIL` in `.env` (see `.env.example`).
3. Start:
   ```
   docker compose -f docker-compose.yml -f docker-compose.tls.yml \
     -f docker-compose.letsencrypt.yml up -d --build
   ```
How it works:
- The Certbot container requests a certificate over HTTP-01 (`/.well-known/acme-challenge/` is served by nginx on port 80).
- `deploy/letsencrypt-entrypoint.sh` checks renewal every 12 hours and copies `fullchain.pem` and `privkey.pem` into the shared `letsencrypt_certs` volume.
- nginx reloads every 10 minutes, so a renewed certificate is loaded without downtime.
- Use `VENTUREX_CERTBOT_STAGING=true` for a dry run with the staging CA.

The host Certbot deploy hook in section 3 is an alternative for servers that already run Certbot outside Docker.

## 9. Restore maintenance mode and rollback

While a restore runs:
- New API requests get `503` with code `maintenance_mode` and `Retry-After: 30`.
- Requests already in progress are allowed to finish (up to 15 seconds) before the restore starts. If they do not finish, the restore stops with `503 database_busy` and the service returns to normal.
- `/api/health` still answers `200` with `status: maintenance` and `/api/ready` answers `503`.
- PostgreSQL restores run in one `pg_restore --single-transaction --exit-on-error` transaction. A failed restore rolls back and leaves the database unchanged.
- SQLite restores put the safety copy back when the copy fails.
- The outcome is written to `.restore_status.json` in the backup folder, shown in `GET /api/admin/system/metrics` and on the System Status page.

Run restores in a maintenance window.

## 10. Observability

- Logs are JSON in production (`VENTUREX_LOG_FORMAT=json` forces it). Each request log line has `request_id`, `method`, `path`, `status`, `duration_ms` and `client_ip`. Bodies, cookies, tokens and passwords are never logged. Response header `X-Request-ID` carries the request id.
- Failed logins are written to the audit log and to the application log, and counted in metrics.
- `/api/health` is the liveness check. `/api/ready` is the readiness check (database and maintenance mode).
- `GET /api/admin/system/metrics` (admin roles) returns: environment, Python version, uptime, process memory (RSS) and CPU time, database latency/version/migration/pool use, maintenance state, request and error counters, slow requests (>= 1 second), failed logins (1 hour and 24 hours) with the 5 latest entries, backup count and latest backup, last restore status, scheduler state, and free disk space.
- The System Status page shows these values for admins.
- Docker health checks cover all three services. Containers restart with `unless-stopped`.
- Resource limits in `docker-compose.yml`: backend 1.5 CPU / 1536 MB, frontend 0.5 CPU / 256 MB, db 1 CPU / 1024 MB. Adjust with `deploy.resources` if your data grows.

## 11. Reproducible dependencies

- `backend/requirements.lock` pins every direct and transitive Python 3.11 dependency. The Docker image installs from the lock file.
- Regenerate after changing `requirements.txt`:
  ```
  cd backend
  docker run --rm -v "$PWD:/app" -w /app python:3.11-slim \
    sh -c "pip install -q -r requirements.txt && pip freeze > /app/requirements.lock"
  ```
- `frontend/package-lock.json` pins the frontend dependencies; use `npm ci` in CI.
- `pytest` and `pip-audit`:
  ```
  cd backend
  docker run --rm -v "$PWD:/app" -w /app python:3.11-slim \
    sh -c "pip install -q -r requirements.lock && pytest -p no:warnings"
  ```
  Known unresolved issue: Pillow 13.0.0 (transitive dependency of ReportLab) has CVE-2026-137940 with no fixed release at the time of the audit. PDF generation only uses local report data; do not process untrusted images with this service. Watch the Pillow release notes and upgrade when a patched version exists.

## 12. Restore and load verification

Only run the restore verification against a disposable stack, never the live one:
```
cd venturex
export VENTUREX_FRONTEND_PORT=5174
export VENTUREX_CORS_ORIGINS=http://localhost:5174
export VENTUREX_SCHEDULER_ENABLED=false
docker compose -p venturex_restore_verify up -d --build
docker compose -p venturex_restore_verify exec -T -e VENTUREX_RESTORE_TEST_CONFIRM=1 \
  backend python scripts/verify_api_restore.py --base-url http://127.0.0.1:8000
docker compose -p venturex_restore_verify down -v
```
The script creates a native backup, adds a marker user, restores the backup through `POST /api/admin/restore`, then checks tables, indexes, constraints, sequences and core row counts in PostgreSQL. It also checks that the marker user is gone and that the API works after the restore.

Read-only load, ramp and soak test (fixed-count mode stays under the general rate limit when total requests are below 600; run duration/heavy modes only on a disposable stack with raised rate limits):
```
cd backend
VX_ADMIN_USERNAME=admin VX_ADMIN_PASSWORD=... \
  docker compose exec -T backend python scripts/load_test.py --base-url http://127.0.0.1:8000 --users 6 --requests 30

# Time-based soak; each virtual user loops for the given seconds
docker compose exec -T backend python scripts/load_test.py --users 10 --duration 180

# Add analytics and ML endpoints for saturation testing
docker compose exec -T backend python scripts/load_test.py --users 40 --duration 30 --heavy
```
The script is read-only and prints JSON with throughput, error rate, p50/p95/p99 and per-endpoint timings.

Live scheduler loop verification (disposable stack only): copy `backend/scripts/verify_live_scheduler.py` into the backend container and run `--phase main`, restart the backend container, then run `--phase after-restart`. It checks automatic due execution, history, failure/retry, disabled skip, timezone handling, restart recovery and cleanup through the API.

## 13. Single-worker deployment rule

Only one backend worker is supported. Request draining, maintenance state and in-process ML caches assume one worker. Production startup validation rejects `WEB_CONCURRENCY`, `UVICORN_WORKERS` or `--workers` above 1. The Docker image starts uvicorn with `--workers 1 --timeout-graceful-shutdown 20`, and `stop_grace_period` is 30 seconds.

## 14. Network isolation and ports

- Two networks are defined: `backend_internal` (internal, no external route) for `db` and `backend`, and `edge` for `frontend` and `backend`.
- `db` joins only `backend_internal`; it publishes no host port. Port 5432 is never reachable from outside.
- `backend` joins `backend_internal` and `edge`; it publishes no host port. Port 8000 is never reachable from outside.
- `frontend` publishes only the configured HTTP port in base mode (default 5173) or 80/443 with the TLS override (`ports: !override`).
- Verify with `docker compose config` and `docker ps` before release. Only the frontend should show host port mappings.

## 15. Automatic backups, retention and monitoring

- The background loop runs automatic native backups when `VENTUREX_BACKUP_SCHEDULE_ENABLED=true` (compose default). Defaults: every 24 hours, keep 14, mark stale after 26 hours. State is in `/data/reports/backups/.auto_backup_state.json`.
- Manual backup creation also applies retention. `GET /api/admin/backups/verify?name=...` checks the SHA-256 sidecar and rejects path traversal.
- Metrics, alerts and the Prometheus endpoint are described in `docs/MONITORING.md`. `docker-compose.monitoring.yml` adds Prometheus, Alertmanager and Promtail.
- Disaster recovery, off-host copies and maintenance lock rules are described in `docs/DISASTER_RECOVERY.md`.
- Security controls and the residual Pillow risk are described in `docs/SECURITY.md`.

## 16. Certificate expiry monitoring

`deploy/check-cert-expiry.sh /path/to/fullchain.pem [warn_days]` exits `0` when the certificate is valid for more than `warn_days` (default 14) and exits `1` when it expires soon, has expired or cannot be read. Add it to cron and alert on non-zero exit:

```
0 8 * * * /opt/venturex/deploy/check-cert-expiry.sh /opt/venturex/certs/fullchain.pem 14 >> /var/log/venturex-cert.log 2>&1
```

## 17. Performance and capacity notes

Measured on the disposable stack through the bundled nginx proxy (single backend worker, PostgreSQL limited to 1 CPU / 1 GB):

- Light load (1 user): about 32 req/s; 5 users: about 46 req/s; 10–80 users: plateau around 41–46 req/s with 0 errors.
- Latency grows with concurrency because PostgreSQL reaches its 1 CPU limit: p95 is about 77 ms at 1 user, 274 ms at 5, 515 ms at 10, 1.2 s at 20, 1.9 s at 40 and 3.5 s at 80.
- Heavy analytics/ML endpoints at 40 users: about 16 req/s, p95 about 6.3 s, 0 errors.
- Saturation limit is the database CPU allocation, not the backend worker. For higher throughput, give PostgreSQL more CPU/memory or add a read replica; do not increase backend workers above 1.
- Health checks and request draining use a dedicated connection pool. Under high load `/api/health` stays fast and connections return to idle.

## 18. Dependency and audit commands

```
npm audit                              # all frontend dependencies and dev tooling (0 vulnerabilities)
npm audit --omit=dev                   # frontend production dependencies (0 vulnerabilities)
pip-audit -r backend/requirements.lock  # runtime lock (only Pillow CVE-2026-137940, no fix available)
```

## 19. Render single-service trial deployment

The `render.yaml` blueprint runs one free Python web service that serves the committed `frontend/dist` build and the FastAPI API from the same origin, plus one free Render Postgres database.

### Environment variables

- `VENTUREX_SERVE_FRONTEND=true` and `VENTUREX_FRONTEND_DIST=/opt/render/project/src/frontend/dist`.
- `VENTUREX_APP_ENV=production`, `VENTUREX_ENFORCE_AUTH=true`, `VENTUREX_COOKIE_SECURE=true`.
- `VENTUREX_COOKIE_SECRET` is generated by Render. Keep the value stable; changing it signs out every user.
- `VENTUREX_BOOTSTRAP_ADMIN_USERNAME` / `VENTUREX_BOOTSTRAP_ADMIN_PASSWORD` create the first super admin only when the database has no users.
- Remove one-time `VENTUREX_RECOVERY_ADMIN_*` variables after the recovery login succeeds. If they stay set, every restart resets that password again.
- Never commit a real `.env`; only `.env.example` belongs in Git.

### Caching, compression and wake-up

- The backend compresses responses over 1 KB (`GZipMiddleware`).
- Hashed files under `/assets/*` are served with `Cache-Control: public, max-age=31536000, immutable`.
- Other public files are cached for one hour. `index.html` is served with `Cache-Control: no-cache` so a new deploy loads immediately.
- Free instances sleep after idle time. The first request can take about a minute. The React API client waits 35 seconds per attempt and retries safe requests four times with growing delays.

### Health checks

- Liveness: `GET /api/health` returns 200 and database state.
- Readiness: `GET /api/ready` returns 200 only when the database is reachable and maintenance mode is off.
- Metrics: `GET /api/admin/system/metrics` (admin only) shows memory, uptime, slow requests and failed logins.

### Rollback

1. List deployments in Render or run `git log --oneline` locally.
2. Revert the last commit with `git revert <commit>` and push to `main`. Render redeploys the previous code automatically.
3. Never rewrite `main` or force-push; user data and sessions live in Postgres and are not affected by a code rollback.
4. Database migrations run at startup. Every migration has a `downgrade()` that only removes the objects it added. To roll back the latest index migration with Alembic, run `alembic downgrade e5f6a7b8c9d1` from `backend/`. It drops indexes only; table data stays.
5. If a deploy fails, use Render's rollback to the previous successful deploy, then confirm `/api/health` and `/api/ready` return 200.

### Backups on the free plan

The free Render filesystem is temporary. Generated reports, uploaded market-research files, model files created at runtime and `.dump` backup files are lost on restart. Use `POST /api/admin/backup?format=json` and download the JSON file for off-host copies, or upgrade to a paid persistent disk. The committed `frontend/dist`, `backend/models` artifacts and the Render Postgres data survive restarts.
