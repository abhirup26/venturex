"""Date parsing and window helpers used by every service."""

from calendar import monthrange
from datetime import date, datetime, timedelta
from typing import Iterator, List, Optional, Tuple

from app.core.errors import InvalidParameterError

ISO_DATE = "%Y-%m-%d"


def parse_iso_date(value: Optional[str], field: str) -> Optional[date]:
    """Parse ``YYYY-MM-DD``; raise a 400-level error with a clear message."""
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    try:
        return datetime.strptime(text, ISO_DATE).date()
    except ValueError:
        raise InvalidParameterError(
            f"'{field}' must be a valid ISO date (YYYY-MM-DD); got '{value}'.",
            details={"field": field, "value": value, "expected_format": "YYYY-MM-DD"},
        )


def validate_range(start: Optional[date], end: Optional[date]) -> Tuple[Optional[date], Optional[date]]:
    if start and end and start > end:
        raise InvalidParameterError(
            "'start_date' must be on or before 'end_date'.",
            details={"start_date": start.isoformat(), "end_date": end.isoformat()},
        )
    return start, end


def month_start(value: date) -> date:
    return value.replace(day=1)


def next_month(value: date) -> date:
    if value.month == 12:
        return date(value.year + 1, 1, 1)
    return date(value.year, value.month + 1, 1)


def month_end(value: date) -> date:
    return date(value.year, value.month, monthrange(value.year, value.month)[1])


def iter_months(start: date, end: date) -> Iterator[date]:
    cursor = month_start(start)
    last = month_start(end)
    while cursor <= last:
        yield cursor
        cursor = next_month(cursor)


def month_keys(start: date, end: date) -> List[str]:
    return [month.strftime("%Y-%m") for month in iter_months(start, end)]


def iter_days(start: date, end: date) -> Iterator[date]:
    cursor = start
    while cursor <= end:
        yield cursor
        cursor += timedelta(days=1)


def previous_window(start: date, end: date) -> Tuple[date, date]:
    """Equal-length window immediately before ``start``."""
    length = (end - start).days + 1
    previous_end = start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=length - 1)
    return previous_start, previous_end
