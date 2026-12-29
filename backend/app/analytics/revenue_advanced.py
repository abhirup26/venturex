"""
Advanced revenue analytics (Part 5).

All aggregations are built on the Part 3 order scope, so revenue always means
``SUM(orders.order_value)`` for completed, non-returned orders (post-discount).

Definitions
-----------
* Weekly bucket   — Sunday-start week containing the order date.
* MoM growth      — (current month revenue - previous month revenue) /
                    previous month revenue * 100; ``null`` when the previous
                    month has no revenue or no data in the dataset.
* YoY growth      — same month, previous calendar year; ``null`` when that
                    month has no data or zero revenue.
* Weekday         — SQLite ``%w`` (0 = Sunday) mapped to Monday-first.
* Hour            — ``strftime('%H', order_date)`` from the stored timestamp.
* Category trend  — item-level ``order_item.line_value`` grouped by month and
                    product category; it is labelled as item-level because the
                    order-level revenue uses the post-discount order value.
"""

from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.metrics import percent_change, safe_pct
from app.analytics.queries import category_totals, revenue_series
from app.database.sa_models import OrderItem, Product
from app.services.filters import Filters
from app.services.scope import (
    data_range,
    previous_period_filters,
    scope_subquery,
    totals_from_scope,
)
from app.utils.dates import iter_days, month_end, month_keys
from app.utils.sql_compat import sql_hour, sql_week_start, sql_weekday

WEEKDAY_NAMES = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]

TIME_BANDS = [
    ("Late night", 0, 5),
    ("Morning", 6, 11),
    ("Afternoon", 12, 16),
    ("Evening", 17, 23),
]


def _previous_month_key(key: str) -> str:
    year, month = (int(part) for part in key.split("-"))
    if month == 1:
        return "{:04d}-12".format(year - 1)
    return "{:04d}-{:02d}".format(year, month - 1)


def _shift_year(value: date) -> date:
    try:
        return value.replace(year=value.year - 1)
    except ValueError:  # 29 February in a non-leap year
        return value.replace(year=value.year - 1, day=28)


def shift_year_range(start: date, end: date) -> Tuple[date, date]:
    return _shift_year(start), _shift_year(end)


def weekly(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    scope = scope_subquery(effective)

    week_start = sql_week_start(scope.c.order_date).label("week_start")
    rows = db.execute(
        select(
            week_start,
            func.coalesce(func.sum(scope.c.order_value), 0.0),
            func.count(scope.c.order_id),
        )
        .select_from(scope)
        .group_by(week_start)
        .order_by(week_start)
    ).all()

    by_week: Dict[str, Tuple[float, int]] = {
        str(key): (float(revenue or 0.0), int(orders or 0))
        for key, revenue, orders in rows
    }

    weeks: List[Dict] = []
    # Python weekday(): Monday = 0 .. Sunday = 6. Move back to the Sunday that
    # starts the week of ``start`` (Sunday stays on itself, Monday goes back 1).
    cursor = start - timedelta(days=(start.weekday() + 1) % 7)
    while cursor <= end:
        key = cursor.isoformat()
        week_end = cursor + timedelta(days=6)
        revenue, orders = by_week.get(key, (0.0, 0))
        weeks.append(
            {
                "week_start": key,
                "week_end": week_end.isoformat(),
                "week_label": cursor.strftime("%d %b"),
                "revenue": round(revenue, 2),
                "orders": orders,
                "avg_order_value": round(revenue / orders, 2) if orders else None,
                "partial_week": cursor < start or week_end > end,
            }
        )
        cursor += timedelta(days=7)

    total_revenue = sum(week["revenue"] for week in weeks)
    total_orders = sum(week["orders"] for week in weeks)
    strongest = max(weeks, key=lambda week: week["revenue"]) if total_revenue else None
    weakest = min(weeks, key=lambda week: week["revenue"]) if total_revenue else None

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "weeks": weeks,
        "totals": {"revenue": round(total_revenue, 2), "orders": total_orders},
        "strongest_week": strongest,
        "weakest_week": weakest,
        "note": "Weeks start on Sunday. The first and last week can be partial because the "
        "window does not align with week boundaries.",
    }


def growth(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)

    # All months for the same non-date filters, so the first window month can
    # still be compared with a month that sits before the selected window.
    all_months = {
        point["period"]: point
        for point in revenue_series(db, filters.without_dates(), "month")
    }

    months: List[Dict] = []
    for key in month_keys(start, end):
        current = all_months.get(key)
        revenue = float(current["revenue"]) if current else 0.0
        orders = int(current["orders"]) if current else 0

        previous_key = _previous_month_key(key)
        previous_point = all_months.get(previous_key)
        previous_revenue = float(previous_point["revenue"]) if previous_point else None
        mom_growth = (
            percent_change(revenue, previous_revenue)
            if previous_revenue is not None and previous_revenue > 0
            else None
        )

        year, month = key.split("-")
        previous_year_key = "{:04d}-{}".format(int(year) - 1, month)
        previous_year_point = all_months.get(previous_year_key)
        previous_year_revenue = (
            float(previous_year_point["revenue"]) if previous_year_point else None
        )
        yoy_growth = (
            percent_change(revenue, previous_year_revenue)
            if previous_year_revenue is not None and previous_year_revenue > 0
            else None
        )

        months.append(
            {
                "month": key,
                "revenue": round(revenue, 2),
                "orders": orders,
                "avg_order_value": round(revenue / orders, 2) if orders else None,
                "previous_month": previous_key,
                "previous_month_revenue": round(previous_revenue, 2)
                if previous_revenue is not None
                else None,
                "mom_growth_pct": round(mom_growth, 2) if mom_growth is not None else None,
                "previous_year_month": previous_year_key,
                "previous_year_revenue": round(previous_year_revenue, 2)
                if previous_year_revenue is not None
                else None,
                "yoy_growth_pct": round(yoy_growth, 2) if yoy_growth is not None else None,
                "partial_month": month_end(date.fromisoformat(key + "-01")) > end,
            }
        )

    current_totals = totals_from_scope(db, scope_subquery(effective))
    previous_filters, previous_start, previous_end = previous_period_filters(db, effective)
    previous_totals = totals_from_scope(db, scope_subquery(previous_filters))

    year_start, year_end = shift_year_range(start, end)
    year_filters = filters.with_dates(year_start, year_end)
    year_totals = totals_from_scope(db, scope_subquery(year_filters))

    summary = {
        "current": {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "revenue": round(current_totals.revenue, 2),
            "orders": current_totals.orders,
        },
        "previous_period": {
            "start": previous_start.isoformat(),
            "end": previous_end.isoformat(),
            "revenue": round(previous_totals.revenue, 2),
            "orders": previous_totals.orders,
            "growth_pct": _rounded_change(current_totals.revenue, previous_totals.revenue),
            "low_base": previous_totals.orders < 10,
        },
        "previous_year": {
            "start": year_start.isoformat(),
            "end": year_end.isoformat(),
            "revenue": round(year_totals.revenue, 2),
            "orders": year_totals.orders,
            "growth_pct": _rounded_change(current_totals.revenue, year_totals.revenue),
            "available": year_totals.orders > 0,
            "low_base": year_totals.orders < 10,
        },
    }

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "months": months,
        "summary": summary,
        "note": "Month-on-month growth needs a previous month with revenue; year-on-year growth "
        "needs the same month from the prior year. Both are null when that comparison is missing "
        "or zero rather than being reported as 0% or 100%.",
    }


def by_weekday(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    scope = scope_subquery(effective)

    weekday_expr = sql_weekday(scope.c.order_date)
    rows = db.execute(
        select(
            weekday_expr,
            func.coalesce(func.sum(scope.c.order_value), 0.0),
            func.count(scope.c.order_id),
        )
        .select_from(scope)
        .group_by(weekday_expr)
    ).all()

    by_index: Dict[int, Tuple[float, int]] = {}
    for sqlite_weekday, revenue, orders in rows:
        if sqlite_weekday is None:
            continue
        # SQLite: 0 = Sunday. Convert to Monday-first (0 = Monday).
        index = (int(sqlite_weekday) + 6) % 7
        by_index[index] = (float(revenue or 0.0), int(orders or 0))

    day_counts = [0] * 7
    for day in iter_days(start, end):
        day_counts[day.weekday()] += 1

    total_revenue = sum(value[0] for value in by_index.values())
    total_orders = sum(value[1] for value in by_index.values())

    weekdays: List[Dict] = []
    for index, name in enumerate(WEEKDAY_NAMES):
        revenue, orders = by_index.get(index, (0.0, 0))
        days = day_counts[index]
        weekdays.append(
            {
                "weekday": name,
                "weekday_number": index + 1,
                "revenue": round(revenue, 2),
                "orders": orders,
                "avg_order_value": round(revenue / orders, 2) if orders else None,
                "days_in_period": days,
                "avg_revenue_per_day": round(revenue / days, 2) if days else None,
                "share_of_revenue_pct": _rounded_pct(revenue, total_revenue),
            }
        )

    weekend_rows = [row for row in weekdays if row["weekday_number"] in (6, 7)]
    weekday_rows = [row for row in weekdays if row["weekday_number"] in (1, 2, 3, 4, 5)]
    weekend_revenue = sum(row["revenue"] for row in weekend_rows)
    weekday_revenue = sum(row["revenue"] for row in weekday_rows)
    weekend_days = sum(row["days_in_period"] for row in weekend_rows)
    weekday_days = sum(row["days_in_period"] for row in weekday_rows)
    weekend_avg = weekend_revenue / weekend_days if weekend_days else None
    weekday_avg = weekday_revenue / weekday_days if weekday_days else None

    best = max(weekdays, key=lambda row: row["revenue"]) if total_revenue else None
    worst = min(weekdays, key=lambda row: row["revenue"]) if total_revenue else None

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "weekdays": weekdays,
        "best_weekday": best,
        "weakest_weekday": worst,
        "weekend_vs_weekday": {
            "weekend": {
                "days": weekend_days,
                "revenue": round(weekend_revenue, 2),
                "orders": sum(row["orders"] for row in weekend_rows),
                "avg_revenue_per_day": round(weekend_avg, 2) if weekend_avg is not None else None,
            },
            "weekday": {
                "days": weekday_days,
                "revenue": round(weekday_revenue, 2),
                "orders": sum(row["orders"] for row in weekday_rows),
                "avg_revenue_per_day": round(weekday_avg, 2) if weekday_avg is not None else None,
            },
            "difference_pct": _rounded_change(weekend_avg, weekday_avg),
            "note": "Weekend is Saturday and Sunday. Differences use revenue per calendar day so "
            "unequal numbers of weekdays and weekend days do not distort the comparison.",
        },
        "note": "Revenue is grouped by the weekday of the order timestamp. Days without orders "
        "are included in the per-day averages.",
    }


def by_hour(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    scope = scope_subquery(effective)

    hour_expr = sql_hour(scope.c.order_date)
    rows = db.execute(
        select(
            hour_expr,
            func.coalesce(func.sum(scope.c.order_value), 0.0),
            func.count(scope.c.order_id),
        )
        .select_from(scope)
        .where(hour_expr.isnot(None))
        .group_by(hour_expr)
    ).all()

    by_hour: Dict[int, Tuple[float, int]] = {}
    for hour, revenue, orders in rows:
        if hour is None:
            continue
        by_hour[int(hour)] = (float(revenue or 0.0), int(orders or 0))

    total_revenue = sum(value[0] for value in by_hour.values())
    total_orders = sum(value[1] for value in by_hour.values())
    all_orders = totals_from_scope(db, scope).orders
    coverage_pct = _rounded_pct(total_orders, all_orders) if all_orders else None

    hours: List[Dict] = []
    for hour in range(24):
        revenue, orders = by_hour.get(hour, (0.0, 0))
        hours.append(
            {
                "hour": hour,
                "label": "{:02d}:00".format(hour),
                "revenue": round(revenue, 2),
                "orders": orders,
                "avg_order_value": round(revenue / orders, 2) if orders else None,
                "share_of_revenue_pct": _rounded_pct(revenue, total_revenue),
            }
        )

    peak = max(hours, key=lambda row: row["revenue"]) if total_revenue else None
    bands: List[Dict] = []
    for label, first, last in TIME_BANDS:
        band_rows = [row for row in hours if first <= row["hour"] <= last]
        band_revenue = sum(row["revenue"] for row in band_rows)
        bands.append(
            {
                "label": label,
                "start_hour": first,
                "end_hour": last,
                "revenue": round(band_revenue, 2),
                "orders": sum(row["orders"] for row in band_rows),
                "share_of_revenue_pct": _rounded_pct(band_revenue, total_revenue),
            }
        )

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "timestamps_available": total_orders > 0,
        "hour_coverage_pct": coverage_pct,
        "hours": hours,
        "peak_hour": peak,
        "time_bands": bands,
        "note": "Order timestamps are stored with a time component, so hourly analysis uses the "
        "recorded hour. "
        + (
            "All completed orders in scope carry a timestamp."
            if coverage_pct is not None and coverage_pct >= 99.9
            else "Some orders have no usable timestamp; coverage is reported above."
        ),
    }


def category_trend(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    scope = scope_subquery(effective)

    rows = db.execute(
        select(
            scope.c.month,
            Product.category,
            func.coalesce(func.sum(OrderItem.line_value), 0.0),
            func.coalesce(func.sum(OrderItem.quantity), 0),
        )
        .select_from(scope)
        .join(OrderItem, OrderItem.order_id == scope.c.order_id)
        .join(Product, Product.product_id == OrderItem.product_id)
        .group_by(scope.c.month, Product.category)
        .order_by(scope.c.month)
    ).all()

    months = month_keys(start, end)
    buckets: Dict[str, Dict] = {}
    for month, category, revenue, units in rows:
        bucket = buckets.setdefault(
            str(category),
            {"category": str(category), "total_revenue": 0.0, "units": 0, "months": {}},
        )
        bucket["months"][str(month)] = {
            "revenue": float(revenue or 0.0),
            "units": int(units or 0),
        }
        bucket["total_revenue"] += float(revenue or 0.0)
        bucket["units"] += int(units or 0)

    total_revenue = sum(bucket["total_revenue"] for bucket in buckets.values())
    categories: List[Dict] = []
    for bucket in sorted(
        buckets.values(), key=lambda item: item["total_revenue"], reverse=True
    ):
        series = [
            {
                "month": month,
                "revenue": round(bucket["months"].get(month, {}).get("revenue", 0.0), 2),
                "units": bucket["months"].get(month, {}).get("units", 0),
            }
            for month in months
        ]
        categories.append(
            {
                "category": bucket["category"],
                "total_revenue": round(bucket["total_revenue"], 2),
                "units": bucket["units"],
                "share_of_revenue_pct": _rounded_pct(bucket["total_revenue"], total_revenue),
                "months": series,
            }
        )

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "months": months,
        "categories": categories,
        "note": "Category revenue is item-level (order_item.line_value) and therefore differs "
        "from order-level net revenue, which uses the post-discount order value.",
    }


def previous_period_category_totals(db: Session, filters: Filters) -> List[Dict]:
    previous_filters, _, _ = previous_period_filters(db, filters)
    return category_totals(db, previous_filters)


def _rounded_change(current: Optional[float], previous: Optional[float]) -> Optional[float]:
    if current is None or previous is None:
        return None
    value = percent_change(current, previous)
    return round(value, 2) if value is not None else None


def _rounded_pct(part: Optional[float], whole: Optional[float]) -> Optional[float]:
    value = safe_pct(part, whole)
    return round(value, 2) if value is not None else None
