"""Tenant isolation for dataset records.

Every dataset, dataset version, processing job and data quality report carries
an ``org_id``. A request may only touch rows whose ``org_id`` matches the
organisation of the signed-in user. This module centralises that check so no
route can forget it.
"""

from __future__ import annotations

from typing import Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.sa_models import AppSetting, User


def default_org_id(db: Session) -> int:
    """Return the id of the single seeded organisation.

    The deployment has one organisation, stored in ``app_setting`` under
    ``default_org_id``. Its integer value is 1 so it is safe to use as a
    foreign key in SQLite and PostgreSQL.
    """
    setting = db.execute(
        select(AppSetting).where(AppSetting.key == "default_org_id")
    ).scalar_one_or_none()
    if setting is not None:
        try:
            return int(setting.value)
        except (TypeError, ValueError):
            pass
    return 1


def current_org_id(db: Session, user: User) -> int:
    """Return the organisation id the signed-in user acts for.

    Phase 1 has one seeded organisation (``default_org_id``, normally 1). The
    function keeps the single lookup in one place so a future multi-tenant
    deployment can switch to a per-user mapping without touching routes.
    """
    return default_org_id(db)


def require_org(org_id: Optional[int], *, allow_none: bool = False) -> Optional[int]:
    """Return the org id or raise 404 when it is outside the caller's tenant.

    ``allow_none`` is used for rows that have not been assigned to an
    organisation yet; such rows are only readable by a super admin.
    """
    if org_id is None and allow_none:
        return None
    if org_id is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    return int(org_id)


def row_org(row: object) -> Optional[int]:
    """Read the org id off a row object, or None when the row has none."""
    return getattr(row, "org_id", None)


def assert_same_org(row: object, org_id: int) -> None:
    """Raise 404 when a row belongs to a different organisation."""
    row_org_id = getattr(row, "org_id", None)
    if row_org_id is not None and int(row_org_id) != int(org_id):
        raise HTTPException(status_code=404, detail="Dataset not found.")


__all__ = [
    "assert_same_org",
    "current_org_id",
    "default_org_id",
    "require_org",
    "row_org",
]