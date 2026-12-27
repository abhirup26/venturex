# VentureX Monitoring and Alerting

This guide describes the metrics, logs and ready-to-use configuration for monitoring a production VentureX stack.

## 1. Health endpoints

| Endpoint | Auth | Purpose |
|---|---|---|
| `GET /api/health` | Public | Liveness. Returns API status, database connection, maintenance flag and version. Docker health check uses this endpoint. |
| `GET /api/ready` | Public | Readiness. Returns `503` in maintenance mode or when the database is unavailable. |
| `GET /api/admin/system/metrics` | Admin session | JSON metrics used by the System Status page. |
| `GET /api/admin/system/metrics/prometheus` | Admin session **or** monitoring bearer token | Prometheus text format (version 0.0.4). |

The Prometheus endpoint requires authorization. Options:

1. Admin session cookie (same as the JSON metrics endpoint).
2. `Authorization: Bearer <VENTUREX_MONITORING_TOKEN>` when `VENTUREX_MONITORING_TOKEN` is set. The token grants access only to this path.

Set the token in `.env` (never commit it):

```
VENTUREX_MONITORING_TOKEN=replace-with-a-long-random-token
```

## 2. Prometheus metrics

Important series:

- API: `venturex_up`, `venturex_uptime_seconds`, `venturex_requests_total`, `venturex_responses_4xx_total`, `venturex_responses_5xx_total`, `venturex_unhandled_errors_total`
- Database: `venturex_database_connected`, `venturex_database_latency_ms`, `venturex_db_pool_checkedout`
- Process: `venturex_process_resident_memory_bytes`, `venturex_process_cpu_seconds_total`
- Disk: `venturex_disk_free_percent` (reports volume)
- Auth: `venturex_failed_logins_last_hour`, `venturex_failed_logins_last_24h`, `venturex_failed_login_entries` (labelled)
- Scheduler: `venturex_scheduler_schedules_total`, `venturex_scheduler_schedules_failed`, `venturex_scheduler_runs_failed_24h`, `venturex_scheduler_last_run_timestamp_seconds`
- Backups: `venturex_backups_count`, `venturex_backup_latest_timestamp_seconds`, `venturex_backup_latest_size_bytes`, `venturex_auto_backup_last_success_timestamp_seconds`, `venturex_auto_backup_due_timestamp_seconds`
- Restore: `venturex_restore_last_status{status="none|running|success|failed|rolled_back"}`
- Alerts: `venturex_alerts_active` and `venturex_alert_active{code,severity}`

The JSON endpoint also contains recent slow requests (>= 1 second), recent failed logins, scheduler history summary, backup state, last restore state and the computed alert list.

## 3. Alerts

`deploy/monitoring/alerts.yml` contains alerts for:

- API down, database unavailable
- Restore failure, automatic backup failure, stale backup
- Low disk space
- Any 5xx responses in 5 minutes
- Failed-login spike (10 or more in one hour)
- Failed schedule or failed scheduler run in 24 hours
- High process memory (above 1.3 GB)

The backend also exposes computed alerts as `venturex_alert_active` so Alertmanager or any metrics system can consume them.

## 4. Integration-ready monitoring stack

`docker-compose.monitoring.yml` adds Prometheus, Alertmanager and Promtail to the base stack. It uses:

- `deploy/monitoring/prometheus.yml` – scrapes `backend:8000/api/admin/system/metrics/prometheus` with the monitoring bearer token.
- `deploy/monitoring/alerts.yml` – alert rules.
- `deploy/monitoring/alertmanager.yml` – receiver placeholder; add your email, Slack or PagerDuty receiver before production use.
- `deploy/monitoring/promtail.yml` – ships Docker container logs to Loki when a Loki service is added. Remove the Loki client block or add a `loki` service to enable shipping.

Example (disposable or production host with the token set in `.env`):

```
docker compose -f docker-compose.yml -f docker-compose.tls.yml \
  -f docker-compose.monitoring.yml up -d
```

Expose Prometheus/Alertmanager only on a private interface or through your operations VPN. They have no public ports in the override by default.

## 5. Logs

- Logs are structured JSON when `VENTUREX_APP_ENV=production` (also when `VENTUREX_LOG_FORMAT=json`).
- Every completed request has: `timestamp`, `level`, `logger`, `event`, `request_id`, `method`, `path`, `status`, `duration_ms`, `client_ip`.
- Failed logins produce audit events and log records. Passwords, tokens, cookies and request bodies are not logged.
- Response header `X-Request-ID` returns the request id; a valid incoming `X-Request-ID` is reused.
- Background jobs log `scheduler_tick`, `schedule_succeeded`, `schedule_failed` and `auto_backup_tick`.

## 6. Verifying monitoring

```
# No credentials -> 401
curl -i http://localhost:5173/api/admin/system/metrics/prometheus

# With token -> 200
curl -H "Authorization: Bearer $VENTUREX_MONITORING_TOKEN" \
  http://localhost:5173/api/admin/system/metrics/prometheus
```

On the running stack, the admin System Status page reads the same data from `/api/admin/system/metrics`.
