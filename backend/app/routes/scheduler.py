"""Report scheduling endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import envelope, get_db, require_permission
from app.services import scheduler_service as ss

router = APIRouter(prefix="/scheduler", tags=["scheduler"])


class ScheduleRequest(BaseModel):
    name: str = Field(..., min_length=3, max_length=80)
    frequency: str = Field(..., pattern="^(daily|weekly|monthly)$")
    report_type: str = "executive"


@router.get("/schedules")
def list_schedules(db: Session = Depends(get_db), _user=Depends(require_permission("scheduler.manage"))):
    return envelope({"items": ss.list_schedules(db)})


@router.post("/schedules")
def create_schedule(payload: ScheduleRequest, db: Session = Depends(get_db), _user=Depends(require_permission("scheduler.manage"))):
    item = ss.create_schedule(db, payload.name, payload.frequency, payload.report_type)
    return envelope(item)


@router.post("/schedules/{schedule_id}/run")
def run_schedule(schedule_id: int, db: Session = Depends(get_db), _user=Depends(require_permission("scheduler.manage"))):
    return envelope(ss.run_schedule(db, schedule_id))


@router.get("/schedules/{schedule_id}/runs")
def schedule_runs(
    schedule_id: int,
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _user=Depends(require_permission("scheduler.manage")),
):
    return envelope({"items": ss.list_runs(db, schedule_id, limit=limit)})


@router.delete("/schedules/{schedule_id}")
def delete_schedule(schedule_id: int, db: Session = Depends(get_db), _user=Depends(require_permission("scheduler.manage"))):
    return envelope(ss.delete_schedule(db, schedule_id))


@router.patch("/schedules/{schedule_id}")
def toggle_schedule(schedule_id: int, enabled: bool = Query(...), db: Session = Depends(get_db), _user=Depends(require_permission("scheduler.manage"))):
    item = ss.toggle_schedule(db, schedule_id, enabled)
    return envelope(item)