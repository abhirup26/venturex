"""Runtime monitoring data for operators and the System Status page."""

from __future__ import annotations

import os
import platform
import resource
import shutil
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import engine
from app.database.sa_models import AuditLog, ReportSchedule, ReportScheduleRun
from app.services import backup_service, maintenance_service

_STARTED_MONOTONIC = time.monotonic()
_COUNTER_LOCK = threading.Lock()
_COUNTERS: Dict[str, int] = {
    "requests_total": 0,
    "responses_4xx": 0,
    "responses_5xx": 0,
    "unhandled_errors": 0,
}
# Most recent request records, for slow-request diagnostics (no query strings).
_RECENT_SLOW: List[Dict[str, Any]] = []
_SLOW_LIMIT = 20
_SLOW_THRESHOLD_MS = 1000.0


def record_request(status_code: int, method: str, path: str, duration_ms: float) -> None:
    with _COUNTER_LOCK:
        _COUNTERS["requests_total"] += 1
        if 400 <= status_code < 500:
            _COUNTERS["responses_4xx"] += 1
        elif status_code >= 500:
            _COUNTERS["responses_5xx"] += 1
        if duration_ms >= _SLOW_THRESHOLD_MS and path.startswith("/api/"):
            _RECENT_SLOW.append(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "method": method,
                    "path": path,
                    "status": status_code,
                    "duration_ms": round(duration_ms, 2),
                }
            )
            del _RECENT_SLOW[:-_SLOW_LIMIT]


def record_unhandled_error() -> None:
    with _COUNTER_LOCK:
        _COUNTERS["unhandled_errors"] += 1


def counter_snapshot() -> Dict[str, Any]:
    with _COUNTER_LOCK:
        counters = dict(_COUNTERS)
        slow = list(reversed(_RECENT_SLOW))
    counters["slow_requests"] = slow
    return counters


def _process_memory_mb() -> float | None:
    try:
        with open("/proc/self/statm", encoding="utf-8") as handle:
            resident_pages = int(handle.read().split()[1])
        return round(resident_pages * os.sysconf("SC_PAGE_SIZE") / (1024 * 1024), 2)
    except Exception:
        return None


def _cpu_seconds() -> float | None:
    try:
        usage = resource.getrusage(resource.RUSAGE_SELF)
        return round(usage.ru_utime + usage.ru_stime, 2)
    except Exception:
        return None


def _database_metrics() -> Dict[str, Any]:
    started = time.perf_counter()
    info: Dict[str, Any] = {"dialect": engine.dialect.name}
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            if engine.dialect.name == "postgresql":
                version = connection.execute(text("SELECT version()")).scalar()
                info["version"] = str(version).split(" on ")[0] if version else None
            else:
                version = connection.execute(text("SELECT sqlite_version()")).scalar()
                info["version"] = f"SQLite {version}" if version else "SQLite"
        info["connected"] = True
        info["latency_ms"] = round((time.perf_counter() - started) * 1000, 2)
    except Exception as exc:
        info["connected"] = False
        info["latency_ms"] = round((time.perf_counter() - started) * 1000, 2)
        info["error"] = exc.__class__.__name__
        return info
    try:
        with engine.connect() as connection:
            info["migration"] = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar()
    except Exception:
        info["migration"] = None
    pool = engine.pool
    for attribute in ("size", "checkedin", "checkedout", "overflow"):
        getter = getattr(pool, attribute, None)
        if callable(getter):
            try:
                info[f"pool_{attribute}"] = getter()
            except Exception:
                pass
    return info


def _failed_login_metrics(db: Session) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    hour_cutoff = (now - timedelta(hours=1)).isoformat()
    day_cutoff = (now - timedelta(hours=24)).isoformat()
    last_hour = db.execute(
        select(func.count(AuditLog.id)).where(
            AuditLog.action == "login_failed", AuditLog.created_at >= hour_cutoff
        )
    ).scalar() or 0
    last_day = db.execute(
        select(func.count(AuditLog.id)).where(
            AuditLog.action == "login_failed", AuditLog.created_at >= day_cutoff
        )
    ).scalar() or 0
    recent = db.execute(
        select(AuditLog.entity_id, AuditLog.ip_address, AuditLog.created_at)
        .where(AuditLog.action == "login_failed")
        .order_by(AuditLog.id.desc())
        .limit(5)
    ).all()
    return {
        "failed_logins_last_hour": int(last_hour),
        "failed_logins_last_24h": int(last_day),
        "recent_failed_logins": [
            {"username": row[0], "ip_address": row[1], "at": row[2]} for row in recent
        ],
    }


def _scheduler_metrics(db: Session) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    cutoff = (now - timedelta(hours=24)).isoformat()
    rows = db.execute(select(ReportSchedule)).scalars().all()
    failed = [row for row in rows if (row.last_status or "").startswith("failed")]
    runs = db.execute(
        select(ReportScheduleRun).where(ReportScheduleRun.started_at >= cutoff)
    ).scalars().all()
    last_run = db.execute(
        select(ReportScheduleRun).order_by(ReportScheduleRun.id.desc()).limit(1)
    ).scalar_one_or_none()
    return {
        "enabled": bool(settings.scheduler_enabled),
        "poll_seconds": settings.scheduler_poll_seconds,
        "schedules_total": len(rows),
        "schedules_failed": len(failed),
        "runs_last_24h": len(runs),
        "runs_failed_last_24h": len([run for run in runs if run.status == "failed"]),
        "last_run": (
            {
                "id": last_run.id,
                "schedule_id": last_run.schedule_id,
                "trigger": last_run.trigger,
                "status": last_run.status,
                "attempt": last_run.attempt,
                "started_at": last_run.started_at,
                "finished_at": last_run.finished_at,
                "report_id": last_run.report_id,
                "error": last_run.error,
            }
            if last_run is not None
            else None
        ),
        "schedules": [
            {
                "id": row.id,
                "name": row.name,
                "enabled": bool(row.enabled),
                "last_run_at": row.last_run_at,
                "next_run_at": row.next_run_at,
                "last_status": row.last_status,
                "failure_count": int(row.failure_count or 0),
            }
            for row in rows[:20]
        ],
    }


def _backup_metrics() -> Dict[str, Any]:
    files = backup_service.backup_files()
    latest = None
    if files:
        newest = files[0]
        metadata = backup_service.read_metadata(newest) or {}
        latest = {
            "name": newest.name,
            "format": metadata.get("format"),
            "size_bytes": newest.stat().st_size,
            "created_at": metadata.get("created_at"),
        }
    return {
        "backup_count": len(files),
        "latest_backup": latest,
        "last_restore": backup_service.read_restore_status(),
        "automatic": backup_service.read_auto_backup_status(),
        "schedule_enabled": bool(settings.backup_schedule_enabled),
        "interval_hours": settings.backup_interval_hours,
        "retention_count": settings.backup_retention_count,
    }


def _disk_metrics() -> Dict[str, Any]:
    try:
        usage = shutil.disk_usage(Path(settings.reports_dir))
        return {
            "path": str(Path(settings.reports_dir)),
            "free_bytes": usage.free,
            "total_bytes": usage.total,
            "free_percent": round(usage.free * 100 / usage.total, 1) if usage.total else None,
        }
    except Exception as exc:
        return {"path": str(Path(settings.reports_dir)), "error": exc.__class__.__name__}


def _parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _operational_alerts(metrics: Dict[str, Any]) -> List[Dict[str, str]]:
    alerts: List[Dict[str, str]] = []

    def add(code: str, severity: str, message: str) -> None:
        alerts.append({"code": code, "severity": severity, "message": message})

    if not metrics["database"].get("connected"):
        add("database_unavailable", "critical", "The database does not answer.")
    restore = metrics["backups"].get("last_restore") or {}
    if restore.get("status") == "failed":
        add("restore_failed", "critical", "The last database restore failed.")
    elif restore.get("status") == "in_progress":
        add("restore_in_progress", "info", "A database restore is running.")
    if metrics["scheduler"].get("schedules_failed", 0) > 0:
        add("scheduler_schedule_failed", "warning", "At least one report schedule is in a failed state.")
    if metrics["scheduler"].get("runs_failed_last_24h", 0) > 0:
        add("scheduler_runs_failed", "warning", "A report schedule run failed in the last 24 hours.")
    automatic = metrics["backups"].get("automatic") or {}
    if metrics["backups"].get("schedule_enabled"):
        if automatic.get("last_status") == "failed":
            add("automatic_backup_failed", "critical", "The last automatic database backup failed.")
    latest = metrics["backups"].get("latest_backup")
    if latest:
        created = _parse_dt(latest.get("created_at"))
        if created is not None:
            age_hours = (datetime.now(timezone.utc) - created).total_seconds() / 3600
            if age_hours > float(settings.backup_stale_after_hours):
                add("backup_stale", "warning", "The newest database backup is older than expected.")
    elif metrics["backups"].get("schedule_enabled"):
        add("no_backup_found", "warning", "Automatic backups are enabled but no backup file exists yet.")
    disk = metrics["disk"].get("free_percent")
    if isinstance(disk, (int, float)) and disk < 15:
        add("disk_low", "critical", "Free disk space for reports and backups is below 15 percent.")
    if metrics["requests"].get("responses_5xx", 0) > 0:
        add("server_errors", "warning", "The API returned server errors since startup.")
    if metrics["auth"].get("failed_logins_last_hour", 0) >= 10:
        add("failed_login_spike", "warning", "Ten or more failed sign-in attempts occurred in the last hour.")
    return alerts


def collect_metrics(db: Session) -> Dict[str, Any]:
    """Summary for operators. Contains no secrets, tokens or request bodies."""
    memory_mb = _process_memory_mb()
    cpu_seconds = _cpu_seconds()
    uptime = round(time.monotonic() - _STARTED_MONOTONIC, 1)
    metrics = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "app": {
            "environment": settings.app_env,
            "python": platform.python_version(),
            "uptime_seconds": uptime,
            "memory_rss_mb": memory_mb,
            "cpu_seconds_total": cpu_seconds,
            "cpu_seconds_per_uptime_minute": (
                round(cpu_seconds / (uptime / 60), 3) if cpu_seconds is not None and uptime > 0 else None
            ),
        },
        "database": _database_metrics(),
        "maintenance": maintenance_service.maintenance.snapshot(),
        "requests": counter_snapshot(),
        "auth": _failed_login_metrics(db),
        "backups": _backup_metrics(),
        "scheduler": _scheduler_metrics(db),
        "disk": _disk_metrics(),
    }
    metrics["alerts"] = _operational_alerts(metrics)
    return metrics


def _escape_label(value: Any) -> str:
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def render_prometheus(db: Session) -> str:
    """Render collected metrics as Prometheus text exposition format."""
    metrics = collect_metrics(db)
    app = metrics["app"]
    database = metrics["database"]
    requests = metrics["requests"]
    auth = metrics["auth"]
    backups = metrics["backups"]
    scheduler = metrics["scheduler"]
    disk = metrics["disk"]
    lines: List[str] = []

    def add(name: str, value: Any, help_text: str, labels: Dict[str, Any] | None = None) -> None:
        lines.append(f"# HELP {name} {help_text}")
        lines.append(f"# TYPE {name} gauge")
        label_text = ""
        if labels:
            parts = [f'{key}="{_escape_label(val)}"' for key, val in labels.items()]
            label_text = "{" + ",".join(parts) + "}"
        numeric = value if isinstance(value, (int, float)) and value is not None else 0
        lines.append(f"{name}{label_text} {numeric}")

    add("venturex_up", 1, "1 when the API process is answering.")
    add(
        "venturex_database_connected",
        1 if database.get("connected") else 0,
        "1 when the database connection check passes.",
    )
    add("venturex_database_latency_ms", database.get("latency_ms") or 0, "Database round-trip latency in milliseconds.")
    add("venturex_uptime_seconds", app.get("uptime_seconds") or 0, "API process uptime in seconds.")
    add(
        "venturex_process_resident_memory_bytes",
        round((app.get("memory_rss_mb") or 0) * 1024 * 1024),
        "Resident memory of the API process in bytes.",
    )
    add("venturex_process_cpu_seconds_total", app.get("cpu_seconds_total") or 0, "CPU time used by the API process.")
    add("venturex_requests_total", requests.get("requests_total") or 0, "API requests served since start.")
    add("venturex_responses_4xx_total", requests.get("responses_4xx") or 0, "API 4xx responses since start.")
    add("venturex_responses_5xx_total", requests.get("responses_5xx") or 0, "API 5xx responses since start.")
    add("venturex_unhandled_errors_total", requests.get("unhandled_errors") or 0, "Unhandled API errors since start.")
    add("venturex_failed_logins_last_hour", auth.get("failed_logins_last_hour") or 0, "Failed sign-ins in the last hour.")
    add("venturex_failed_logins_last_24h", auth.get("failed_logins_last_24h") or 0, "Failed sign-ins in the last 24 hours.")
    add("venturex_scheduler_schedules_total", scheduler.get("schedules_total") or 0, "Report schedules in the database.")
    add("venturex_scheduler_schedules_failed", scheduler.get("schedules_failed") or 0, "Schedules whose last status is failed.")
    add("venturex_scheduler_runs_failed_24h", scheduler.get("runs_failed_last_24h") or 0, "Failed schedule runs in the last 24 hours.")
    add("venturex_backups_count", backups.get("backup_count") or 0, "Backup files kept in the backup folder.")
    latest = backups.get("latest_backup")
    latest_ts = 0.0
    if latest:
        created = _parse_dt(latest.get("created_at"))
        if created is not None:
            latest_ts = created.timestamp()
    add("venturex_backup_latest_timestamp_seconds", latest_ts, "Creation time of the newest backup.")
    restore = backups.get("last_restore") or {}
    restore_status = restore.get("status") or "none"
    lines.append("# HELP venturex_restore_last_status Last restore outcome as a one-hot series.")
    lines.append("# TYPE venturex_restore_last_status gauge")
    lines.append(
        f'venturex_restore_last_status{{status="{_escape_label(restore_status)}"}} 1'
    )
    add("venturex_disk_free_percent", disk.get("free_percent") or 0, "Free percentage on the reports volume.")
    add("venturex_db_pool_checkedout", database.get("pool_checkedout") or 0, "Checked-out database pool connections.")
    alerts = metrics.get("alerts", [])
    add("venturex_alerts_active", len(alerts), "Active operational alerts.")
    if alerts:
        lines.append("# HELP venturex_alert_active Active operational alert by code.")
        lines.append("# TYPE venturex_alert_active gauge")
        for alert in alerts:
            lines.append(
                f'venturex_alert_active{{code="{_escape_label(alert.get("code", "unknown"))}",severity="{_escape_label(alert.get("severity", "warning"))}"}} 1'
            )
    return "\n".join(lines) + "\n"
