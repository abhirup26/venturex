"""Maintenance mode, observability, scheduler loop and restore status."""

import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.errors import AppError
from app.services import backup_service, maintenance_service, scheduler_service
from app.services.maintenance_service import MaintenanceMode


def test_maintenance_blocks_api_and_reports_health(client: TestClient):
    mode = maintenance_service.maintenance
    with mode.enter("test restore"):
        blocked = client.get("/api/overview/kpis")
        assert blocked.status_code == 503
        assert blocked.json()["error"]["code"] == "maintenance_mode"
        assert blocked.headers.get("Retry-After") == "30"

        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "maintenance"
        assert health.json()["maintenance"] is True

        ready = client.get("/api/ready")
        assert ready.status_code == 503
        assert ready.json()["status"] == "not_ready"
        assert ready.json()["maintenance"] is True

    # Normal traffic returns after maintenance ends.
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/api/ready").status_code == 200
    assert client.get("/api/overview/kpis").status_code == 200


def test_maintenance_drains_in_flight_requests():
    mode = MaintenanceMode()
    assert mode.request_started() is True
    assert mode.request_started() is True  # the restore request itself
    finished = {}

    def finish_other_request():
        time.sleep(0.2)
        mode.request_finished()
        finished["at"] = time.monotonic()

    worker = threading.Thread(target=finish_other_request)
    started = time.monotonic()
    worker.start()
    with mode.enter("drain test", drain_timeout=5):
        assert mode.active is True
        assert mode.snapshot()["active_requests"] == 1
        assert time.monotonic() - started >= 0.2
    worker.join()
    assert finished
    assert mode.active is False
    mode.request_finished()


def test_maintenance_times_out_when_requests_do_not_finish():
    mode = MaintenanceMode()
    assert mode.request_started()
    assert mode.request_started()
    try:
        with mode.enter("busy test", drain_timeout=0.1):
            raise AssertionError("enter must fail while another request is active")
    except AppError as exc:
        assert exc.code == "database_busy"
        assert exc.status_code == 503
    assert mode.active is False
    # The failed attempt must not leave the gate closed.
    assert mode.request_started() is True


def test_maintenance_rejects_a_second_maintenance_operation():
    mode = MaintenanceMode()
    with mode.enter("first"):
        try:
            with mode.enter("second", drain_timeout=0.1):
                raise AssertionError("second maintenance must be rejected")
        except AppError as exc:
            assert exc.code == "maintenance_busy"
            assert exc.status_code == 503
        assert mode.active is True
    assert mode.active is False


def test_successful_restore_records_status_and_audit(client: TestClient, _ensure_test_admin):
    from tests.conftest import login_session

    headers = login_session(client, "admin", "test-admin-pass-123")
    backup = client.post("/api/admin/backup", headers=headers)
    assert backup.status_code == 200, backup.text
    backup_file = Path(backup.json()["data"]["backup_file"])
    restored = client.post(
        "/api/admin/restore?confirm=true",
        headers=headers,
        files={"file": (backup_file.name, backup_file.read_bytes(), "application/octet-stream")},
    )
    assert restored.status_code == 200, restored.text
    status = backup_service.read_restore_status()
    assert status is not None
    assert status["status"] == "success"
    assert status["backup"] == restored.json()["data"]["backup_file"]
    assert client.get("/api/health").json()["maintenance"] is False


def test_admin_system_metrics_endpoint(client: TestClient, _ensure_test_admin):
    from tests.conftest import login_session

    headers = login_session(client, "admin", "test-admin-pass-123")
    response = client.get("/api/admin/system/metrics", headers=headers)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["app"]["python"]
    assert data["app"]["uptime_seconds"] >= 0
    assert data["database"]["connected"] is True
    assert data["database"]["latency_ms"] >= 0
    assert data["maintenance"]["active"] is False
    assert data["requests"]["requests_total"] >= 1
    assert "failed_logins_last_24h" in data["auth"]
    assert "backup_count" in data["backups"]
    latest = data["backups"].get("latest_backup")
    if latest is not None:
        assert not str(latest.get("name", "")).startswith(".")
    assert data["backups"].get("last_restore", {}) is not None
    assert "schedules_total" in data["scheduler"]
    # No sensitive values are exposed.
    body = response.text
    assert settings.cookie_secret not in body
    assert "password" not in body.lower()


def test_application_logger_stays_active_after_startup_migrations(client: TestClient):
    import logging

    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.headers.get("X-Request-ID")
    assert logging.getLogger("app.main").disabled is False


def test_failed_login_is_counted_in_metrics(client: TestClient, _ensure_test_admin):
    from tests.conftest import login_session

    headers = login_session(client, "admin", "test-admin-pass-123")
    before = client.get("/api/admin/system/metrics", headers=headers).json()["data"]["auth"]
    bad = client.post("/api/auth/login", json={"username": "admin", "password": "wrong-password"})
    assert bad.status_code == 401
    after = client.get("/api/admin/system/metrics", headers=headers).json()["data"]["auth"]
    assert after["failed_logins_last_hour"] >= before["failed_logins_last_hour"] + 1
    assert after["recent_failed_logins"]
    assert "wrong-password" not in str(after)


def test_scheduler_runs_due_schedules_and_advances_next_run(client: TestClient, _ensure_test_admin):
    from sqlalchemy.orm import Session

    from sqlalchemy import delete

    from app.database.sa_models import ReportSchedule, ReportScheduleRun
    from app.database.session import engine

    with Session(engine) as db:
        row = ReportSchedule(
            name="phase13-due-schedule",
            frequency="daily",
            report_type="executive",
            enabled=1,
            next_run_at=(datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
            last_status="scheduled",
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        db.add(row)
        db.commit()
        schedule_id = row.id

    with Session(engine) as db:
        results = scheduler_service.run_due_schedules(db)
    matching = [item for item in results if item["id"] == schedule_id]
    assert matching, results

    with Session(engine) as db:
        updated = db.get(ReportSchedule, schedule_id)
        assert updated is not None
        assert updated.next_run_at is not None
        assert datetime.fromisoformat(updated.next_run_at) > datetime.now(timezone.utc)
        assert updated.last_run_at is not None
        assert updated.last_status in ("success",) or updated.last_status.startswith("failed")
        # Remove the history rows too: SQLite can reuse a deleted schedule id, and
        # orphaned runs would then attach themselves to a later schedule.
        db.execute(delete(ReportScheduleRun).where(ReportScheduleRun.schedule_id == schedule_id))
        db.delete(updated)
        db.commit()
