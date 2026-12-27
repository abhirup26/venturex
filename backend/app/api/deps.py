"""
FastAPI dependencies: database session, shared filters, pagination.

Filter validation happens once here so every endpoint rejects bad input with
the same message and status code.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import InvalidParameterError, NotFoundError
from app.database.sa_models import City, Customer, Product
from app.database.session import get_db
from app.services import auth_service, permission_policy
from app.services.filters import Filters, validate_order_status
from app.utils.dates import parse_iso_date, validate_range

__all__ = [
    "get_db",
    "get_filters",
    "get_pagination",
    "envelope",
    "require_roles",
    "require_permission",
]


def envelope(data: Any, filters: Optional[Filters] = None, meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Consistent response shape: success / data / applied filters / metadata."""
    payload_meta: Dict[str, Any] = {
        "generated_at": datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
        "currency": "INR",
        "data_source": "SYNTHETIC DEMO DATA",
    }
    if meta:
        payload_meta.update(meta)
    return {
        "success": True,
        "data": data,
        "filters": filters.applied() if filters else {},
        "meta": payload_meta,
    }


def get_filters(
    start_date: Optional[str] = Query(None, description="Inclusive start date, ISO format YYYY-MM-DD."),
    end_date: Optional[str] = Query(None, description="Inclusive end date, ISO format YYYY-MM-DD."),
    city_id: Optional[int] = Query(
        None, ge=1, description="Internal city id (city.id). Unknown ids are rejected with 404."
    ),
    category: Optional[str] = Query(None, description="Product category, e.g. 'Burgers'."),
    order_status: str = Query(
        "completed",
        description="Order status to analyse: completed (default, the only completed-sale basis), "
        "pending, cancelled, or all. Returned orders are always excluded from revenue.",
    ),
    segment: Optional[str] = Query(None, description="Customer segment, e.g. 'Champions'."),
    db: Session = Depends(get_db),
) -> Filters:
    start = parse_iso_date(start_date, "start_date")
    end = parse_iso_date(end_date, "end_date")
    validate_range(start, end)

    status = validate_order_status(order_status)

    city_name: Optional[str] = None
    city_code: Optional[str] = None
    if city_id is not None:
        city = db.get(City, city_id)
        if city is None:
            raise NotFoundError(
                f"Unknown city_id {city_id}.",
                details={
                    "available": [
                        {"city_id": row.id, "name": row.name}
                        for row in db.execute(select(City.id, City.name).order_by(City.id)).all()
                    ]
                },
            )
        city_name = city.name
        city_code = city.city_id

    canonical_category: Optional[str] = None
    if category is not None and category.strip():
        requested = category.strip()
        rows = db.execute(select(func.distinct(Product.category))).scalars().all()
        match = next((value for value in rows if value and value.lower() == requested.lower()), None)
        if match is None:
            raise InvalidParameterError(
                f"Unknown product category '{requested}'.",
                details={"available": sorted(value for value in rows if value)},
            )
        canonical_category = match

    canonical_segment: Optional[str] = None
    if segment is not None and segment.strip():
        requested = segment.strip()
        rows = db.execute(select(func.distinct(Customer.segment))).scalars().all()
        match = next((value for value in rows if value and value.lower() == requested.lower()), None)
        if match is None:
            raise InvalidParameterError(
                f"Unknown customer segment '{requested}'.",
                details={"available": sorted(value for value in rows if value)},
            )
        canonical_segment = match

    return Filters(
        start_date=start,
        end_date=end,
        city_id=city_id,
        category=canonical_category,
        order_status=status,
        segment=canonical_segment,
        city_name=city_name,
        city_code=city_code,
    )


@dataclass
class Pagination:
    page: int
    limit: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.limit


def get_pagination(
    page: int = Query(1, ge=1, description="1-based page number."),
    limit: int = Query(
        settings.default_page_size,
        ge=1,
        le=settings.max_page_size,
        description="Rows per page (max 200).",
    ),
) -> Pagination:
    return Pagination(page=page, limit=limit)


def require_roles(*roles: str):
    from fastapi import HTTPException

    def dependency(request: Request, db: Session = Depends(get_db)):
        user, _token, _source = auth_service.user_for_request(request, db)
        if user is None:
            raise HTTPException(status_code=401, detail="Authentication required.")
        if user.role != "super_admin" and user.role not in roles:
            raise HTTPException(status_code=403, detail="Insufficient role.")
        return user

    return dependency


def require_permission(permission: str):
    """Role check driven by the central permission matrix.

    The allowed roles come from ``app.services.permission_policy``, so routes
    never repeat role lists. Unknown permission names fail at import time.
    """
    return require_roles(*permission_policy.roles_for(permission))
