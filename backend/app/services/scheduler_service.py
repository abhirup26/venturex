"""Report scheduler with execution history, retry and single-run claims.

Time values are stored as ISO-8601 UTC strings. Parsing accepts offsets and
normalizes every timestamp to UTC before comparison, so schedules behave the
same in any server timezone.

A due schedule is claimed with a compare-and-set update before it runs. The
claim pushes ``next_run_at`` ahead by a short lease, so another worker or a
second loop tick cannot run the same schedule at the same time. On success
the next normal run is planned. On failure the schedule is retried up to
``VENTUREX_SCHEDULER_MAX_RETRIES`` times, then returns to its frequency.
Every attempt is written to ``report_schedule_run`` for history.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import InvalidParameterError, NotFoundError
from app.database.sa_models import ReportSchedule, ReportScheduleRun
from app.services import reports_service

logger = logging.getLogger(__name__)

FREQUENCY_DELTAS = {
    "daily": timedelta(days=1),
    "weekly": timedelta(weeks=1),
    "monthly": timedelta(days=30),
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _parse_timestamp(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _next_run(now: datetime, frequency: str) -> str:
    delta = FREQUENCY_DELTAS.get(frequency, timedelta(days=1))
    return _iso(now + delta)


def _lease_until(now: datetime) -> datetime:
    return now + timedelta(minutes=max(1, settings.scheduler_retry_minutes))


def _retry_delay() -> timedelta:
    return timedelta(minutes=max(1, settings.scheduler_retry_minutes))


def _allowed_report_types() -> set[str]:
    return {template.report_type for template in reports_service.REPORT_TEMPLATES}


def _is_running(row: ReportSchedule, now: datetime) -> bool:
    """True while an execution lease from a running attempt is still valid."""
    if row.last_status != "running":
        return False
    attempt = _parse_timestamp(row.last_attempt_at)
    if attempt is None:
        return False
    return now < _lease_until(attempt)


def create_schedule(db: Session, name: str, frequency: str, report_type: str = "executive") -> Dict[str, Any]:
    if frequency not in FREQUENCY_DELTAS:
        raise InvalidParameterError("Frequency must be daily, weekly or monthly.")
    allowed = _allowed_report_types()
    if report_type not in allowed:
        raise InvalidParameterError(
            f"Unknown report type '{report_type}'.",
            code="invalid_parameter",
            details={"available": sorted(allowed)},
        )
    now = _now()
    row = ReportSchedule(
        name=name,
        frequency=frequency,
        report_type=report_type,
        enabled=1,
        next_run_at=_next_run(now, frequency),
        last_status="scheduled",
        failure_count=0,
        created_at=_iso(now),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _serialize(row)


def list_schedules(db: Session) -> List[Dict[str, Any]]:
    rows = db.execute(select(ReportSchedule).order_by(ReportSchedule.id)).scalars().all()
    return [_serialize(row) for row in rows]


def list_runs(db: Session, schedule_id: int, limit: int = 20) -> List[Dict[str, Any]]:
    row = db.get(ReportSchedule, schedule_id)
    if row is None:
        raise NotFoundError(f"Schedule {schedule_id} was not found.")
    runs = db.execute(
        select(ReportScheduleRun)
        .where(ReportScheduleRun.schedule_id == schedule_id)
        .order_by(ReportScheduleRun.id.desc())
        .limit(max(1, min(limit, 100)))
    ).scalars().all()
    return [_serialize_run(run) for run in runs]


def _execute(
    db: Session,
    row: ReportSchedule,
    trigger: str,
    now: datetime,
) -> Dict[str, Any]:
    attempt_number = int(row.failure_count or 0) + 1
    run = ReportScheduleRun(
        schedule_id=row.id,
        trigger=trigger,
        status="running",
        attempt=attempt_number,
        started_at=_iso(now),
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    try:
        result = reports_service.generate_report(db, report_type=row.report_type, format="pdf")
    except Exception as exc:
        finished = _now()
        detail = str(exc)[:500] or exc.__class__.__name__
        row.last_run_at = _iso(finished)
        row.failure_count = int(row.failure_count or 0) + 1
        row.last_status = f"failed: {detail}"
        run.status = "failed"
        run.error = detail
        run.finished_at = _iso(finished)
        retry_scheduled = False
        if trigger == "schedule":
            if row.failure_count < max(1, settings.scheduler_max_retries):
                row.next_run_at = _iso(_now_plus_retry(finished))
                retry_scheduled = True
            else:
                row.next_run_at = _next_run(now, row.frequency)
        db.commit()
        logger.warning(
            "schedule_failed",
            extra={
                "event": "schedule_failed",
                "schedule_id": row.id,
                "attempt": attempt_number,
                "retry_scheduled": retry_scheduled,
                "error": detail,
            },
        )
        return {
            "executed": False,
            "message": detail,
            "run_id": run.id,
            "next_run_at": row.next_run_at,
            "retry_scheduled": retry_scheduled,
        }
    finished = _now()
    row.last_run_at = _iso(finished)
    row.last_status = "success"
    row.failure_count = 0
    run.status = "success"
    run.report_id = result.get("report_id")
    run.finished_at = _iso(finished)
    if trigger == "schedule":
        row.next_run_at = _next_run(now, row.frequency)
    db.commit()
    logger.info(
        "schedule_succeeded",
        extra={
            "event": "schedule_succeeded",
            "schedule_id": row.id,
            "attempt": attempt_number,
            "next_run_at": row.next_run_at,
        },
    )
    return {
        "executed": True,
        "report": result,
        "run_id": run.id,
        "next_run_at": row.next_run_at,
    }


def _now_plus_retry(base: datetime) -> datetime:
    return base + _retry_delay()


def run_schedule(db: Session, schedule_id: int) -> Dict[str, Any]:
    """Run one schedule on demand (manual trigger)."""
    row = db.get(ReportSchedule, schedule_id)
    if row is None:
        raise NotFoundError(f"Schedule {schedule_id} was not found.")
    if not row.enabled:
        return {"executed": False, "message": "Schedule disabled."}
    now = _now()
    if _is_running(row, now):
        return {"executed": False, "message": "Schedule is already running."}
    # Claim the manual run with a compare-and-set on the previous state.
    conditions = [ReportSchedule.id == row.id, ReportSchedule.enabled == 1]
    if row.last_status is None:
        conditions.append(ReportSchedule.last_status.is_(None))
    else:
        conditions.append(ReportSchedule.last_status == row.last_status)
    result = db.execute(
        update(ReportSchedule)
        .where(*conditions)
        .values(last_status="running", last_attempt_at=_iso(now))
    )
    db.commit()
    if result.rowcount != 1:
        return {"executed": False, "message": "Schedule is already running."}
    db.expire_all()
    fresh = db.get(ReportSchedule, schedule_id)
    if fresh is None:
        raise NotFoundError(f"Schedule {schedule_id} was not found.")
    return _execute(db, fresh, trigger="manual", now=now)


def run_due_schedules(db: Session, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Run enabled schedules whose run time has passed and plan the next run."""
    current = now or _now()
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    current = current.astimezone(timezone.utc)
    rows = db.execute(select(ReportSchedule).where(ReportSchedule.enabled == 1)).scalars().all()
    results: List[Dict[str, Any]] = []
    for row in rows:
        next_run = _parse_timestamp(row.next_run_at)
        if next_run is None or next_run > current:
            continue
        if _is_running(row, current):
            continue
        original_next = row.next_run_at
        lease = _iso(_lease_until(current))
        conditions = [
            ReportSchedule.id == row.id,
            ReportSchedule.enabled == 1,
            ReportSchedule.next_run_at == original_next
            if original_next is not None
            else ReportSchedule.next_run_at.is_(None),
        ]
        claim = db.execute(
            update(ReportSchedule)
            .where(*conditions)
            .values(
                next_run_at=lease,
                last_status="running",
                last_attempt_at=_iso(current),
            )
        )
        db.commit()
        if claim.rowcount != 1:
            # Another worker claimed this schedule first.
            continue
        db.expire_all()
        fresh = db.get(ReportSchedule, row.id)
        if fresh is None or not fresh.enabled:
            continue
        outcome = _execute(db, fresh, trigger="schedule", now=current)
        results.append(
            {
                "id": row.id,
                "name": row.name,
                "executed": bool(outcome.get("executed")),
                "run_id": outcome.get("run_id"),
                "next_run_at": outcome.get("next_run_at"),
                "retry_scheduled": outcome.get("retry_scheduled", False),
            }
        )
    return results


def delete_schedule(db: Session, schedule_id: int) -> Dict[str, Any]:
    row = db.get(ReportSchedule, schedule_id)
    if row is None:
        raise NotFoundError(f"Schedule {schedule_id} was not found.")
    db.execute(delete(ReportScheduleRun).where(ReportScheduleRun.schedule_id == schedule_id))
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": schedule_id}


def toggle_schedule(db: Session, schedule_id: int, enabled: bool) -> Dict[str, Any]:
    row = db.get(ReportSchedule, schedule_id)
    if row is None:
        raise NotFoundError(f"Schedule {schedule_id} was not found.")
    row.enabled = 1 if enabled else 0
    db.commit()
    db.refresh(row)
    return _serialize(row)


def _serialize(row: ReportSchedule) -> Dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "frequency": row.frequency,
        "report_type": row.report_type,
        "enabled": bool(row.enabled),
        "last_run_at": row.last_run_at,
        "next_run_at": row.next_run_at,
        "last_status": row.last_status,
        "last_attempt_at": row.last_attempt_at,
        "failure_count": int(row.failure_count or 0),
        "created_at": row.created_at,
    }


def _serialize_run(row: ReportScheduleRun) -> Dict[str, Any]:
    return {
        "id": row.id,
        "schedule_id": row.schedule_id,
        "trigger": row.trigger,
        "status": row.status,
        "attempt": row.attempt,
        "report_id": row.report_id,
        "error": row.error,
        "started_at": row.started_at,
        "finished_at": row.finished_at,
    }
