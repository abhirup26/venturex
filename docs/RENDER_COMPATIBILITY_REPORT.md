# VentureX Render Deployment Compatibility Report

Date: 2026-12-29. Status: code inspection only. No feature has been tested online.

## 1. Short answer

Render Free can host the whole app at zero cost only after small code changes. The free
defaults break four things:

1. **Login cookies** between two separate Render services (`*.onrender.com` is on the
   Public Suffix List, so two services are cross-site; `SameSite=Lax` cookies are not sent).
2. **Database persistence**: free Render Postgres expires 30 days after creation and is
   deleted 14 days later.
3. **Files**: free Render web services cannot attach a persistent disk. Report files,
   backups and ML model files sit on a filesystem that is wiped on restart or deploy.
4. **Background jobs**: a free web service sleeps after 15 minutes without traffic, and
   Render has no free background worker or cron job.

Recommended zero-cost architecture:

- **One Render Free Docker web service** that serves the built React site and the FastAPI
  API from the same origin (the existing `frontend/nginx.conf` already proxies `/api`).
- **Neon Free Postgres** (1 GB, no expiry, scale-to-zero) as `VENTUREX_DATABASE_URL`.
- **GitHub Actions** (free) as the clock that calls a small admin endpoint for due report
  schedules and backups while the service is awake.
- **Cloudflare R2** (10 GB free) for report files and database backups, through a small
  storage adapter. Upload files are already stored only as database rows, so they need no
  object storage.
- ML models are built or loaded at deploy time, or retrained on demand.

Minimum paid upgrade if no code changes are wanted: Render Starter web service (about
$7/month, no sleep) + 1 GB persistent disk ($0.25/month) + paid Render Postgres (about
$6/month) or Neon. This fixes sleep, disk and database expiry, but the in-memory report
history (see 6.1) should still be moved to the database.

## 2. What the project actually uses

- Backend: FastAPI, SQLAlchemy 2, Alembic, pandas, numpy, scikit-learn, reportlab,
  openpyxl, python-multipart. SQLite in dev, PostgreSQL in the Docker stack.
- Frontend: React 18, Vite 6, axios, recharts. Built to static files. API origin comes from
  `VITE_API_BASE_URL`; default is relative `/api`.
- Auth: HttpOnly session cookie + CSRF cookie, both `SameSite=Lax`. Sessions, CSRF secret,
  rate limits, audit logs, settings, schedules, recommendations and feedback are in the
  database.
- No third-party API keys are used anywhere. The AI assistant is deterministic rule code
  over database facts (no language model). ML is local scikit-learn. Report generation is
  local reportlab/openpyxl.
- Optional self-chosen secrets only: `VENTUREX_COOKIE_SECRET`,
  `VENTUREX_BOOTSTRAP_ADMIN_PASSWORD`, `VENTUREX_ML_RETRAIN_API_KEY`,
  `VENTUREX_MONITORING_TOKEN`.
- Uploaded CSV/TSV/XLSX files are validated in memory and written to database tables only.
  The raw file is not saved to disk; version metadata (name, checksum, row counts) is in
  the database. This meets the "no ephemeral upload storage" rule already.
- Local files that the app writes: generated reports (`VENTUREX_REPORTS_DIR`), backups and
  maintenance state under the same folder, and ML models (`backend/models/*.joblib`).
- Repo data needed at runtime: `backend/data/processed/*.csv` seed files (tracked in git,
  copied into a Docker image).

## 3. Render Free limits (checked 2026-12-29 on Render docs)

- Free web service: 0.1 CPU, 512 MB RAM, 1 instance, sleeps after 15 idle minutes, about
  1 minute cold start, "may restart at any time". 750 instance hours per workspace/month.
- Free web services cannot attach a persistent disk. Disks need a paid instance
  ($0.25/GB-month).
- Free Postgres: one per workspace, 1 GB, no backups, expires 30 days after creation,
  deleted 14 days after expiry.
- Free static sites exist, but a static site on `onrender.com` + API on `onrender.com`
  breaks the cookie login (see 1).
- Background workers, private services and cron jobs have no free plan. Cron jobs have a
  $1/month minimum.
- Docker web services are supported on the free plan.
- Free Postgres has no recovery or logical backups. Render paid Postgres has PITR and
  7-day logical backups.

## 4. Feature compatibility

Each block covers: (1) works after deploy, (2) backend/frontend dependencies,
(3) database, (4) file storage, (5) CPU/RAM, (6) external keys, (7) workers/jobs,
(8) Render Free support, (9) free alternative.

### 4.1 Authentication, users, RBAC, audit logs

1. Not on the README plan (frontend on Vercel + backend on Render fails cookies). Works
   when frontend and API share one origin. Sessions persist in the database.
2. FastAPI middleware + `/api/auth/*`, `/api/admin/audit-logs`; React `AuthContext`,
   login page, User Management, Audit Logs.
3. Tables `app_user`, `user_session`, `password_reset_token`, `audit_log`,
   `rate_limit_event`. PostgreSQL via `VENTUREX_DATABASE_URL`.
4. None.
5. Low. Login hashing is scrypt/PBKDF2-style work; fine on 0.1 CPU but slow under bursts.
6. None. `VENTUREX_COOKIE_SECRET` is a required self-chosen secret.
7. None.
8. Supported with one origin, `VENTUREX_APP_ENV=production`, `VENTUREX_COOKIE_SECURE=true`,
   stable `VENTUREX_COOKIE_SECRET`, and a non-expiring Postgres (Neon) or paid Render
   Postgres. Password reset has no email sender; when auth is enforced the token is not
   returned by the API, so reset needs an admin. Same on any host.
9. Neon Free Postgres, or Render paid Postgres (~$6/month). No other service needed.

### 4.2 Core BI dashboards (Overview, Revenue, Customers, Products, Marketing, Finance, Cities)

1. Works. All figures come from database queries.
2. FastAPI analytics modules (`app/analytics`, `app/services`), SQLAlchemy; React pages,
   recharts, axios.
3. Analytics tables (`orders`, `order_item`, `customer`, `product`, `city`, `expense`,
   `marketing_campaign`, `discount`, `payment`, `delivery`) plus users/settings.
4. None.
5. Medium at request time: pandas/numpy aggregation over ~2,000 orders is fast; cold start,
   shared 0.1 CPU and 512 MB are the limit. Larger uploaded data will need more CPU/RAM.
6. None.
7. None.
8. Supported. First request after sleep waits about 1 minute, plus startup migrations and
   seed check. 512 MB is enough for the current data size.
9. Neon Free for the database. Full-feature zero-cost alternative: Oracle Cloud Always
   Free VM running the existing Docker Compose stack.

### 4.3 Customer intelligence: RFM segments, cohorts, churn risk, CLV, tags and notes

1. Works. Customer tags and notes are database rows.
2. `customer_service`, `rfm`, `customer_intel_service`; Churn risk card needs the ML churn
   model (see 4.6).
3. `customer`, `orders`, `customer_note`, `customer_tag`.
4. None.
5. Medium for RFM/cohort scans over the full table on 0.1 CPU.
6. None.
7. None.
8. Supported on Neon + single-origin Render service. Churn risk card depends on ML model
   availability (see 4.6).
9. Neon Free.

### 4.4 Financial analysis: P&L, expenses, break-even, scenario simulator

1. Works.
2. `finance_service`, `financials`; React Finance page and calculator components.
3. `orders`, `order_item`, `expense`, `product_cost`.
4. None.
5. Low to medium. Scenario simulation runs repeated queries; slow on 0.1 CPU, still works.
6. None.
7. None.
8. Supported.
9. Neon Free.

### 4.5 Business, Decision and Enterprise intelligence (insights, alerts, comparisons, what-if)

1. Works. Alert thresholds are saved in `app_setting`; comparisons export CSV in the
   response body.
2. `business_intelligence_service`, `decision_intelligence_service`,
   `enterprise_intelligence_service`, `recommendation_service`; React pages for each.
3. `app_setting`, analytics tables, `recommendation` and related tables.
4. No persistent file; CSV export is streamed in memory.
5. Medium. Short TTL caches are in process memory only (safe: they are computed results,
   not business data).
6. None.
7. None. Notification preferences are saved settings; there is no email or push sender.
8. Supported.
9. Neon Free.

### 4.6 ML prediction and forecasting (sales forecast, churn, purchase, demand, explanations, intervals, retrain)

1. Works in code, but **not reliable on Render Free**. The demand model file is about
   93 MB (`demand.joblib`, 200-tree RandomForestRegressor with `n_jobs=-1`). The container
   has 512 MB RAM and 0.1 CPU. First call trains models inside the request, so it can
   exceed the 30-second ML request timeout and return 504. Model files are written to the
   app filesystem and are lost on restart or deploy, so training repeats after each
   restart.
2. `app/ml/*`, scikit-learn, pandas, joblib; `ml_prediction_cache` table; `/api/ml/*`;
   Predictive Intelligence page.
3. `ml_prediction_cache` table (Alembic migration `d4e7b2c9a1f3`) plus analytical tables.
4. `backend/models/*.joblib` and `*.json` on local disk. This is derived data (can be
   retrained), but it is lost on every restart.
5. **High for free tier**: 93 MB model on disk, memory above 512 MB likely during training,
   CPU-bound training far above 30 seconds on 0.1 CPU.
6. None. Optional `VENTUREX_ML_RETRAIN_API_KEY` header for `/api/ml/retrain`.
7. Training runs in the request (lazy `ensure_models`); a retrain is a POST call. No worker
   is required, but a worker or build step is the clean way to train.
8. **Partial / unreliable on Free.** Prediction works once a model exists and fits in
   memory. Training and retraining do not fit reliably.
9. Free options: (a) train models during Docker image build and ship the joblib files in
   the image, then only retrain on demand; (b) store models in Cloudflare R2 or Postgres
   and load them (small code change); (c) move training to a GitHub Actions job that runs
   `/api/ml/retrain` or a script and uploads the artifacts. Minimum paid upgrade for
   reliable in-app training: Render Standard (1 CPU, 2 GB, about $25/month) plus a
   persistent disk, or an Oracle Always Free VM (24 GB RAM) for zero cost.

### 4.7 AI recommendations and feedback/outcomes (rule-based and predictive)

1. Works. Recommendations, status, assignee, notes, feedback and outcomes are database
   rows. Predictive recommendations depend on the ML models (see 4.6).
2. `recommendation_service`, `feedback_service`, `ml/service.py`; React Recommendations
   page and feedback components.
3. `recommendation`, `recommendation_note`, `recommendation_feedback`,
   `recommendation_outcome`.
4. None.
5. Low for rule-based parts; medium when ML prediction feeds them.
6. None.
7. None.
8. Supported for rule-based and stored feedback. Predictive recommendations inherit the ML
   limits in 4.6.
9. Neon Free; ML options as in 4.6.

### 4.8 AI assistant and anomaly detection

1. Works. It is deterministic code over database facts; no language model, no external API.
2. `ai_assistant_service`, `facts/*`; `/api/ai/ask`, `/api/ai/anomalies`; AI Assistant and
   Anomalies pages.
3. Analytical tables.
4. None.
5. Low to medium (fact queries on demand).
6. None.
7. None.
8. Supported.
9. Neon Free.

### 4.9 CSV, TSV and XLSX uploads and data processing pipeline (Data Intelligence page)

1. Works. Files are read in memory, validated, cleaned and inserted into the real tables.
   The raw upload is not stored as a file. Dataset versions, jobs, schemas, quality
   reports and errors are database rows.
2. `datasets/processing.py`, `services/ingestion_service.py`, `/api/datasets/*`; React
   Data Intelligence page. Market research import uses `/api/market/import` (CSV/XLSX).
3. `datasets`, `dataset_versions`, `dataset_schemas`, `processing_jobs`,
   `data_quality_reports`, `processing_errors`, plus target tables.
4. No file storage needed. Request body limit is 10 MB
   (`request_size_and_rate_limit`); dataset max file bytes are checked in processing.
5. Medium: pandas reads the whole file plus 10 MB of bytes in RAM. Fine for a few MB on
   512 MB; a 10 MB upload plus analytics can be tight on 0.1 CPU and takes several
   seconds. Uploads run synchronously in the request, so a slow import can hit client
   timeouts (frontend axios timeout is 20 s).
6. None.
7. No worker needed today; the job row exists but processing is inline in the request.
8. Supported for small files on Neon + single-origin Render service.
9. Neon Free. If large imports are needed, move ingestion to a background worker (paid
   Render) or run it in GitHub Actions.

### 4.10 Editable user inputs (settings, product costs, alert config, notes, tags, statuses)

1. Works. All edits are saved in database tables (`app_setting`, `product_cost`,
   `recommendation*`, `customer_note`, `customer_tag`).
2. Corresponding services and routes; React pages.
3. Those tables.
4. None.
5. Low.
6. None.
7. None.
8. Supported with a persistent Postgres.
9. Neon Free.

### 4.11 Reports and export (PDF, XLSX, CSV, JSON preview/generate/download/history/delete, data export)

1. **Partly broken on any free host.** Preview, generate, export-data and the first
   download work while the same instance is alive. Downloads and history are lost on
   restart or deploy because history is a Python dict in memory (`_report_history` in
   `app/services/reports_service.py`) and files are written to local disk
   (`VENTUREX_REPORTS_DIR`). This breaks the "no in-memory storage for permanent business
   data" rule and needs a database table for history before production.
2. reportlab, openpyxl, FastAPI; React Reports page.
3. Currently none for history; database used for figures.
4. Generated files in `VENTUREX_REPORTS_DIR` (ephemeral on Render Free). Scheduled runs
   store `report_id` in `report_schedule_run`, which also points at in-memory history.
5. PDF generation with reportlab is CPU-heavy; on 0.1 CPU a full PDF takes many seconds
   and can hit the 20 s frontend timeout.
6. None.
7. None for generation; scheduled generation uses the scheduler (4.12).
8. **Partial.** Works as a one-off while awake; history and files do not persist on Free.
9. Free: store report history in Postgres and report files in Cloudflare R2 (code change),
   or email/stream the file immediately without storing it. Minimum paid: Render Starter
   (about $7/month, no sleep) + 1 GB disk ($0.25/month).

### 4.12 Report scheduler (daily/weekly/monthly)

1. Works in code; the loop runs only while the process is alive. On Render Free the
   service sleeps after 15 minutes, so due runs are missed until the next wake-up, and
   Render has no free cron.
2. `scheduler_service`, background task in `app/main.py` (`_scheduler_loop`),
   `/api/scheduler/*`; React Scheduler page.
3. `report_schedule`, `report_schedule_run`.
4. Uses report storage from 4.11.
5. Low, but it only ticks inside the web process.
6. None.
7. Yes: in-process background loop (`VENTUREX_SCHEDULER_ENABLED=true`,
   `VENTUREX_SCHEDULER_POLL_SECONDS`).
8. **Not reliable on Free** because of sleep and restarts.
9. Free: add an admin endpoint that calls `run_due_schedules` and trigger it from GitHub
   Actions schedule or a free external cron. Manual `POST /scheduler/schedules/{id}/run`
   already works. Paid: Render Starter (no sleep) or a Render cron job ($1/month minimum).

### 4.13 Backups and restore (admin page)

1. **Not reliable on Free.** Backup files are written to local disk (lost on restart).
   PostgreSQL backups need `pg_dump`/`pg_restore` (present in the Docker image, version
   16) and restore validation creates a temporary database (`CREATE DATABASE`), which a
   managed database user may not be allowed to do. SQLite backups do not apply to
   Postgres. The JSON backup/restore path (`?format=json`) works without those tools but
   still writes files to local disk and can be large (recall admin request limit is
   `VENTUREX_MAX_RESTORE_BYTES` + 1 MB, default 100 MB).
2. `backup_service`, `routes/admin.py`, subprocess calls to pg tools; React Backups page.
3. All tables (backup content).
4. Local folder `<reports_dir>/backups`. Ephemeral on Free.
5. Medium; pg_dump of a 1 GB database is slow and needs disk space on the instance.
6. None.
7. Automatic backup is part of the same in-process background loop (`BACKUP_SCHEDULE_ENABLED`).
8. **Not supported reliably on Free.**
9. Free: keep Neon's restore history (6 hours, one manual snapshot) or run `pg_dump` in
   GitHub Actions and upload to Cloudflare R2 (no app code needed, separate workflow).
   Verify `pg_dump` version matches the Postgres server version. Minimum paid: Render
   Starter + disk, or paid Render Postgres (has PITR and logical backups).

### 4.14 System status, metrics, Prometheus endpoint, monitoring

1. Works. In-memory counters reset on restart (not business data). Metrics expose disk
   space of `VENTUREX_REPORTS_DIR`, database latency, backup and scheduler state.
2. `observability_service`, `/api/admin/system/metrics`, `/prometheus`; React System
   Status page.
3. Counters in memory; backup/scheduler state from files and DB.
4. Reads the reports folder for disk usage.
5. Low.
6. Optional `VENTUREX_MONITORING_TOKEN` (self-chosen) for the Prometheus endpoint.
7. None.
8. Supported. The separate Prometheus/Alertmanager/Promtail stack in
   `docker-compose.monitoring.yml` is not free-hosted on Render; skip it or run it
   elsewhere.
9. Not needed for the app to work. Use Render logs and `/api/health` on Free.

### 4.15 Global search and market expansion (opportunity scoring, competitor intelligence, market research import)

1. Works. Market research import writes rows to `market_research` and
   `imported_competitor`; scoring controls are request inputs or saved settings.
2. `market_service`, `routes/search.py`, `routes/market.py`; React Market Expansion page,
   GlobalSearch.
3. `city`, `competitor`, `market_research`, `imported_competitor`, analytics tables.
4. Import file handled in memory; no stored raw file.
5. Low to medium.
6. None.
7. None.
8. Supported.
9. Neon Free.

## 5. Recommended zero-cost architecture on Render

```
Browser
  |
  v
Render Free Docker Web Service (single origin, one container)
  - nginx serves /assets and React SPA (index.html fallback)
  - nginx proxies /api/* to uvicorn on 127.0.0.1:8000 (one worker)
  |
  +--> Neon Free Postgres (persistent, no expiry, 1 GB)
  |
  +--> Cloudflare R2 (optional, free 10 GB): report files, DB backup files, ML model files

GitHub Actions (free schedule): calls an admin job endpoint (new) for due schedules and backups
```

Why one service: `onrender.com` is on the Public Suffix List. A static site
`venturex.onrender.com` and an API `venturex-api.onrender.com` are cross-site, so the
`SameSite=Lax` session cookie is not sent and login fails. The repo already has an nginx
config that proxies `/api`; a combined Docker image (nginx + uvicorn under a small
supervisor script) keeps the exact same origin model as the Docker stack.

Recommended settings:

- `VENTUREX_APP_ENV=production`
- `VENTUREX_ENFORCE_AUTH=true`
- `VENTUREX_COOKIE_SECURE=true` (HTTPS only on Render)
- `VENTUREX_COOKIE_SECRET` = 32+ random characters, stored only in Render env vars
- `VENTUREX_DATABASE_URL` = Neon URL with `?sslmode=require` (confirm the URL starts with
  `postgresql://`; `session.py` does not rewrite `postgres://`, so add a small
  normalization in `core/config.py` if the provider gives `postgres://`)
- `VENTUREX_BOOTSTRAP_ADMIN_USERNAME` / `VENTUREX_BOOTSTRAP_ADMIN_PASSWORD` (12+ chars)
- `VENTUREX_CORS_ORIGINS` = the single Render HTTPS origin (or a custom domain)
- `VENTUREX_SCHEDULER_ENABLED=false`, `VENTUREX_BACKUP_SCHEDULE_ENABLED=false` on Free,
  and use the external trigger instead
- `VENTUREX_TRUST_PROXY_HEADERS=true` with Render's proxy range only if client IP
  handling is needed for rate limits
- `WEB_CONCURRENCY` unset or `1` (production rejects more than one worker)

## 6. Code gaps to fix before production (not done yet)

1. Report history (`reports_service._report_history`) is in memory. Move it to a database
   table so history and downloads survive restarts.
2. Report files, backups and ML models use local disk. Add an object storage adapter
   (R2/S3) or attach a paid disk. Keep local disk as fallback.
3. Combined single-origin image (nginx + uvicorn in one container) for Render. No code in
   the repo serves the built SPA from FastAPI today.
4. Optional: normalize `postgres://` to `postgresql://` in settings for SQLAlchemy.
5. Optional: admin trigger endpoint for `run_due_schedules` and `run_scheduled_backup_if_due`,
   protected by an admin token, for GitHub Actions cron.
6. Optional: pre-train ML models during image build (or load from object storage) so the
   first ML call does not train inside a 30-second request on 0.1 CPU.

## 7. Deployment plan (not executed)

1. Decide the data path: Neon Free Postgres, and write a one-time copy script from the
   local SQLite database to Postgres that copies every table and verifies row counts. This
   preserves all existing records (orders, users, settings, recommendations, audit logs).
   Do not delete or reset the local SQLite file.
2. Add the combined Dockerfile and entrypoint (nginx + uvicorn, one worker, port from
   `$PORT`, health check `/api/health`).
3. Add the report-history table migration and object storage adapter (or accept the paid
   disk option).
4. Run the full backend and frontend tests again; build the Docker image locally and test
   login, upload, reports, ML and downloads against Postgres.
5. Create the Neon project and database, set env vars in Render (never in git).
6. Create one Render Free Docker web service from the GitHub repo, health check
   `/api/health`.
7. Run Alembic migrations on first start (already automatic), then copy existing data from
   SQLite, or upload the retail orders CSV through Data Intelligence if rows are the only
   data to keep.
8. Test every page online before calling it done: login, dashboards, upload, market import,
   recommendation edit, report generate and download, ML pages (check training time and
   memory), scheduler manual run, backup JSON, restore on a copy.
9. Add the GitHub Actions cron workflow and optional R2 backups.
10. Compute a small external uptime ping only if faster wake-up is wanted; this uses the
    750 free instance hours (about 730 hours for one always-on service) and is not required.

## 8. Minimum paid upgrades

- To remove sleep, allow a disk and keep everything on Render: Render Starter web service
  about $7/month + 1 GB disk about $0.25/month + Render Postgres paid plan about
  $6/month. This gives persistent files, background scheduler and backups without code
  changes. The in-memory report history still needs the database fix.
- For reliable ML training on Render: Render Standard (1 CPU, 2 GB) about $25/month plus
  disk, or pre-train in CI/at build time for free.
- Full zero-cost alternative with no free-tier limits: Oracle Cloud Always Free ARM VM
  (up to 24 GB RAM) running the existing `docker-compose.yml` stack, plus a free DNS name
  and Let's Encrypt certificates. This keeps every feature as built, with the operational
  work of managing the VM and TLS renewal.

## 9. What is not verified

- Nothing was deployed or tested online. All limits come from Render, Neon and Cloudflare
  documentation on 2026-12-29.
- Render Postgres user permissions for `CREATE DATABASE` (needed by the restore check) and
  server version for `pg_dump` were not tested.
- Memory use of ML training on 512 MB was not measured; the 93 MB demand model and
  `n_jobs=-1` make it a clear risk.
- The combined single-origin image does not exist yet.
