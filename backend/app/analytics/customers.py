"""Customer-level aggregates: activity, repeat purchase and retention."""

from typing import Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.metrics import safe_pct
from app.services.filters import Filters
from app.services.scope import comparison_filters, scope_subquery
from app.utils.dates import iter_months, month_end, month_start, next_month


def per_customer_subquery(filters: Filters):
    """Orders and revenue per customer, restricted to the order scope."""
    scope = scope_subquery(filters)
    return (
        select(
            scope.c.customer_id.label("customer_id"),
            func.count(scope.c.order_id).label("orders"),
            func.coalesce(func.sum(scope.c.order_value), 0.0).label("revenue"),
            func.max(scope.c.order_day).label("last_order_date"),
            func.min(scope.c.order_day).label("first_order_date"),
        )
        .select_from(scope)
        .group_by(scope.c.customer_id)
        .subquery("per_customer")
    )


def activity_totals(db: Session, filters: Filters) -> Dict[str, Optional[float]]:
    per_customer = per_customer_subquery(filters)
    active, revenue, orders = db.execute(
        select(
            func.count(per_customer.c.customer_id),
            func.coalesce(func.sum(per_customer.c.revenue), 0.0),
            func.coalesce(func.sum(per_customer.c.orders), 0),
        ).select_from(per_customer)
    ).one()
    repeat = db.execute(
        select(func.count(per_customer.c.customer_id))
        .select_from(per_customer)
        .where(per_customer.c.orders >= 2)
    ).scalar()

    active_count = int(active or 0)
    repeat_count = int(repeat or 0)
    revenue_value = float(revenue or 0.0)
    return {
        "active_customers": active_count,
        "repeat_customers": repeat_count,
        "repeat_purchase_rate_pct": round(safe_pct(repeat_count, active_count), 2)
        if safe_pct(repeat_count, active_count) is not None
        else None,
        "orders": int(orders or 0),
        "revenue": round(revenue_value, 2),
        "avg_spend_per_active_customer": round(revenue_value / active_count, 2) if active_count else None,
    }


def _distinct_customer_select(scope):
    return select(scope.c.customer_id).distinct()


def retention_summary(db: Session, filters: Filters) -> Dict:
    """
    Retention = customers active in both windows divided by customers active in
    the baseline window (the equal-length window before the active one, or the
    first half of it when the dataset has no earlier data).
    """
    current_filters, previous_filters, basis = comparison_filters(db, filters)
    current_scope = scope_subquery(current_filters)
    previous_scope = scope_subquery(previous_filters)

    current_customers = _distinct_customer_select(current_scope)
    previous_customers = _distinct_customer_select(previous_scope)

    current_count = int(
        db.execute(select(func.count()).select_from(current_customers.subquery())).scalar() or 0
    )
    previous_count = int(
        db.execute(select(func.count()).select_from(previous_customers.subquery())).scalar() or 0
    )
    retained_count = int(
        db.execute(
            select(func.count()).select_from(
                current_customers.intersect(previous_customers).subquery()
            )
        ).scalar()
        or 0
    )

    rate = safe_pct(retained_count, previous_count)

    def _window(window_filters: Filters) -> Dict[str, Optional[str]]:
        return {
            "start": window_filters.start_date.isoformat()
            if window_filters.start_date
            else None,
            "end": window_filters.end_date.isoformat()
            if window_filters.end_date
            else None,
        }

    return {
        "retention_rate_pct": round(rate, 2) if rate is not None else None,
        "retained_customers": retained_count,
        "current_active_customers": current_count,
        "previous_active_customers": previous_count,
        "basis": basis,
        "current_window": _window(current_filters),
        "previous_window": _window(previous_filters),
        "definition": (
            "customers active in both halves of the period / customers active in the first "
            "half (the dataset has no window before this period)"
            if basis == "window_halves"
            else "customers active in both the current and equal-length previous window / "
            "customers active in that previous window"
        ),
    }


def monthly_retention(db: Session, filters: Filters) -> List[Dict]:
    """Month-over-month retention for every month in the active window."""
    if not filters.start_date or not filters.end_date:
        return []

    scope = scope_subquery(filters)
    rows = db.execute(
        select(scope.c.month, scope.c.customer_id).distinct().select_from(scope)
    ).all()

    customers_by_month: Dict[str, set] = {}
    for month, customer_id in rows:
        customers_by_month.setdefault(str(month), set()).add(str(customer_id))

    months: List[Dict] = []
    for month_date in iter_months(month_start(filters.start_date), month_end(filters.end_date)):
        month_key = month_date.strftime("%Y-%m")
        next_key = next_month(month_date).strftime("%Y-%m")
        active = customers_by_month.get(month_key, set())
        following = customers_by_month.get(next_key, set())
        retained = len(active & following)
        rate = safe_pct(retained, len(active))
        months.append(
            {
                "month": month_key,
                "active_customers": len(active),
                "retained_next_month": retained,
                "retention_rate_pct": round(rate, 2) if rate is not None else None,
                "next_month": next_key,
            }
        )
    return months
