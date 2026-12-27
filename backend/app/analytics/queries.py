"""
Reusable SQL aggregation builders.

All revenue series are derived from the same order scope (see
``app.services.scope``), so monthly, daily, city and category figures always
reconcile with each other.
"""

from datetime import date
from typing import Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.metrics import safe_pct
from app.core.errors import InvalidParameterError
from app.database.sa_models import City, Expense, Order, OrderItem, Product
from app.services.filters import Filters
from app.services.scope import item_scope, order_scope, scope_subquery
from app.utils.dates import iter_days, month_keys
from app.utils.sql_compat import sql_date

GRANULARITY_COLUMN = {"day": "order_day", "week": "week", "month": "month"}


def revenue_series(db: Session, filters: Filters, granularity: str = "month") -> List[Dict]:
    """Revenue/orders/AOV per period, latest last."""
    column_name = GRANULARITY_COLUMN.get(granularity, "month")
    scope = scope_subquery(filters)
    column = scope.c[column_name]
    rows = db.execute(
        select(
            column.label("period"),
            func.coalesce(func.sum(scope.c.order_value), 0.0),
            func.count(scope.c.order_id),
        )
        .select_from(scope)
        .group_by(column)
        .order_by(column)
    ).all()

    series: List[Dict] = []
    for period, revenue, orders in rows:
        revenue_value = float(revenue or 0.0)
        order_count = int(orders or 0)
        series.append(
            {
                "period": str(period),
                "revenue": round(revenue_value, 2),
                "orders": order_count,
                "avg_order_value": round(revenue_value / order_count, 2) if order_count else None,
            }
        )
    return series


def city_totals(db: Session, filters: Filters) -> List[Dict]:
    """Revenue/orders/AOV per city from the order scope."""
    scope = scope_subquery(filters)
    rows = db.execute(
        select(
            scope.c.city_id,
            func.coalesce(func.sum(scope.c.order_value), 0.0),
            func.count(scope.c.order_id),
            func.count(func.distinct(scope.c.customer_id)),
        )
        .select_from(scope)
        .group_by(scope.c.city_id)
        .order_by(func.coalesce(func.sum(scope.c.order_value), 0.0).desc())
    ).all()

    city_rows = {row.id: row for row in db.execute(select(City)).scalars().all()}
    total_revenue = sum(float(revenue or 0.0) for _, revenue, _, _ in rows)

    result: List[Dict] = []
    for city_id, revenue, orders, customers in rows:
        city = city_rows.get(int(city_id))
        revenue_value = float(revenue or 0.0)
        order_count = int(orders or 0)
        result.append(
            {
                "city_id": int(city_id),
                "city_code": city.city_id if city else None,
                "city": city.name if city else f"City {city_id}",
                "state": city.state if city else None,
                "revenue": round(revenue_value, 2),
                "orders": order_count,
                "avg_order_value": round(revenue_value / order_count, 2) if order_count else None,
                "customers": int(customers or 0),
                "share_of_revenue_pct": round(safe_pct(revenue_value, total_revenue) or 0.0, 2)
                if total_revenue
                else None,
            }
        )
    return result


def cogs_by_city(db: Session, filters: Filters) -> Dict[int, float]:
    scope = scope_subquery(filters)
    rows = db.execute(
        select(scope.c.city_id, func.coalesce(func.sum(OrderItem.line_cost), 0.0))
        .join(OrderItem, OrderItem.order_id == scope.c.order_id)
        .group_by(scope.c.city_id)
    ).all()
    return {int(city_id): float(cogs or 0.0) for city_id, cogs in rows}


def category_totals(db: Session, filters: Filters) -> List[Dict]:
    """Item-level revenue, units, orders and gross profit per category."""
    items = item_scope(filters).subquery("item_scope")
    rows = db.execute(
        select(
            Product.category,
            func.coalesce(func.sum(items.c.line_value), 0.0),
            func.coalesce(func.sum(items.c.quantity), 0),
            func.count(func.distinct(items.c.order_id)),
            func.coalesce(func.sum(items.c.line_cost), 0.0),
        )
        .select_from(items)
        .join(Product, Product.product_id == items.c.product_id)
        .group_by(Product.category)
        .order_by(func.coalesce(func.sum(items.c.line_value), 0.0).desc())
    ).all()

    total_revenue = sum(float(revenue or 0.0) for _, revenue, _, _, _ in rows)
    result: List[Dict] = []
    for category, revenue, units, orders, cost in rows:
        revenue_value = float(revenue or 0.0)
        cost_value = float(cost or 0.0)
        profit = revenue_value - cost_value
        result.append(
            {
                "category": str(category),
                "revenue": round(revenue_value, 2),
                "units": int(units or 0),
                "orders": int(orders or 0),
                "gross_profit": round(profit, 2),
                "gross_margin_pct": round(safe_pct(profit, revenue_value), 2)
                if safe_pct(profit, revenue_value) is not None
                else None,
                "share_of_revenue_pct": round(safe_pct(revenue_value, total_revenue) or 0.0, 2)
                if total_revenue
                else None,
            }
        )
    return result


def monthly_cogs(db: Session, filters: Filters) -> Dict[str, float]:
    scope = scope_subquery(filters)
    rows = db.execute(
        select(scope.c.month, func.coalesce(func.sum(OrderItem.line_cost), 0.0))
        .join(OrderItem, OrderItem.order_id == scope.c.order_id)
        .group_by(scope.c.month)
    ).all()
    return {str(month): float(cost or 0.0) for month, cost in rows}


def expense_rows(db: Session, filters: Filters) -> List[Dict]:
    """Operating expenses in the filter window (expenses have no city/segment)."""
    stmt = select(Expense)
    if filters.start_date:
        stmt = stmt.where(sql_date(Expense.expense_date) >= filters.start_date.isoformat())
    if filters.end_date:
        stmt = stmt.where(sql_date(Expense.expense_date) <= filters.end_date.isoformat())
    rows = db.execute(stmt.order_by(sql_date(Expense.expense_date))).scalars().all()
    return [
        {
            "expense_id": row.expense_id,
            "category": row.category,
            "amount": float(row.amount or 0.0),
            "expense_date": str(row.expense_date)[:10],
            "month": str(row.expense_date)[:7],
            "description": row.description,
            "is_fixed": bool(row.is_fixed),
        }
        for row in rows
    ]


def expense_totals(db: Session, filters: Filters) -> Dict[str, float]:
    rows = expense_rows(db, filters)
    fixed = sum(row["amount"] for row in rows if row["is_fixed"])
    variable = sum(row["amount"] for row in rows if not row["is_fixed"])
    return {"total": fixed + variable, "fixed": fixed, "variable": variable, "count": len(rows)}


def expense_data_coverage(db: Session, start: date, end: date) -> Dict:
    """How much of the requested window has operating-expense records.

    ``status`` is one of:

    * ``complete``    — the whole window sits inside the expense date range
    * ``partial``     — only part of the window is covered by expense records
    * ``unavailable`` — no expense record overlaps the window

    Callers must return ``null`` expense-based metrics when the status is
    ``unavailable`` instead of assuming zero operating expenses.
    """
    row = db.execute(
        select(func.min(sql_date(Expense.expense_date)), func.max(sql_date(Expense.expense_date)))
    ).one()

    window_days = max((end - start).days + 1, 1)
    coverage: Dict = {
        "status": "unavailable",
        "expenses_available_from": str(row[0]) if row[0] else None,
        "expenses_available_to": str(row[1]) if row[1] else None,
        "overlap_start": None,
        "overlap_end": None,
        "window_days": window_days,
        "covered_days": 0,
        "coverage_pct": 0.0,
    }

    if not row[0] or not row[1]:
        return coverage

    available_from = date.fromisoformat(str(row[0])[:10])
    available_to = date.fromisoformat(str(row[1])[:10])
    overlap_start = max(start, available_from)
    overlap_end = min(end, available_to)
    if overlap_start > overlap_end:
        return coverage

    covered_days = (overlap_end - overlap_start).days + 1
    coverage.update(
        {
            "status": "complete" if covered_days >= window_days else "partial",
            "overlap_start": overlap_start.isoformat(),
            "overlap_end": overlap_end.isoformat(),
            "covered_days": covered_days,
            "coverage_pct": round(covered_days / window_days * 100, 2),
        }
    )
    return coverage


def orders_in_window(db: Session, filters: Filters) -> int:
    return int(db.execute(select(func.count(Order.id)).select_from(order_scope(filters).subquery())).scalar() or 0)


def fill_periods(series: List[Dict], start: date, end: date, granularity: str) -> List[Dict]:
    """Include zero-value periods so charts have a continuous axis."""
    by_period = {point["period"]: point for point in series}

    if granularity == "month":
        keys = month_keys(start, end)
    elif granularity == "day":
        if (end - start).days > 730:
            raise InvalidParameterError(
                "Daily granularity is limited to a 730-day window; narrow the date filters."
            )
        keys = [day.isoformat() for day in iter_days(start, end)]
    else:
        return series

    return [
        by_period.get(key) or {"period": key, "revenue": 0.0, "orders": 0, "avg_order_value": None}
        for key in keys
    ]
