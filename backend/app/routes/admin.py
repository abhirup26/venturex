"""Administration, backup, restore and audit endpoints."""

from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import envelope, get_db, require_permission
from app.core.config import settings
from app.core.errors import AppError, InvalidParameterError, NotFoundError
from app.database.sa_models import AuditLog
from app.services import (
    audit_service,
    auth_service,
    backup_service,
    maintenance_service,
    observability_service,
    permission_policy,
)

router = APIRouter(prefix="/admin", tags=["admin"])

SAFETY_LIMIT_BYTES = settings.max_restore_bytes


def _read_upload(file: UploadFile) -> bytes:
    data = file.file.read(SAFETY_LIMIT_BYTES + 1)
    if len(data) > SAFETY_LIMIT_BYTES:
        raise AppError(
            "Uploaded file is too large.",
            code="request_too_large",
            status_code=413,
        )
    return data


@router.post("/backup")
def create_backup(
    format: str = Query("dump", pattern="^(dump|json)$", description="PostgreSQL format: dump (pg_dump custom archive) or json (legacy table dump)."),
    db: Session = Depends(get_db),
    _user=Depends(require_permission("backup.manage")),
):
    try:
        if backup_service.is_postgres():
            if format == "json":
                destination = backup_service.create_pg_json_backup()
            else:
                destination = backup_service.create_pg_backup()
        else:
            if format == "json":
                raise InvalidParameterError(
                    "JSON export is only available for PostgreSQL. SQLite backups use the .db format.",
                    code="invalid_parameter",
                )
            destination = backup_service.create_sqlite_backup()
    except RuntimeError as exc:
        raise AppError(str(exc), code="backup_failed", status_code=500) from exc
    removed = backup_service.cleanup_old_backups()
    audit_service.log_action(db, "backup_created", _user.id, "database", destination.name)
    return envelope(
        {
            "backup_file": str(destination),
            "name": destination.name,
            "format": format if backup_service.is_postgres() else "sqlite",
            "size_bytes": destination.stat().st_size,
            "metadata": backup_service.read_metadata(destination),
            "retention": {
                "keep": settings.backup_retention_count,
                "removed": [path.name for path in removed],
            },
        }
    )


@router.post("/restore")
def restore_backup(
    file: UploadFile = File(...),
    confirm: bool = Query(False),
    db: Session = Depends(get_db),
    _user=Depends(require_permission("backup.manage")),
):
    if not confirm:
        raise InvalidParameterError(
            "Set confirm=true to replace the active database.",
            code="confirmation_required",
        )
    content = _read_upload(file)
    if not content:
        raise InvalidParameterError("Uploaded file is empty.", code="invalid_backup")
    backup_dir = backup_service.backup_dir()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    user_id = _user.id
    # Release the request transaction before maintenance starts. Otherwise the
    # open session can hold locks that block pg_restore --clean.
    db.close()
    if backup_service.is_postgres():
        is_json = content.lstrip()[:1] == b"{"
        suffix = "json" if is_json else "dump"
        candidate = backup_dir / f"restore_candidate_{stamp}.{suffix}"
        safety = backup_dir / f"pre_restore_{stamp}.{suffix}"
        candidate.write_bytes(content)
        # Block all other API traffic, wait for in-flight requests, then
        # restore. pg_restore runs in one transaction, so a failure leaves the
        # live database unchanged. The safety dump is the manual fallback.
        with maintenance_service.maintenance.enter("database restore"):
            backup_service.record_restore_status("in_progress", backup=safety.name)
            try:
                if is_json:
                    backup_service.restore_pg_json_backup(candidate, safety)
                else:
                    backup_service.restore_pg_dump_file(candidate, safety)
            except ValueError as exc:
                candidate.unlink(missing_ok=True)
                safety.unlink(missing_ok=True)
                backup_service.record_restore_status("failed", backup=safety.name, detail=str(exc))
                audit_service.log_action(
                    db,
                    "restore_failed",
                    user_id,
                    "database",
                    f"PostgreSQL ({suffix})",
                    details=str(exc)[:300],
                    status="failed",
                )
                raise InvalidParameterError(str(exc), code="invalid_backup") from exc
            except RuntimeError as exc:
                candidate.unlink(missing_ok=True)
                backup_service.record_restore_status("failed", backup=safety.name, detail=str(exc))
                audit_service.log_action(
                    db,
                    "restore_failed",
                    user_id,
                    "database",
                    f"PostgreSQL ({suffix})",
                    details=str(exc)[:300],
                    status="failed",
                )
                raise AppError(str(exc), code="restore_failed", status_code=500) from exc
            except AppError:
                candidate.unlink(missing_ok=True)
                backup_service.record_restore_status("failed", backup=safety.name, detail="restore request rejected")
                raise
            except Exception as exc:
                candidate.unlink(missing_ok=True)
                backup_service.record_restore_status("failed", backup=safety.name, detail=str(exc))
                raise
            finally:
                candidate.unlink(missing_ok=True)
            backup_service.record_restore_status("success", backup=safety.name)
        audit_service.log_action(
            db, "restore_completed", user_id, "database", f"PostgreSQL ({suffix})"
        )
        return envelope({"restored": True, "backup_file": safety.name, "safety_backup": str(safety)})

    source = Path(settings.sqlite_file_path)
    safety = backup_dir / f"pre_restore_{stamp}.db"
    candidate = backup_dir / f"restore_candidate_{stamp}.db"
    candidate.write_bytes(content)
    with maintenance_service.maintenance.enter("database restore"):
        backup_service.record_restore_status("in_progress", backup=safety.name)
        try:
            backup_service.restore_sqlite_file(candidate, source, safety)
        except ValueError as exc:
            candidate.unlink(missing_ok=True)
            safety.unlink(missing_ok=True)
            backup_service.record_restore_status("failed", backup=safety.name, detail=str(exc))
            audit_service.log_action(
                db,
                "restore_failed",
                user_id,
                "database",
                str(source),
                details=str(exc)[:300],
                status="failed",
            )
            raise InvalidParameterError(str(exc), code="invalid_backup") from exc
        finally:
            candidate.unlink(missing_ok=True)
        backup_service.record_restore_status("success", backup=safety.name)
    audit_service.log_action(db, "restore_completed", user_id, "database", str(source))
    return envelope({"restored": True, "backup_file": safety.name, "safety_backup": str(safety)})


@router.get("/system/metrics")
def system_metrics(
    db: Session = Depends(get_db),
    _user=Depends(require_permission("audit.read")),
):
    """Operational metrics: process, database, failed logins, backups."""
    return envelope(observability_service.collect_metrics(db))


@router.get("/system/metrics/prometheus")
def system_metrics_prometheus(request: Request, db: Session = Depends(get_db)):
    """Prometheus text metrics for a monitoring token or an admin session."""
    authorized = bool(getattr(request.state, "monitoring_authorized", False))
    if not authorized:
        user, _token, _source = auth_service.user_for_request(request, db)
        if user is None:
            raise AppError("Authentication required.", code="unauthorized", status_code=401)
        if not permission_policy.role_has(user.role, "audit.read"):
            raise AppError("Insufficient role.", code="forbidden", status_code=403)
    body = observability_service.render_prometheus(db)
    return Response(
        content=body,
        media_type="text/plain; version=0.0.4; charset=utf-8",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/backups/verify")
def verify_backup(
    name: str = Query(..., min_length=1, max_length=255),
    _user=Depends(require_permission("backup.manage")),
):
    """Check a backup file against the SHA-256 in its metadata sidecar."""
    if Path(name).name != name or name.startswith("."):
        raise InvalidParameterError("Invalid backup name.", code="invalid_parameter")
    target = backup_service.backup_dir() / name
    if not target.is_file():
        raise NotFoundError(f"Backup {name} was not found.")
    return envelope(backup_service.verify_backup_integrity(target))


@router.get("/audit-logs")
def audit_logs(
    action: Optional[str] = Query(None),
    user_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    _user=Depends(require_permission("audit.read")),
):
    query = db.query(AuditLog)
    if action:
        query = query.filter(AuditLog.action == action)
    if user_id is not None:
        query = query.filter(AuditLog.user_id == user_id)
    if search:
        query = query.filter(
            (AuditLog.action.contains(search))
            | (AuditLog.details.contains(search))
            | (AuditLog.entity_type.contains(search))
        )
    if start_date:
        query = query.filter(AuditLog.created_at >= start_date)
    if end_date:
        query = query.filter(AuditLog.created_at <= end_date)
    rows = query.order_by(AuditLog.id.desc()).limit(limit).all()
    items = [
        {
            "id": row.id,
            "user_id": row.user_id,
            "action": row.action,
            "entity_type": row.entity_type,
            "entity_id": row.entity_id,
            "details": row.details,
            "created_at": row.created_at,
        }
        for row in rows
    ]
    return envelope({"items": items})


@router.get("/backups")
def list_backups(db: Session = Depends(get_db), _user=Depends(require_permission("backup.manage"))):
    backup_dir = Path(settings.reports_dir) / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    items = []
    paths = []
    for pattern in ("*.db", "*.dump", "*.json"):
        paths.extend(backup_dir.glob(pattern))
    for path in sorted(paths, key=lambda item: item.stat().st_mtime, reverse=True):
        if path.name.endswith(".metadata.json"):
            continue
        metadata = backup_service.read_metadata(path) or {}
        items.append(
            {
                "name": path.name,
                "path": str(path),
                "size_bytes": path.stat().st_size,
                "format": metadata.get("format"),
                "created_at": metadata.get("created_at"),
            }
        )
    return envelope({"items": items})
