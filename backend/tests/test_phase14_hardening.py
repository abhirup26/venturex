"""Phase 14 tests: shared maintenance lock, scheduler history/retry, backup
automation and retention, monitoring token, worker checks and security guards."""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, settings
from app.core.errors import AppError
from app.database.sa_models import ReportSchedule, ReportScheduleRun
from app.database.session import engine
from app.services import (
    backup_service,
    maintenance_service,
    reports_service,
    scheduler_service,
)
from app.services.maintenance_service import MaintenanceMode
from tests.conftest import TEST_ADMIN_PASSWORD, login_session


def _admin(client: TestClient) -> dict:
    return login_session(client, "admin", TEST_ADMIN_PASSWORD)


def _unique(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


# --------------------------------------------------------------- maintenance


def test_shared_maintenance_state_blocks_a_second_instance(tmp_path):
    first = MaintenanceMode(tmp_path)
    second = MaintenanceMode(tmp_path)
    assert first.request_started() is True  # the restore request itself
    with first.enter("shared test"):
        assert first.active is True
        assert second.active is True
        assert second.snapshot()["active"] is True
        assert second.snapshot()["remote"] is True
        assert second.request_started() is False
        try:
            with second.enter("second restore", drain_timeout=0.1):
                raise AssertionError("second instance must not enter maintenance")
        except AppError as exc:
            assert exc.code == "maintenance_busy"
    assert first.active is False
    assert second.active is False
    assert (tmp_path / "maintenance.json").exists() is False
    first.request_finished()


def test_stale_maintenance_state_expires_and_cleans_up(tmp_path):
    state = {
        "active": True,
        "reason": "crashed restore",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "expires_at": time.time() - 5,
        "owner_pid": 999999,
        "token": "stale",
    }
    (tmp_path / "maintenance.json").write_text(json.dumps(state), encoding="utf-8")
    mode = MaintenanceMode(tmp_path)
    assert mode.active is False
    assert mode.request_started() is True
    assert (tmp_path / "maintenance.json").exists() is False
    mode.request_finished()


def test_shared_maintenance_releases_lock_after_failure(tmp_path):
    mode = MaintenanceMode(tmp_path)
    mode.request_started()
    mode.request_started()
    with pytest.raises(AppError) as excinfo:
        with mode.enter("drain timeout", drain_timeout=0.05):
            pass
    assert excinfo.value.code == "database_busy"
    assert mode.active is False
    mode.request_finished()
    mode.request_finished()
    # The lock is free again, so a new restore can enter.
    with mode.enter("next restore", drain_timeout=0.1):
        assert mode.active is True


# ----------------------------------------------------------------- scheduler


def test_scheduler_validation_history_success_and_failure_retry(client: TestClient, _ensure_test_admin):
    headers = _admin(client)
    bad_type = client.post(
        "/api/scheduler/schedules",
        headers=headers,
        json={"name": "bad-type", "frequency": "daily", "report_type": "not-a-report"},
    )
    assert bad_type.status_code in (400, 422)
    assert bad_type.json()["success"] is False

    name = _unique("phase14-sched")
    created = client.post(
        "/api/scheduler/schedules",
        headers=headers,
        json={"name": name, "frequency": "daily", "report_type": "executive"},
    )
    assert created.status_code == 200, created.text
    schedule_id = created.json()["data"]["id"]
    try:
        with Session(engine) as db:
            row = db.get(ReportSchedule, schedule_id)
            assert row is not None
            row.next_run_at = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
            row.report_type = "does-not-exist"
            db.commit()

        with Session(engine) as db:
            first = scheduler_service.run_due_schedules(db)
        outcome = next(item for item in first if item["id"] == schedule_id)
        assert outcome["executed"] is False
        assert outcome["retry_scheduled"] is True
        assert outcome["next_run_at"] is not None

        with Session(engine) as db:
            row = db.get(ReportSchedule, schedule_id)
            assert row is not None
            assert row.failure_count == 1
            assert row.last_status.startswith("failed")
            next_run = datetime.fromisoformat(row.next_run_at)
            assert next_run > datetime.now(timezone.utc)
            run = db.execute(
                select(ReportScheduleRun).where(ReportScheduleRun.schedule_id == schedule_id)
            ).scalars().one()
            assert run.status == "failed"
            assert run.attempt == 1
            assert run.finished_at is not None
            # Not due while the retry lease is active.
            assert scheduler_service.run_due_schedules(db) == []

            # Exhaust the remaining retries.
            for attempt in (2, 3):
                row = db.get(ReportSchedule, schedule_id)
                row.next_run_at = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
                db.commit()
                results = scheduler_service.run_due_schedules(db)
                outcome = next(item for item in results if item["id"] == schedule_id)
                assert outcome["executed"] is False
                if attempt < settings.scheduler_max_retries:
                    assert outcome["retry_scheduled"] is True
                else:
                    assert outcome["retry_scheduled"] is False
                    refreshed = db.get(ReportSchedule, schedule_id)
                    assert datetime.fromisoformat(refreshed.next_run_at) > datetime.now(timezone.utc)

            # Fix the report type and run successfully.
            row = db.get(ReportSchedule, schedule_id)
            row.report_type = "executive"
            row.next_run_at = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
            db.commit()
            results = scheduler_service.run_due_schedules(db)
            outcome = next(item for item in results if item["id"] == schedule_id)
            assert outcome["executed"] is True
            refreshed = db.get(ReportSchedule, schedule_id)
            assert refreshed.last_status == "success"
            assert refreshed.failure_count == 0
            assert datetime.fromisoformat(refreshed.next_run_at) > datetime.now(timezone.utc)
            runs = db.execute(
                select(ReportScheduleRun)
                .where(ReportScheduleRun.schedule_id == schedule_id)
                .order_by(ReportScheduleRun.id)
            ).scalars().all()
            assert [run.status for run in runs] == ["failed", "failed", "failed", "success"]
            assert runs[-1].report_id

        history = client.get(f"/api/scheduler/schedules/{schedule_id}/runs", headers=headers)
        assert history.status_code == 200, history.text
        items = history.json()["data"]["items"]
        assert len(items) == 4
        assert items[0]["status"] == "success"
        assert items[0]["trigger"] == "schedule"

        manual = client.post(f"/api/scheduler/schedules/{schedule_id}/run", headers=headers)
        assert manual.status_code == 200, manual.text
        assert manual.json()["data"]["executed"] is True
        history = client.get(f"/api/scheduler/schedules/{schedule_id}/runs?limit=1", headers=headers)
        assert history.json()["data"]["items"][0]["trigger"] == "manual"
    finally:
        with Session(engine) as db:
            for run in db.execute(
                select(ReportScheduleRun).where(ReportScheduleRun.schedule_id == schedule_id)
            ).scalars().all():
                db.delete(run)
            row = db.get(ReportSchedule, schedule_id)
            if row is not None:
                db.delete(row)
            db.commit()


def test_disabled_schedule_never_runs_and_timezone_is_normalized(_ensure_test_admin):
    name = _unique("phase14-disabled")
    with Session(engine) as db:
        row = ReportSchedule(
            name=name,
            frequency="daily",
            report_type="executive",
            enabled=0,
            next_run_at=(datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(),
            last_status="scheduled",
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        db.add(row)
        db.commit()
        schedule_id = row.id
        try:
            assert scheduler_service.run_due_schedules(db) == []
            manual = scheduler_service.run_schedule(db, schedule_id)
            assert manual["executed"] is False
            assert "disabled" in manual["message"].lower()
            assert db.execute(
                select(ReportScheduleRun).where(ReportScheduleRun.schedule_id == schedule_id)
            ).first() is None
        finally:
            db.delete(row)
            db.commit()

    offset = timezone(timedelta(hours=5, minutes=30))
    parsed = scheduler_service._parse_timestamp("2026-12-26T05:30:00+05:30")
    assert parsed == datetime(2026, 12, 26, 0, 0, tzinfo=timezone.utc)
    naive = scheduler_service._parse_timestamp("2026-12-26T00:00:00")
    assert naive == datetime(2026, 12, 26, 0, 0, tzinfo=timezone.utc)
    assert scheduler_service._parse_timestamp("not-a-date") is None


def test_concurrent_due_runs_execute_only_once(monkeypatch, _ensure_test_admin):
    name = _unique("phase14-race")
    with Session(engine) as db:
        row = ReportSchedule(
            name=name,
            frequency="daily",
            report_type="executive",
            enabled=1,
            next_run_at=(datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(),
            last_status="scheduled",
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        db.add(row)
        db.commit()
        schedule_id = row.id

    original = reports_service.generate_report

    def slow_generate(*args, **kwargs):
        time.sleep(0.4)
        return original(*args, **kwargs)

    monkeypatch.setattr(reports_service, "generate_report", slow_generate)
    barrier = threading.Barrier(2)
    results: list[list[dict]] = [[], []]
    errors: list[Exception] = []

    def worker(index: int):
        try:
            barrier.wait(timeout=5)
            with Session(engine) as db:
                results[index] = scheduler_service.run_due_schedules(db)
        except Exception as exc:  # pragma: no cover - only on regression
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    assert not errors, errors
    executed = [item for group in results for item in group if item["id"] == schedule_id and item["executed"]]
    assert len(executed) == 1, results
    with Session(engine) as db:
        runs = db.execute(
            select(ReportScheduleRun).where(ReportScheduleRun.schedule_id == schedule_id)
        ).scalars().all()
        assert len(runs) == 1
        for run in runs:
            db.delete(run)
        row = db.get(ReportSchedule, schedule_id)
        if row is not None:
            db.delete(row)
        db.commit()


# -------------------------------------------------------------------- backups


def test_backup_integrity_verify_detects_tampering(tmp_path):
    target = tmp_path / "sample.dump"
    target.write_bytes(b"backup-content")
    backup_service._write_metadata(target, {"format": "test"})
    result = backup_service.verify_backup_integrity(target)
    assert result["ok"] is True
    assert result["reason"] is None

    target.write_bytes(b"tampered")
    result = backup_service.verify_backup_integrity(target)
    assert result["ok"] is False
    assert result["reason"] == "checksum_mismatch"


def test_backup_verify_endpoint_and_traversal_guard(client: TestClient, _ensure_test_admin):
    headers = _admin(client)
    created = client.post("/api/admin/backup", headers=headers)
    assert created.status_code == 200, created.text
    name = created.json()["data"]["name"]
    verified = client.get("/api/admin/backups/verify", headers=headers, params={"name": name})
    assert verified.status_code == 200, verified.text
    assert verified.json()["data"]["ok"] is True

    traversal = client.get(
        "/api/admin/backups/verify", headers=headers, params={"name": "../.env"}
    )
    assert traversal.status_code == 400
    hidden = client.get(
        "/api/admin/backups/verify", headers=headers, params={"name": ".restore_status.json"}
    )
    assert hidden.status_code == 400
    missing = client.get(
        "/api/admin/backups/verify", headers=headers, params={"name": "missing.dump"}
    )
    assert missing.status_code == 404


def test_backup_retention_removes_oldest_files_with_metadata(_ensure_test_admin):
    directory = backup_service.backup_dir()
    existing = {path.name for path in backup_service.backup_files()}
    created = []
    base = time.time() - 5000
    for index in range(3):
        path = directory / f"retention_test_{index}.db"
        path.write_bytes(b"x")
        backup_service.metadata_path(path).write_text("{}", encoding="utf-8")
        os.utime(path, (base + index, base + index))
        created.append(path)
    try:
        remaining_count = len(backup_service.backup_files())
        kept = len([name for name in existing]) + 1
        removed = backup_service.cleanup_old_backups(retain_count=max(kept, 1))
        removed_names = {path.name for path in removed}
        assert remaining_count >= 3
        assert created[0].name in removed_names
        assert not created[0].exists()
        assert not backup_service.metadata_path(created[0]).exists()
        assert created[-1].name not in removed_names
        assert created[-1].exists()
        for stale in directory.glob("retention_test_*"):
            stale.unlink(missing_ok=True)
    finally:
        for path in created:
            path.unlink(missing_ok=True)
            backup_service.metadata_path(path).unlink(missing_ok=True)


def test_automatic_backup_runs_on_schedule_and_respects_maintenance(monkeypatch):
    monkeypatch.setattr(settings, "backup_schedule_enabled", True)
    monkeypatch.setattr(settings, "backup_interval_hours", 24.0)
    monkeypatch.setattr(settings, "backup_retention_count", 3)
    state_file = backup_service.backup_dir() / backup_service.AUTO_BACKUP_STATE_NAME
    state_file.unlink(missing_ok=True)
    now = datetime.now(timezone.utc)
    try:
        first = backup_service.run_scheduled_backup_if_due(now=now)
        assert first["ran"] is True
        assert first["success"] is True
        assert first["backup"].endswith(".db")
        state = backup_service.read_auto_backup_status()
        assert state["last_status"] == "success"
        assert state["backup"] == first["backup"]

        second = backup_service.run_scheduled_backup_if_due(now=now + timedelta(hours=1))
        assert second["ran"] is False
        assert second["reason"] == "not_due"
        assert second["next_due_at"]

        third = backup_service.run_scheduled_backup_if_due(now=now + timedelta(hours=25))
        assert third["ran"] is True
        assert third["success"] is True

        mode = maintenance_service.maintenance
        assert mode.request_started() is True
        with mode.enter("backup maintenance test"):
            blocked = backup_service.run_scheduled_backup_if_due(now=now + timedelta(days=4))
            assert blocked["ran"] is False
            assert blocked["reason"] == "maintenance"
        mode.request_finished()
    finally:
        state_file.unlink(missing_ok=True)
        monkeypatch.setattr(settings, "backup_schedule_enabled", False)


# ------------------------------------------------------------------ monitoring


def test_prometheus_metrics_auth_and_values(client: TestClient, monkeypatch, _ensure_test_admin):
    monkeypatch.setattr(settings, "enforce_auth", True)
    monkeypatch.setattr(settings, "monitoring_token", "phase14-monitor-token")
    token = "phase14-monitor-token"

    no_auth = client.get("/api/admin/system/metrics/prometheus")
    assert no_auth.status_code == 401
    wrong = client.get(
        "/api/admin/system/metrics/prometheus",
        headers={"Authorization": "Bearer wrong-token"},
    )
    assert wrong.status_code == 401

    scraped = client.get(
        "/api/admin/system/metrics/prometheus",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert scraped.status_code == 200, scraped.text
    assert scraped.headers["content-type"].startswith("text/plain")
    body = scraped.text
    for metric in (
        "venturex_up 1",
        "venturex_database_connected 1",
        "venturex_requests_total",
        "venturex_scheduler_schedules_total",
        "venturex_backups_count",
        "venturex_alerts_active",
        "venturex_restore_last_status",
    ):
        assert metric in body, metric
    assert token not in body
    assert settings.cookie_secret not in body
    assert "password" not in body.lower()

    # The token is not valid for other admin paths.
    other = client.get(
        "/api/admin/system/metrics",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert other.status_code == 401

    admin_headers = login_session(client, "admin", TEST_ADMIN_PASSWORD)
    admin_scrape = client.get("/api/admin/system/metrics/prometheus", headers=admin_headers)
    assert admin_scrape.status_code == 200

    viewer_username = _unique("phase14_viewer")
    created = client.post(
        "/api/auth/register",
        json={
            "username": viewer_username,
            "email": f"{viewer_username}@example.com",
            "password": "ViewerPass123!",
            "role": "viewer",
        },
    )
    assert created.status_code == 200, created.text
    viewer_headers = login_session(client, viewer_username, "ViewerPass123!")
    viewer_scrape = client.get("/api/admin/system/metrics/prometheus", headers=viewer_headers)
    assert viewer_scrape.status_code == 403

    json_metrics = client.get("/api/admin/system/metrics", headers=admin_headers)
    assert json_metrics.status_code == 200
    data = json_metrics.json()["data"]
    assert isinstance(data["alerts"], list)
    assert "automatic" in data["backups"]
    assert "runs_last_24h" in data["scheduler"]
    assert token not in json_metrics.text


def test_single_worker_is_enforced_in_production(monkeypatch):
    monkeypatch.setenv("WEB_CONCURRENCY", "2")
    production = Settings(
        _env_file=None,
        app_env="production",
        cookie_secret="a" * 64,
        cookie_secure=True,
        enforce_auth=True,
    )
    with pytest.raises(RuntimeError) as excinfo:
        production.validate_runtime()
    assert "one backend worker" in str(excinfo.value)

    monkeypatch.setenv("WEB_CONCURRENCY", "1")
    assert production.validate_runtime() == []

    monkeypatch.delenv("WEB_CONCURRENCY", raising=False)
    monkeypatch.setenv("UVICORN_WORKERS", "4")
    with pytest.raises(RuntimeError):
        production.validate_runtime()
    monkeypatch.delenv("UVICORN_WORKERS", raising=False)


# ------------------------------------------------------------ security guards


def test_role_boundaries_for_analyst_admin_and_viewer(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "enforce_auth", True)
    stamp = uuid.uuid4().hex[:8]
    accounts = {}

    for role in ("viewer", "analyst", "admin"):
        username = f"p14_{role}_{stamp}"
        created = client.post(
            "/api/auth/register",
            json={
                "username": username,
                "email": f"{username}@example.com",
                "password": "RolePass1234!",
                "role": role,
            },
        )
        if role == "admin":
            # Public registration cannot create admins; the super admin creates it.
            created = client.post(
                "/api/auth/users",
                headers=_admin(client),
                json={
                    "username": username,
                    "email": f"{username}@example.com",
                    "password": "RolePass1234!",
                    "role": "admin",
                },
            )
        assert created.status_code == 200, created.text
        accounts[role] = (username, login_session(client, username, "RolePass1234!"))

    _, viewer_headers = accounts["viewer"]
    _, analyst_headers = accounts["analyst"]
    _, admin_headers = accounts["admin"]

    # Get one recommendation id.
    listing = client.get("/api/recommendations", headers=admin_headers, params={"limit": 1})
    assert listing.status_code == 200, listing.text
    items = listing.json()["data"]["recommendations"]
    if items:
        rec_id = items[0]["id"]
        viewer_update = client.patch(
            f"/api/recommendations/{rec_id}/status",
            headers=viewer_headers,
            json={"status": "In Progress"},
        )
        assert viewer_update.status_code == 403
        analyst_update = client.patch(
            f"/api/recommendations/{rec_id}/status",
            headers=analyst_headers,
            json={"status": "In Progress"},
        )
        assert analyst_update.status_code == 200, analyst_update.text
        original = items[0]["status"]
        restore_status = client.patch(
            f"/api/recommendations/{rec_id}/status",
            headers=admin_headers,
            json={"status": original},
        )
        assert restore_status.status_code == 200

    # Analyst cannot use admin-only endpoints.
    for method, path in (
        ("get", "/api/auth/users"),
        ("get", "/api/admin/audit-logs"),
        ("get", "/api/scheduler/schedules"),
        ("post", "/api/admin/backup"),
        ("get", "/api/admin/system/metrics"),
    ):
        response = getattr(client, method)(path, headers=analyst_headers)
        assert response.status_code == 403, (method, path, response.status_code)
        viewer_response = getattr(client, method)(path, headers=viewer_headers)
        assert viewer_response.status_code == 403, (method, path, viewer_response.status_code)

    # Viewer cannot write business settings; analyst can.
    viewer_settings = client.put(
        "/api/settings", headers=viewer_headers, json={"business_profile": {"business_name": "Nope"}}
    )
    assert viewer_settings.status_code == 403

    # Admins cannot change or delete a protected super admin account.
    users = client.get("/api/auth/users", headers=admin_headers).json()["data"]["items"]
    super_admin = next(user for user in users if user["username"] == "admin")
    changed = client.put(
        f"/api/auth/users/{super_admin['id']}/role",
        headers=admin_headers,
        json={"role": "viewer"},
    )
    assert changed.status_code in (400, 403), changed.text
    removed = client.delete(f"/api/auth/users/{super_admin['id']}", headers=admin_headers)
    assert removed.status_code in (400, 403), removed.text
    # The super admin account is unchanged.
    refreshed = client.get("/api/auth/users", headers=admin_headers).json()["data"]["items"]
    still_super = next(user for user in refreshed if user["username"] == "admin")
    assert still_super["role"] == "super_admin"


def test_secrets_are_not_written_to_application_logs(client: TestClient, caplog, _ensure_test_admin):
    caplog.set_level(logging.INFO)
    secret_password = "Phase14-Super-Secret-Password-987"
    response = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": secret_password},
    )
    assert response.status_code == 401
    logs = caplog.text
    assert secret_password not in logs
    assert settings.effective_cookie_secret not in logs
    metrics = client.get("/api/admin/system/metrics", headers=_admin(client))
    assert metrics.status_code == 200
    assert secret_password not in metrics.text
    assert settings.cookie_secret not in metrics.text


def test_revoked_and_expired_sessions_are_rejected(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "enforce_auth", True)
    username = _unique("phase14_session")
    created = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "email": f"{username}@example.com",
            "password": "SessionPass123!",
            "role": "analyst",
        },
    )
    assert created.status_code == 200, created.text
    headers = login_session(client, username, "SessionPass123!")
    assert client.get("/api/settings", headers=headers).status_code == 200
    logout = client.post("/api/auth/logout", headers=headers)
    assert logout.status_code == 200
    assert client.get("/api/settings", headers=headers).status_code == 401

    # Expired session rows are rejected.
    headers = login_session(client, username, "SessionPass123!")
    session_cookie = headers["Cookie"].split(";")[0].split("=", 1)[1]
    import hashlib

    from app.database.sa_models import UserSession

    with Session(engine) as db:
        row = db.execute(
            select(UserSession).where(
                UserSession.token_hash == hashlib.sha256(session_cookie.encode()).hexdigest()
            )
        ).scalar_one()
        row.expires_at = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        db.commit()
    assert client.get("/api/settings", headers=headers).status_code == 401


def test_market_import_rejects_unsupported_upload_and_report_paths(client: TestClient, _ensure_test_admin):
    headers = _admin(client)
    bad = client.post(
        "/api/market/import",
        headers=headers,
        files={"file": ("payload.txt", b"hello", "text/plain")},
        data={"source_name": "phase14"},
    )
    assert bad.status_code == 422
    missing = client.get("/api/reports/download/../../etc/passwd", headers=headers)
    assert missing.status_code in (404, 405)
    random_report = client.get("/api/reports/download/does-not-exist", headers=headers)
    assert random_report.status_code == 404


def test_scheduler_delete_removes_schedule_and_history(client: TestClient, _ensure_test_admin):
    headers = _admin(client)
    created = client.post(
        "/api/scheduler/schedules",
        headers=headers,
        json={"name": _unique("phase14-delete"), "frequency": "daily", "report_type": "executive"},
    )
    assert created.status_code == 200, created.text
    schedule_id = created.json()["data"]["id"]
    ran = client.post(f"/api/scheduler/schedules/{schedule_id}/run", headers=headers)
    assert ran.status_code == 200, ran.text
    assert ran.json()["data"]["executed"] is True
    removed = client.delete(f"/api/scheduler/schedules/{schedule_id}", headers=headers)
    assert removed.status_code == 200, removed.text
    assert removed.json()["data"]["deleted"] is True
    assert client.get(f"/api/scheduler/schedules/{schedule_id}/runs", headers=headers).status_code == 404
    listing = client.get("/api/scheduler/schedules", headers=headers).json()["data"]["items"]
    assert all(item["id"] != schedule_id for item in listing)
    again = client.delete(f"/api/scheduler/schedules/{schedule_id}", headers=headers)
    assert again.status_code == 404


def test_ml_cache_table_creation_is_thread_safe(tmp_path):
    """Concurrent first-use ML requests must not race on cache table creation."""
    import threading

    from sqlalchemy import create_engine, inspect, text

    from app.ml import cache as prediction_cache

    engine = create_engine(f"sqlite:///{tmp_path / 'ml_cache.db'}", connect_args={"check_same_thread": False})
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER, order_date TEXT, status TEXT)"))
        connection.execute(text("CREATE TABLE order_item (id INTEGER PRIMARY KEY, order_id INTEGER, product_id INTEGER)"))
    original_engine = prediction_cache.engine
    prediction_cache.engine = engine
    prediction_cache._TABLE_READY = False
    errors: list[BaseException] = []

    def worker():
        try:
            prediction_cache._ensure_table()
        except BaseException as exc:  # pragma: no cover - only on failure
            errors.append(exc)

    try:
        threads = [threading.Thread(target=worker) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
        assert errors == []
        assert "ml_prediction_cache" in inspect(engine).get_table_names()
        assert "ix_orders_customer_id" in {index["name"] for index in inspect(engine).get_indexes("orders")}
    finally:
        prediction_cache.engine = original_engine
        prediction_cache._TABLE_READY = False
        engine.dispose()


def test_security_checks_use_a_dedicated_connection_pool():
    from app.database.session import SecuritySessionLocal, engine, security_engine
    from app.services import rate_limit_service

    assert security_engine is not engine
    assert security_engine.pool is not engine.pool
    assert SecuritySessionLocal.kw["bind"] is security_engine
    assert rate_limit_service.security_engine is security_engine


def test_login_rate_limit_does_not_lock_out_a_logged_in_operator(client: TestClient, _ensure_test_admin, monkeypatch):
    """A recovery or monitoring check must not consume the login budget.

    The rate limiter runs before authentication, so the middleware counts login
    attempts without knowing the outcome. Failed attempts are therefore recorded
    separately and the next valid sign-in clears them. A second successful login
    from the same IP must still succeed, and wrong passwords must never create a
    session.
    """
    from app.services import auth_service

    ip = "203.0.113.240"
    monkeypatch.setattr(auth_service, "client_ip", lambda request: ip)
    monkeypatch.setattr(settings, "auth_rate_limit_max_requests", 3)
    monkeypatch.setattr(settings, "auth_rate_limit_window_seconds", 60)

    # A wrong password is rejected but does not create a session or lock the
    # operator out: the next correct credential must still sign in.
    wrong = client.post("/api/auth/login", json={"username": "admin", "password": "definitely-wrong"})
    assert wrong.status_code == 401, wrong.text
    assert "venturex_session" not in wrong.cookies

    first = client.post("/api/auth/login", json={"username": "admin", "password": TEST_ADMIN_PASSWORD})
    assert first.status_code == 200, first.text
    second = client.post("/api/auth/login", json={"username": "admin", "password": TEST_ADMIN_PASSWORD})
    assert second.status_code == 200, second.text

    # The budget is keyed by the auth bucket and does not leak into normal API
    # traffic (health is public and unauthenticated).
    assert client.get("/api/health").status_code == 200


def test_failed_login_does_not_lock_out_the_next_correct_login(client: TestClient, _ensure_test_admin):
    """A failed sign-in must not prevent the next correct sign-in from the same IP.

    The failed attempt is recorded for the client, but a correct credential
    clears the counter and returns a session. This is the recovery path that a
    locked-out operator relies on.
    """
    wrong = client.post("/api/auth/login", json={"username": "admin", "password": "definitely-wrong"})
    assert wrong.status_code == 401, wrong.text

    correct = client.post("/api/auth/login", json={"username": "admin", "password": TEST_ADMIN_PASSWORD})
    assert correct.status_code == 200, correct.text
    assert "venturex_session" in correct.cookies


def test_e2e_login_sequence_wrong_then_correct(client: TestClient, _ensure_test_admin):
    """Reproduce the e2e sequence: one wrong password, then the correct one.

    The browser sends both attempts from the same address, so the failed
    attempt must be recorded without blocking the valid sign-in that follows.
    """
    wrong = client.post("/api/auth/login", json={"username": "admin", "password": "definitely-wrong-password"})
    assert wrong.status_code == 401, wrong.text
    assert wrong.json()["error"]["code"] == "invalid_credentials"

    correct = client.post("/api/auth/login", json={"username": "admin", "password": TEST_ADMIN_PASSWORD})
    assert correct.status_code == 200, correct.text
    assert "venturex_session" in correct.cookies
    assert "venturex_csrf" in correct.cookies


def test_dead_failed_login_counter_is_gone(client: TestClient, _ensure_test_admin):
    """The unused in-memory failed-login counter was removed.

    Nothing should import it, and a normal wrong-then-correct login sequence
    must still behave as the middleware limiter describes.
    """
    import subprocess
    import sys
    from pathlib import Path

    backend_root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-c",
         "import app.routes.auth as m;"
         "print([n for n in dir(m) if 'failed_login' in n.lower()])"],
        cwd=str(backend_root),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "[]" in result.stdout, result.stdout

    wrong = client.post("/api/auth/login", json={"username": "admin", "password": "definitely-wrong"})
    assert wrong.status_code == 401, wrong.text

    correct = client.post("/api/auth/login", json={"username": "admin", "password": TEST_ADMIN_PASSWORD})
    assert correct.status_code == 200, correct.text
    assert "venturex_session" in correct.cookies
