"""
Reusable request filters.

Every analytics endpoint accepts the same six filters, so they are modelled
once here and passed down to the scope builders in ``app.services.scope``.
"""

from dataclasses import dataclass, replace
from datetime import date
from typing import Any, Dict, Optional

from app.core.errors import InvalidParameterError

ORDER_STATUSES = ("completed", "pending", "cancelled", "all")
DEFAULT_ORDER_STATUS = "completed"


@dataclass(frozen=True)
class Filters:
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    city_id: Optional[int] = None
    category: Optional[str] = None
    order_status: str = DEFAULT_ORDER_STATUS
    segment: Optional[str] = None

    # Resolution context (names / ids) filled in by the API dependency.
    city_name: Optional[str] = None
    city_code: Optional[str] = None

    def with_dates(self, start: Optional[date], end: Optional[date]) -> "Filters":
        return replace(self, start_date=start, end_date=end)

    def without_dates(self) -> "Filters":
        return replace(self, start_date=None, end_date=None)

    def applied(self) -> Dict[str, Any]:
        """Filters echoed back in every response."""
        return {
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "end_date": self.end_date.isoformat() if self.end_date else None,
            "city_id": self.city_id,
            "city": self.city_name,
            "city_code": self.city_code,
            "category": self.category,
            "order_status": self.order_status,
            "segment": self.segment,
        }


def validate_order_status(value: str) -> str:
    status = (value or DEFAULT_ORDER_STATUS).strip().lower()
    if status not in ORDER_STATUSES:
        raise InvalidParameterError(
            f"'order_status' must be one of {', '.join(ORDER_STATUSES)}; got '{value}'.",
            details={"field": "order_status", "allowed": list(ORDER_STATUSES)},
        )
    return status
