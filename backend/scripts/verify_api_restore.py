"""End-to-end PostgreSQL restore test through the real admin restore API.

Run this ONLY against a disposable stack (separate Docker Compose project and
database). It creates a backup, changes data, restores the backup through
``POST /api/admin/restore``, then checks schemas, indexes, constraints and row
counts directly in PostgreSQL.

Example (inside the disposable backend container):

    VENTUREX_RESTORE_TEST_CONFIRM=1 python scripts/verify_api_restore.py \
        --base-url http://127.0.0.1:8000

Credentials come from VENTUREX_BOOTSTRAP_ADMIN_USERNAME and
VENTUREX_BOOTSTRAP_ADMIN_PASSWORD (or VX_ADMIN_USERNAME / VX_ADMIN_PASSWORD).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List

import httpx
import psycopg2

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings  # noqa: E402

# These tables change continuously because of the test itself.
VOLATILE_TABLES = {"audit_log", "rate_limit_event", "user_session"}


def fail(message: str) -> None:
    print(json.dumps({"ok": False, "error": message}, indent=2))
    raise SystemExit(1)


def connect_db():
    return psycopg2.connect(settings.database_url)


def snapshot() -> Dict[str, Any]:
    with connect_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'public' AND table_type = 'BASE TABLE' ORDER BY table_name"
            )
            tables = [row[0] for row in cur.fetchall()]
            counts = {}
            for table in tables:
                if table in VOLATILE_TABLES:
                    continue
                cur.execute(f'SELECT COUNT(*) FROM "{table}"')
                counts[table] = int(cur.fetchone()[0])
            cur.execute(
                "SELECT indexname FROM pg_indexes WHERE schemaname = 'public' ORDER BY indexname"
            )
            indexes = [row[0] for row in cur.fetchall()]
            cur.execute(
                "SELECT conname, contype FROM pg_constraint "
                "WHERE connamespace = 'public'::regnamespace ORDER BY conname"
            )
            constraints = sorted(f"{row[0]}:{row[1]}" for row in cur.fetchall())
            cur.execute(
                "SELECT COUNT(*) FROM app_user WHERE role = 'super_admin' AND is_active = 1"
            )
            admins = int(cur.fetchone()[0])
            cur.execute(
                "SELECT COUNT(*) FROM information_schema.sequences WHERE sequence_schema = 'public'"
            )
            sequences = int(cur.fetchone()[0])
    return {
        "tables": tables,
        "row_counts": counts,
        "indexes": indexes,
        "constraints": constraints,
        "active_super_admins": admins,
        "sequences": sequences,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--username", default=os.environ.get("VX_ADMIN_USERNAME") or os.environ.get("VENTUREX_BOOTSTRAP_ADMIN_USERNAME", ""))
    parser.add_argument("--password", default=os.environ.get("VX_ADMIN_PASSWORD") or os.environ.get("VENTUREX_BOOTSTRAP_ADMIN_PASSWORD", ""))
    args = parser.parse_args()

    if os.environ.get("VENTUREX_RESTORE_TEST_CONFIRM") != "1":
        fail("Set VENTUREX_RESTORE_TEST_CONFIRM=1 and use a disposable database only.")
    if not settings.database_url.startswith(("postgresql", "postgres://")):
        fail("This script needs the PostgreSQL database URL (VENTUREX_DATABASE_URL).")
    if not args.username or not args.password:
        fail("Admin credentials are missing.")

    base = args.base_url.rstrip("/")
    report: Dict[str, Any] = {"steps": []}

    with httpx.Client(base_url=base, timeout=120.0) as client:
        login = client.post(
            "/api/auth/login",
            json={"username": args.username, "password": args.password},
        )
        if login.status_code != 200:
            fail(f"Login failed: {login.status_code} {login.text[:300]}")
        csrf = client.cookies.get(settings.csrf_cookie_name) or ""
        headers = {"X-CSRF-Token": csrf}
        report["steps"].append("login")

        health = client.get("/api/health")
        if health.status_code != 200 or health.json().get("status") != "ok":
            fail(f"Health check failed: {health.status_code} {health.text[:300]}")
        report["steps"].append("health_ok")

        # Create a native backup.
        created = client.post("/api/admin/backup?format=dump", headers=headers)
        if created.status_code != 200:
            fail(f"Backup failed: {created.status_code} {created.text[:300]}")
        backup = created.json()["data"]
        backup_path = Path(backup["backup_file"])
        if not backup_path.exists() or backup_path.suffix != ".dump":
            fail(f"Backup file missing or wrong format: {backup_path}")
        metadata = backup.get("metadata") or {}
        if metadata.get("format") != "venturex-pg-dump" or not metadata.get("sha256"):
            fail(f"Backup metadata is incomplete: {metadata}")
        report["backup"] = {
            "name": backup["name"],
            "size_bytes": backup["size_bytes"],
            "tables": metadata.get("tables"),
            "sha256": metadata.get("sha256", "")[:16] + "…",
        }
        report["steps"].append("backup_created")

        baseline = snapshot()
        report["baseline"] = {
            "tables": len(baseline["tables"]),
            "core_rows": sum(baseline["row_counts"].values()),
            "indexes": len(baseline["indexes"]),
            "constraints": len(baseline["constraints"]),
            "active_super_admins": baseline["active_super_admins"],
        }

        # Mutate data through the API, so the restore has something to undo.
        stamp = int(time.time())
        marker = f"restore_marker_{stamp}"
        user = client.post(
            "/api/auth/users",
            headers=headers,
            json={
                "username": marker,
                "email": f"{marker}@example.com",
                "password": "MarkerPass123!",
                "role": "viewer",
            },
        )
        if user.status_code != 200:
            fail(f"Could not create marker user: {user.status_code} {user.text[:300]}")
        mutated = snapshot()
        if mutated["row_counts"].get("app_user") != baseline["row_counts"].get("app_user", 0) + 1:
            fail("Marker user was not recorded before restore.")
        report["steps"].append("mutation_applied")

        # Poll for maintenance mode while the restore request runs.
        observed: List[Dict[str, Any]] = []
        stop = threading.Event()

        def poll():
            with httpx.Client(base_url=base, timeout=5.0) as probe:
                while not stop.is_set():
                    try:
                        r = probe.get("/api/overview/kpis")
                        observed.append({"status": r.status_code,
                                         "code": (r.json().get("error") or {}).get("code") if r.headers.get("content-type", "").startswith("application/json") else None})
                    except Exception:
                        pass
                    time.sleep(0.02)

        poller = threading.Thread(target=poll, daemon=True)
        poller.start()
        try:
            restored = client.post(
                "/api/admin/restore?confirm=true",
                headers=headers,
                files={"file": (backup_path.name, backup_path.read_bytes(), "application/octet-stream")},
            )
        finally:
            stop.set()
            poller.join(timeout=5)
        if restored.status_code != 200:
            fail(f"Restore API failed: {restored.status_code} {restored.text[:500]}")
        data = restored.json()["data"]
        if not data.get("restored") or not Path(data["safety_backup"]).exists():
            fail(f"Restore response is incomplete: {data}")
        maintenance_blocks = sum(1 for item in observed if item["status"] == 503 and item["code"] == "maintenance_mode")
        report["maintenance"] = {
            "polls": len(observed),
            "blocked_503": maintenance_blocks,
            "observed": maintenance_blocks > 0,
        }
        report["steps"].append("restore_api_ok")

        after = snapshot()
        report["after"] = {
            "tables": len(after["tables"]),
            "core_rows": sum(after["row_counts"].values()),
            "indexes": len(after["indexes"]),
            "constraints": len(after["constraints"]),
            "active_super_admins": after["active_super_admins"],
        }

        problems: List[str] = []
        if after["tables"] != baseline["tables"]:
            problems.append("table list changed")
        if after["row_counts"] != baseline["row_counts"]:
            diffs = {
                key: (baseline["row_counts"].get(key), after["row_counts"].get(key))
                for key in set(baseline["row_counts"]) | set(after["row_counts"])
                if baseline["row_counts"].get(key) != after["row_counts"].get(key)
            }
            problems.append(f"row counts changed: {diffs}")
        if after["indexes"] != baseline["indexes"]:
            problems.append("index list changed")
        if after["constraints"] != baseline["constraints"]:
            problems.append("constraint list changed")
        if after["sequences"] != baseline["sequences"]:
            problems.append("sequence count changed")
        if after["active_super_admins"] != baseline["active_super_admins"] or after["active_super_admins"] < 1:
            problems.append("active super admin count changed")

        with connect_db() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM app_user WHERE username = %s", (marker,))
                marker_left = int(cur.fetchone()[0])
        if marker_left:
            problems.append("marker user still exists after restore")
        if problems:
            report["problems"] = problems
            fail_report(report)

        # The restored database must serve normal requests and list the backup.
        kpi = client.get("/api/overview/kpis")
        if kpi.status_code != 200:
            fail(f"API unhealthy after restore: {kpi.status_code} {kpi.text[:300]}")
        backups = client.get("/api/admin/backups")
        names = [item["name"] for item in (backups.json().get("data") or {}).get("items", [])]
        if backup["name"] not in names:
            fail("Created backup is not listed after restore.")
        metrics = client.get("/api/admin/system/metrics")
        last_restore = ((metrics.json().get("data") or {}).get("backups") or {}).get("last_restore")
        if not last_restore or last_restore.get("status") != "success":
            fail(f"Restore status was not recorded: {last_restore}")
        report["steps"].append("verification_ok")
        report["ok"] = True
        print(json.dumps(report, indent=2))


def fail_report(report: Dict[str, Any]) -> None:
    report["ok"] = False
    print(json.dumps(report, indent=2))
    raise SystemExit(1)


if __name__ == "__main__":
    main()
