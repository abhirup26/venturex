"""Verify PostgreSQL backup and restore against throwaway databases.

This script never touches the configured production database. It creates two
scratch databases on the same server, seeds one, makes a real ``pg_dump``
backup, restores it into the other and compares the data. It also checks the
legacy JSON dump restore path. All scratch databases are dropped at the end.

Run inside the backend container:

    docker compose exec backend python scripts/verify_pg_backup.py
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

from sqlalchemy.engine import URL, make_url

# Child processes start this file directly, so add the backend root to sys.path.
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


def _base_url() -> URL:
    url = make_url(os.environ["VENTUREX_DATABASE_URL"])
    if not url.drivername.startswith("postgresql"):
        raise SystemExit("VENTUREX_DATABASE_URL must point at PostgreSQL.")
    return url


def _with_db(url: URL, dbname: str) -> str:
    return URL.create(
        drivername=url.drivername,
        username=url.username,
        password=url.password,
        host=url.host,
        port=url.port,
        database=dbname,
    ).render_as_string(hide_password=False)


def _connect(url: URL, dbname: str):
    import psycopg2

    return psycopg2.connect(
        host=url.host,
        port=url.port or 5432,
        user=url.username,
        password=url.password,
        dbname=dbname,
    )


def _seed_database(url: URL) -> None:
    """Create the schema and two rows, using the app models."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.database.sa_models import AppSetting, Base, User

    engine = create_engine(url)
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            db.add(
                User(
                    username="backup_admin",
                    email="backup_admin@example.com",
                    password_hash="x",
                    password_salt="y",
                    role="super_admin",
                    is_active=1,
                    created_at="2026-01-01T00:00:00+00:00",
                )
            )
            db.add(AppSetting(key="marker", value="from-source-database", updated_at="2026-01-01T00:00:00+00:00"))
            db.commit()
    finally:
        engine.dispose()


def _read_marker(url: URL) -> dict:
    connection = _connect(url, url.database)
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM app_user WHERE username = 'backup_admin'")
            users = cursor.fetchone()[0]
            cursor.execute("SELECT value FROM app_setting WHERE key = 'marker'")
            row = cursor.fetchone()
        return {"backup_admin": users, "marker": row[0] if row else None}
    finally:
        connection.close()


def _child(phase: str, url: str, archive: str, safety: str = "") -> None:
    os.environ["VENTUREX_DATABASE_URL"] = url
    os.environ["VENTUREX_REPORTS_DIR"] = str(Path(archive).parent)
    from app.services import backup_service

    if phase == "backup":
        created = backup_service.create_pg_backup(Path(archive))
        print(json.dumps({"created": str(created)}))
    elif phase == "validate":
        tables = backup_service.validate_pg_dump_file(Path(archive))
        backup_service._validate_archive_in_scratch(Path(archive))
        print(json.dumps({"tables": tables}))
    elif phase == "restore":
        backup_service.restore_pg_dump_file(Path(archive), Path(safety))
        print(json.dumps({"restored": True}))
    elif phase == "json_backup":
        created = backup_service.create_pg_json_backup(Path(archive))
        print(json.dumps({"created": str(created)}))
    elif phase == "json_restore":
        backup_service.restore_pg_json_backup(Path(archive), Path(safety))
        print(json.dumps({"restored": True}))
    else:
        raise SystemExit(f"unknown phase {phase}")


def _init_db(url: str) -> None:
    os.environ["VENTUREX_DATABASE_URL"] = url
    _seed_database(make_url(url))
    print(json.dumps({"seeded": True}))


def _run_child(*args: str) -> dict:
    result = subprocess.run(
        [sys.executable, __file__, *args], capture_output=True, text=True, timeout=600
    )
    if result.returncode != 0:
        raise SystemExit(f"phase {args[0]} failed:\n{result.stdout}\n{result.stderr}")
    return json.loads(result.stdout.strip().splitlines()[-1])


def main() -> None:
    base = _base_url()
    suffix = secrets.token_hex(4)
    source_db = f"venturex_src_{suffix}"
    target_db = f"venturex_dst_{suffix}"
    json_db = f"venturex_json_{suffix}"
    work = Path(tempfile.mkdtemp(prefix="venturex-pg-verify-"))
    admin = _connect(base, base.database)
    admin.autocommit = True
    created = []
    try:
        with admin.cursor() as cursor:
            for name in (source_db, target_db, json_db):
                cursor.execute(f'CREATE DATABASE "{name}"')
                created.append(name)

        source_url = _with_db(base, source_db)
        target_url = _with_db(base, target_db)
        json_url = _with_db(base, json_db)

        _run_child("init", source_url)
        _run_child("init", target_url)
        _run_child("init", json_url)
        # Change the source marker so the restored value is distinguishable.
        source_conn = _connect(base, source_db)
        with source_conn, source_conn.cursor() as cursor:
            cursor.execute("UPDATE app_setting SET value = 'unique-source-value' WHERE key = 'marker'")
        source_conn.close()
        expected = _read_marker(make_url(source_url))
        assert expected["marker"] == "unique-source-value", expected

        # Change the target so we can see the restore replace it.
        target_conn = _connect(base, target_db)
        with target_conn, target_conn.cursor() as cursor:
            cursor.execute("UPDATE app_setting SET value = 'old-target-value' WHERE key = 'marker'")
        target_conn.close()

        dump = work / "verify.dump"
        backup_result = _run_child("backup", source_url, str(dump))
        assert Path(backup_result["created"]).exists()
        validate_result = _run_child("validate", source_url, str(dump))
        assert validate_result["tables"] >= 25, validate_result

        # A damaged archive must be refused before any restore.
        bad = work / "bad.dump"
        bad.write_bytes(dump.read_bytes()[:100])
        bad_check = subprocess.run(
            [sys.executable, __file__, "validate", source_url, str(bad)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert bad_check.returncode != 0, "a damaged archive must fail validation"

        safety = work / "safety.dump"
        _run_child("restore", target_url, str(dump), str(safety))
        restored = _read_marker(make_url(target_url))
        assert restored == expected, (restored, expected)
        assert Path(safety).exists() and Path(safety).stat().st_size > 0

        # Legacy JSON dump restore path.
        json_dump = work / "verify.json"
        _run_child("json_backup", source_url, str(json_dump))
        json_conn = _connect(base, json_db)
        with json_conn, json_conn.cursor() as cursor:
            cursor.execute("UPDATE app_setting SET value = 'old-json-target' WHERE key = 'marker'")
        json_conn.close()
        _run_child("json_restore", json_url, str(json_dump), str(work / "safety.json"))
        restored_json = _read_marker(make_url(json_url))
        assert restored_json == expected, (restored_json, expected)

        print(
            json.dumps(
                {
                    "pg_dump_backup": "ok",
                    "pg_restore_target": "ok",
                    "archive_validation": "ok",
                    "damaged_archive_rejected": "ok",
                    "legacy_json_restore": "ok",
                    "restored_marker": restored["marker"],
                    "tables_in_archive": validate_result["tables"],
                },
                indent=2,
            )
        )
    finally:
        admin.close()
        if created:
            cleanup = _connect(base, base.database)
            cleanup.autocommit = True
            with cleanup.cursor() as cursor:
                for name in created:
                    cursor.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
            cleanup.close()
        import shutil

        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] in {
        "init",
        "backup",
        "validate",
        "restore",
        "json_backup",
        "json_restore",
    }:
        phase = sys.argv[1]
        if phase == "init":
            _init_db(sys.argv[2])
        else:
            _child(phase, sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else "")
    else:
        main()
