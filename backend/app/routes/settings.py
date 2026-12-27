"""Workspace settings endpoints backed by SQLite."""

from typing import Any, Dict

from fastapi import APIRouter, Body, Depends
from sqlalchemy.orm import Session

from app.api.deps import envelope, get_db, require_permission
from app.services import settings_service

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", summary="Get workspace settings")
def read_settings(db: Session = Depends(get_db)) -> Dict[str, Any]:
    return envelope(settings_service.get_settings(db))


@router.put("", summary="Save workspace settings")
def update_settings(
    payload: Dict[str, Any] = Body(..., description="Settings grouped by section."),
    db: Session = Depends(get_db),
    _user=Depends(require_permission("settings.write")),
) -> Dict[str, Any]:
    data = settings_service.save_settings(db, payload)
    return envelope(data, meta={"saved": True})
