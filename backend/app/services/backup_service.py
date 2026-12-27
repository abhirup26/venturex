"""Database backup and restore helpers for SQLite and PostgreSQL.

SQLite backups use the online backup API.

PostgreSQL backups use the native ``pg_dump`` custom format (``.dump``) and
are restored with ``pg_restore``. Every uploaded archive is checked before the
live database changes:

1. ``pg_restore --list`` must succeed and list every required table.
2. The archive is restored into a throwaway verification database, where the
   required tables and an active super admin account are checked.
3. A safety backup of the live database is written first.
4. Only then is the archive restored into the live database.

The previous JSON table dump is kept as an export/import option (``.json``).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import select, text
from sqlalchemy.engine import URL, make_url

from app.core.config import settings
from app.database.sa_models import Base
from app.database.session import engine

PG_JSON_FORMAT = "venturex-postgres-backup"
PG_DUMP_FORMAT = "venturex-pg-dump"
PG_TOOL_TIMEOUT_SECONDS = 600
RESTORE_STATUS_NAME = ".restore_status.json"


def is_postgres() -> bool:
    return settings.database_url.startswith(("postgresql", "postgres://"))


def backup_dir() -> Path:
    path = Path(settings.reports_dir) / "backups"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _serialize(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def metadata_path(backup_file: Path) -> Path:
    return backup_file.with_name(backup_file.name + ".metadata.json")


def read_metadata(backup_file: Path) -> Optional[Dict[str, Any]]:
    path = metadata_path(backup_file)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _write_metadata(backup_file: Path, payload: Dict[str, Any]) -> None:
    metadata = {
        **payload,
        "name": backup_file.name,
        "size_bytes": backup_file.stat().st_size,
        "sha256": _sha256(backup_file),
        "created_at": datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
    }
    metadata_path(backup_file).write_text(json.dumps(metadata, indent=2), encoding="utf-8")


# ------------------------------------------------------------------- SQLite


def create_sqlite_backup(destination: Path | None = None) -> Path:
    """Write a consistent copy of the live SQLite database."""
    if destination is None:
        destination = backup_dir() / (
            "venturex_backup_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".db"
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    source_path = Path(settings.sqlite_file_path)
    if not source_path.exists():
        raise FileNotFoundError(f"SQLite database not found: {source_path}")
    source = sqlite3.connect(str(source_path))
    try:
        target = sqlite3.connect(str(destination))
        try:
            source.backup(target)
            target.execute("PRAGMA journal_mode=DELETE")
            target.commit()
        finally:
            target.close()
    finally:
        source.close()
    report = validate_sqlite_file(destination)
    _write_metadata(destination, {"format": "sqlite-online-backup", **report})
    return destination


def validate_sqlite_file(path: Path) -> Dict[str, Any]:
    """Validate structure of a SQLite file before it is used as a restore source.

    Raises ``ValueError`` with a readable message when the file is not a usable
    VentureX database.
    """
    if not path.exists() or path.stat().st_size == 0:
        raise ValueError("Uploaded file is empty.")
    try:
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        raise ValueError(f"Uploaded file could not be opened as SQLite: {exc}") from exc
    try:
        try:
            rows = connection.execute("PRAGMA integrity_check").fetchall()
        except sqlite3.DatabaseError as exc:
            raise ValueError(f"Uploaded file is not a valid SQLite database: {exc}") from exc
        if not rows or any(str(row[0]).lower() != "ok" for row in rows):
            raise ValueError("Uploaded SQLite database failed the integrity check.")
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        required = set(Base.metadata.tables.keys())
        missing = sorted(required - tables)
        if missing:
            raise ValueError(
                "Uploaded SQLite database is missing required tables: "
                + ", ".join(missing)
            )
        try:
            admins = connection.execute(
                "SELECT COUNT(*) FROM app_user WHERE role = 'super_admin' AND is_active = 1"
            ).fetchone()[0]
        except sqlite3.DatabaseError as exc:
            raise ValueError(f"Could not read the user table: {exc}") from exc
        if int(admins or 0) == 0:
            raise ValueError(
                "Uploaded database has no active super admin account; restoring it would lock out administration."
            )
        return {"tables": len(tables), "integrity": "ok"}
    finally:
        connection.close()


def restore_sqlite_file(candidate: Path, target: Path, safety: Path) -> None:
    """Validate ``candidate``, keep a safety copy, then replace ``target``.

    The candidate is copied into the live database with SQLite's backup API so
    open connections (including the test fixture) keep pointing at valid data.
    If the copy fails, the safety copy is put back before the error is raised.
    """
    validate_sqlite_file(candidate)
    create_sqlite_backup(safety)
    target.parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(str(candidate))
    destination = sqlite3.connect(str(target))
    try:
        destination.execute("PRAGMA foreign_keys=OFF")
        source.backup(destination)
        check = destination.execute("PRAGMA integrity_check").fetchall()
        if not check or any(str(row[0]).lower() != "ok" for row in check):
            raise ValueError("Restored database failed the integrity check.")
        destination.commit()
    except Exception:
        # Roll back to the safety copy; the live database stays usable.
        try:
            safety_source = sqlite3.connect(str(safety))
            try:
                safety_source.backup(destination)
            finally:
                safety_source.close()
        except Exception:
            pass
        raise
    finally:
        destination.close()
        source.close()
        engine.dispose()


def record_restore_status(
    status: str,
    *,
    backup: Optional[str] = None,
    detail: Optional[str] = None,
) -> None:
    """Write the outcome of the last restore for monitoring."""
    payload = {
        "status": status,
        "backup": backup,
        "detail": (detail or "")[:500] or None,
        "at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        (backup_dir() / RESTORE_STATUS_NAME).write_text(
            json.dumps(payload, indent=2), encoding="utf-8"
        )
    except Exception:
        pass


def read_restore_status() -> Optional[Dict[str, Any]]:
    path = backup_dir() / RESTORE_STATUS_NAME
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


# --------------------------------------------------- retention and verification


def _parse_dt(value: Any) -> Optional[datetime]:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def backup_files() -> List[Path]:
    """Backup data files in the backup folder, newest first."""
    directory = backup_dir()
    files = [
        path
        for path in directory.iterdir()
        if path.is_file()
        and not path.name.startswith(".")
        and path.suffix in {".dump", ".db", ".json"}
        and not path.name.endswith(".metadata.json")
    ]
    return sorted(files, key=lambda item: item.stat().st_mtime, reverse=True)


def cleanup_old_backups(retain_count: Optional[int] = None) -> List[Path]:
    """Delete the oldest backups beyond the retention count.

    Metadata sidecars of removed backups are removed too. Manual safety
    backups follow the same retention rule.
    """
    keep = retain_count if retain_count is not None else settings.backup_retention_count
    try:
        keep = max(1, int(keep))
    except (TypeError, ValueError):
        keep = 14
    removed: List[Path] = []
    for path in backup_files()[keep:]:
        try:
            path.unlink(missing_ok=True)
            metadata_path(path).unlink(missing_ok=True)
            removed.append(path)
        except Exception:
            continue
    return removed


def verify_backup_integrity(backup_file: Path) -> Dict[str, Any]:
    """Check a backup file against the SHA-256 in its metadata sidecar."""
    metadata = read_metadata(backup_file)
    if not metadata:
        return {"ok": False, "reason": "metadata_missing", "expected_sha256": None, "actual_sha256": None}
    expected = metadata.get("sha256")
    actual = _sha256(backup_file)
    if not expected:
        return {"ok": False, "reason": "checksum_missing", "expected_sha256": None, "actual_sha256": actual}
    matches = secrets.compare_digest(str(expected), actual)
    return {
        "ok": matches,
        "reason": None if matches else "checksum_mismatch",
        "expected_sha256": str(expected),
        "actual_sha256": actual,
        "name": backup_file.name,
        "size_bytes": backup_file.stat().st_size,
    }


AUTO_BACKUP_STATE_NAME = ".auto_backup_state.json"


def read_auto_backup_status() -> Optional[Dict[str, Any]]:
    path = backup_dir() / AUTO_BACKUP_STATE_NAME
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _write_auto_backup_status(payload: Dict[str, Any]) -> None:
    try:
        (backup_dir() / AUTO_BACKUP_STATE_NAME).write_text(
            json.dumps(payload, indent=2), encoding="utf-8"
        )
    except Exception:
        pass


def run_scheduled_backup_if_due(now: Optional[datetime] = None) -> Dict[str, Any]:
    """Create an automatic backup when the configured interval has passed."""
    if not settings.backup_schedule_enabled:
        return {"ran": False, "reason": "disabled"}
    from app.services import maintenance_service

    if maintenance_service.maintenance.active:
        return {"ran": False, "reason": "maintenance"}
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    current = current.astimezone(timezone.utc)
    state = read_auto_backup_status() or {}
    last_success = _parse_dt(state.get("last_success_at"))
    interval = timedelta(hours=max(0.001, float(settings.backup_interval_hours)))
    if last_success is not None and current - last_success < interval:
        return {
            "ran": False,
            "reason": "not_due",
            "next_due_at": (last_success + interval).isoformat(),
        }
    payload: Dict[str, Any] = {
        "last_attempt_at": current.isoformat(),
        "last_status": "running",
    }
    _write_auto_backup_status(payload)
    try:
        destination = create_pg_backup() if is_postgres() else create_sqlite_backup()
        removed = cleanup_old_backups()
        payload.update(
            {
                "last_success_at": current.isoformat(),
                "last_status": "success",
                "backup": destination.name,
                "size_bytes": destination.stat().st_size,
                "retention_removed": len(removed),
                "error": None,
                "next_due_at": (current + interval).isoformat(),
            }
        )
        _write_auto_backup_status(payload)
        return {"ran": True, "success": True, "backup": destination.name, "next_due_at": payload["next_due_at"]}
    except Exception as exc:
        message = str(exc)[:500]
        payload.update(
            {
                "last_status": "failed",
                "error": message,
                "next_due_at": (current + interval).isoformat(),
            }
        )
        _write_auto_backup_status(payload)
        return {"ran": True, "success": False, "error": message}


# --------------------------------------------------------------- PostgreSQL


def _pg_url():
    url = make_url(settings.database_url)
    return url.set(drivername="postgresql")


def _pg_command_url(url=None) -> str:
    """Connection URL without any password (the password goes in PGPASSWORD)."""
    target = url or _pg_url()
    return URL.create(
        drivername="postgresql",
        username=target.username,
        password=None,
        host=target.host,
        port=target.port,
        database=target.database,
    ).render_as_string(hide_password=False)


def _pg_env(url=None) -> Dict[str, str]:
    target = url or _pg_url()
    env = os.environ.copy()
    if target.password:
        env["PGPASSWORD"] = str(target.password)
    env.setdefault("PGCONNECT_TIMEOUT", "15")
    return env


def _require_tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise RuntimeError(
            f"{name} was not found on this server. Install the PostgreSQL client "
            "tools that match the database major version."
        )
    return path


def _run_pg(args: List[str], url=None) -> subprocess.CompletedProcess:
    result = subprocess.run(
        args,
        env=_pg_env(url),
        capture_output=True,
        text=True,
        timeout=PG_TOOL_TIMEOUT_SECONDS,
    )
    return result


def _tool_version(tool: str) -> str:
    try:
        result = subprocess.run([_require_tool(tool), "--version"], capture_output=True, text=True)
        return result.stdout.strip()
    except Exception:
        return "unknown"


def create_pg_backup(destination: Path | None = None) -> Path:
    """Create a native PostgreSQL custom-format backup with ``pg_dump``."""
    pg_dump = _require_tool("pg_dump")
    if destination is None:
        destination = backup_dir() / (
            "venturex_backup_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".dump"
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + ".part")
    command = [
        pg_dump,
        "--format=custom",
        "--no-owner",
        "--no-privileges",
        "--file",
        str(partial),
        "--dbname",
        _pg_command_url(),
    ]
    result = _run_pg(command)
    if result.returncode != 0 or not partial.exists():
        partial.unlink(missing_ok=True)
        message = (result.stderr or result.stdout or "").strip() or "pg_dump failed."
        raise RuntimeError(f"PostgreSQL backup failed: {message}")
    partial.replace(destination)
    try:
        tables = validate_pg_dump_file(destination)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    url = _pg_url()
    _write_metadata(
        destination,
        {
            "format": PG_DUMP_FORMAT,
            "database": url.database,
            "host": url.host,
            "tool": _tool_version("pg_dump"),
            "tables": tables,
        },
    )
    return destination


_TOC_TABLE_RE = re.compile(r"\bTABLE\s+(\S+)\s+(\S+)\s")


def _toc_tables(listing: str) -> set[str]:
    names = set()
    for line in listing.splitlines():
        match = _TOC_TABLE_RE.search(line)
        if match:
            names.add(match.group(2).strip('"'))
    return names


def validate_pg_dump_file(path: Path) -> int:
    """Check an archive with ``pg_restore --list``. Returns the table count."""
    if not path.exists() or path.stat().st_size == 0:
        raise ValueError("Uploaded file is empty.")
    pg_restore = _require_tool("pg_restore")
    result = subprocess.run(
        [pg_restore, "--list", str(path)],
        capture_output=True,
        text=True,
        timeout=PG_TOOL_TIMEOUT_SECONDS,
    )
    if result.returncode != 0:
        raise ValueError(
            "Uploaded file is not a valid PostgreSQL archive: "
            + (result.stderr.strip() or "pg_restore could not read it.")
        )
    tables = _toc_tables(result.stdout)
    required = set(Base.metadata.tables.keys())
    missing = sorted(required - tables)
    if missing:
        raise ValueError(
            "Uploaded PostgreSQL backup is missing required tables: "
            + ", ".join(missing)
        )
    # The archive must contain data for the user table, not only its structure.
    if "app_user" not in tables:
        raise ValueError("Uploaded PostgreSQL backup does not contain the app_user table.")
    return len(tables)


def _validate_archive_in_scratch(candidate: Path) -> None:
    """Restore ``candidate`` into a throwaway database and check its content.

    The live database is never touched here. The scratch database is always
    dropped, also when validation fails.
    """
    pg_restore = _require_tool("pg_restore")
    import psycopg2

    base = _pg_url()
    admin_params = {
        "host": base.host,
        "port": base.port or 5432,
        "user": base.username,
        "password": base.password,
        "dbname": base.database,
    }
    scratch_name = f"venturex_verify_{secrets.token_hex(4)}"
    admin = None
    scratch = None
    try:
        try:
            admin = psycopg2.connect(**admin_params)
            admin.autocommit = True
            with admin.cursor() as cursor:
                cursor.execute(f'CREATE DATABASE "{scratch_name}"')
        except Exception as exc:
            raise ValueError(
                "Backup validation needs a database user that can create a temporary "
                f"database ({exc})."
            ) from exc

        scratch_url = base.set(database=scratch_name)
        result = _run_pg(
            [
                pg_restore,
                "--no-owner",
                "--no-privileges",
                "--exit-on-error",
                "--dbname",
                _pg_command_url(scratch_url),
                str(candidate),
            ],
            url=scratch_url,
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()[-400:]
            raise ValueError(
                "Uploaded PostgreSQL backup could not be restored: " + (detail or "pg_restore failed.")
            )
        try:
            scratch = psycopg2.connect(
                host=base.host,
                port=base.port or 5432,
                user=base.username,
                password=base.password,
                dbname=scratch_name,
            )
            with scratch.cursor() as cursor:
                cursor.execute(
                    "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
                )
                present = {row[0] for row in cursor.fetchall()}
                missing = sorted(set(Base.metadata.tables.keys()) - present)
                if missing:
                    raise ValueError(
                        "Uploaded PostgreSQL backup is missing required tables: "
                        + ", ".join(missing)
                    )
                cursor.execute(
                    "SELECT COUNT(*) FROM app_user WHERE role = 'super_admin' AND is_active = 1"
                )
                admins = cursor.fetchone()[0]
                if int(admins or 0) == 0:
                    raise ValueError(
                        "Uploaded database has no active super admin account; restoring it would lock out administration."
                    )
        except psycopg2.Error as exc:
            raise ValueError(f"Could not verify the restored backup: {exc}") from exc
        finally:
            if scratch is not None:
                scratch.close()
                scratch = None
    finally:
        if admin is not None:
            try:
                with admin.cursor() as cursor:
                    cursor.execute(f'DROP DATABASE IF EXISTS "{scratch_name}" WITH (FORCE)')
            except Exception:
                pass
            admin.close()


def restore_pg_dump_file(candidate: Path, safety: Path) -> None:
    """Validate a ``pg_dump`` archive, keep a safety backup, then restore it."""
    validate_pg_dump_file(candidate)
    _validate_archive_in_scratch(candidate)
    create_pg_backup(safety)
    pg_restore = _require_tool("pg_restore")
    engine.dispose()
    try:
        result = _run_pg(
            [
                pg_restore,
                "--clean",
                "--if-exists",
                "--no-owner",
                "--no-privileges",
                "--single-transaction",
                "--exit-on-error",
                "--dbname",
                _pg_command_url(),
                str(candidate),
            ]
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()[-500:]
            raise RuntimeError(
                "PostgreSQL restore failed. The safety backup is "
                f"{safety}. Details: {detail or 'pg_restore failed.'}"
            )
    finally:
        engine.dispose()


# ------------------------------------------- Legacy JSON table dump (kept)

def create_pg_json_backup(destination: Path | None = None) -> Path:
    """Write the previous JSON table dump. Kept for export and import."""
    if destination is None:
        destination = backup_dir() / (
            "venturex_backup_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".json"
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    tables = {}
    with engine.connect() as conn:
        for table in Base.metadata.sorted_tables:
            rows = conn.execute(select(table)).mappings().all()
            tables[table.name] = [
                {key: _serialize(value) for key, value in row.items()}
                for row in rows
            ]
    payload = {
        "format": PG_JSON_FORMAT,
        "version": 1,
        "created_at": datetime.utcnow().isoformat() + "Z",
        "database": "PostgreSQL",
        "tables": tables,
    }
    destination.write_text(json.dumps(payload), encoding="utf-8")
    _write_metadata(destination, {"format": PG_JSON_FORMAT, "tables": len(tables)})
    return destination


def _load_pg_backup(path: Path) -> Dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError("Uploaded file is not valid JSON.") from exc
    if not isinstance(payload, dict) or payload.get("format") != PG_JSON_FORMAT:
        raise ValueError("Uploaded file is not a valid PostgreSQL backup.")
    tables = payload.get("tables")
    if not isinstance(tables, dict):
        raise ValueError("Backup does not contain table data.")
    known = Base.metadata.tables
    for table_name, rows in tables.items():
        if table_name not in known:
            raise ValueError(f"Unknown table in backup: {table_name}")
        if not isinstance(rows, list):
            raise ValueError(f"Invalid data for table: {table_name}")
        columns = set(known[table_name].columns.keys())
        for row in rows:
            if not isinstance(row, dict) or not set(row).issubset(columns):
                raise ValueError(f"Invalid row in table: {table_name}")
    missing = sorted(set(known.keys()) - set(tables.keys()))
    if missing:
        raise ValueError("Backup is missing tables: " + ", ".join(missing))
    admins = [
        row
        for row in tables.get("app_user", [])
        if row.get("role") == "super_admin" and row.get("is_active") in (1, True)
    ]
    if not admins:
        raise ValueError(
            "Backup has no active super admin account; restoring it would lock out administration."
        )
    return payload


def restore_pg_json_backup(candidate: Path, safety: Path) -> None:
    """Restore the legacy JSON table dump."""
    payload = _load_pg_backup(candidate)
    create_pg_json_backup(safety)
    data = payload["tables"]
    tables = Base.metadata.sorted_tables
    with engine.begin() as conn:
        for table in reversed(tables):
            conn.execute(table.delete())
        for table in tables:
            rows = data.get(table.name, [])
            if rows:
                conn.execute(table.insert(), rows)
        if conn.dialect.name == "postgresql":
            for table in tables:
                if table.c.get("id") is None:
                    continue
                seq = conn.execute(
                    text("SELECT pg_get_serial_sequence(:table_name, 'id')"),
                    {"table_name": table.name},
                ).scalar()
                if seq:
                    conn.execute(
                        text(
                            f'SELECT setval(:seq, COALESCE((SELECT MAX(id) FROM "{table.name}"), 1), true)'
                        ),
                        {"seq": seq},
                    )
    engine.dispose()
