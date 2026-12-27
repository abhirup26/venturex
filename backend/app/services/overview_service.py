"""Dashboard-level aggregates: KPIs, trends, city and category performance."""

from datetime import date
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from app.analytics.customers import activity_totals, retention_summary
from app.analytics.financials import snapshot
from app.analytics.metrics import percent_change, safe_pct
from app.analytics.queries import (
    category_totals,
    city_totals,
    cogs_by_city,
    fill_periods,
    revenue_series,
)
from app.core.errors import InvalidParameterError
from app.services.filters import Filters
from app.services.scope import (
    comparison_filters,
    data_range,
    delivery_from_scope,
    discount_spend_from_scope,
    scope_subquery,
    totals_from_scope,
)



def _kpi(
    kpi_id: str,
    label: str,
    value: Optional[float],
    fmt: str = "number",
    suffix: Optional[str] = None,
    note: Optional[str] = None,
) -> Dict:
    return {
        "id": kpi_id,
        "label": label,
        "value": None if value is None else round(value, 2),
        "format": fmt,
        "suffix": suffix,
        "available": value is not None,
        "note": note,
    }


def kpis(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    scope = scope_subquery(effective)
    totals = totals_from_scope(db, scope)
    financials = snapshot(db, effective)
    customers = activity_totals(db, effective)
    retention = retention_summary(db, effective)

    measured_filters, previous_filters, basis = comparison_filters(db, effective)
    previous_start = previous_filters.start_date or start
    previous_end = previous_filters.end_date or end
    previous_totals = totals_from_scope(db, scope_subquery(previous_filters))
    growth = percent_change(
        totals_from_scope(db, scope_subquery(measured_filters)).revenue,
        previous_totals.revenue,
    )
    halves = basis == "window_halves"

    growth_note: Optional[str] = (
        "No earlier data exists, so this compares the second half of the period "
        "with the first half."
        if halves
        else None
    )
    retention_note: Optional[str] = (
        "Compared with the first half of the selected period; the dataset has no earlier window."
        if halves
        else None
    )
    if growth is None:
        growth_note = "No comparable window in the dataset."
    if retention["retention_rate_pct"] is None:
        retention_note = "No comparable window in the dataset."

    discount = discount_spend_from_scope(db, scope)
    delivery = delivery_from_scope(db, scope)

    status = filters.order_status
    orders_label = (
        "Completed orders"
        if status == "completed"
        else "Orders (all statuses)"
        if status == "all"
        else f"{status.title()} orders"
    )
    order_basis = (
        "completed, non-returned orders"
        if status == "completed"
        else "all non-returned orders"
        if status == "all"
        else f"{status} orders, non-returned"
    )
    metrics = [
        _kpi("total_revenue", "Net revenue", totals.revenue, "currency"),
        _kpi("total_orders", orders_label, totals.orders, "number"),
        _kpi("avg_order_value", "Average order value", totals.avg_order_value, "currency"),
        _kpi("gross_profit", "Gross profit", financials["gross_profit"], "currency"),
        _kpi("gross_margin", "Gross margin", financials["gross_margin_pct"], "percent", "%"),
        _kpi(
            "contribution_profit",
            "Contribution profit",
            financials["contribution_profit"],
            "currency",
        ),
        _kpi(
            "contribution_margin",
            "Contribution margin",
            financials["contribution_margin_pct"],
            "percent",
            "%",
        ),
        _kpi("active_customers", "Active customers", float(customers["active_customers"]), "number"),
        _kpi(
            "repeat_purchase_rate",
            "Repeat purchase rate",
            customers["repeat_purchase_rate_pct"],
            "percent",
            "%",
        ),
        _kpi(
            "retention_rate",
            "Retention rate",
            retention["retention_rate_pct"],
            "percent",
            "%",
            note=retention_note,
        ),
        _kpi(
            "revenue_growth",
            "Revenue growth",
            growth,
            "percent",
            "%",
            note=growth_note,
        ),
        _kpi("discount_spend", "Discount spend", discount, "currency"),
        _kpi("delivery_cost", "Delivery cost", delivery.cost, "currency"),
    ]

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "kpis": metrics,
        "comparison": {
            "previous_period": {
                "start": previous_start.isoformat(),
                "end": previous_end.isoformat(),
            },
            "previous_revenue": round(previous_totals.revenue, 2),
            "previous_orders": previous_totals.orders,
            "revenue_growth_pct": round(growth, 2) if growth is not None else None,
            "basis": basis,
        },
        "order_basis": order_basis,
        "financial_definitions": {
            "gross_profit": "net revenue - COGS (order_item.line_cost)",
            "contribution_profit": "gross profit - delivery cost",
            "gross_margin": "gross profit / net revenue * 100",
        },
    }


def revenue_trend(db: Session, filters: Filters, granularity: str = "month") -> Dict:
    if granularity not in ("day", "week", "month"):
        raise InvalidParameterError("'granularity' must be one of day, week, month.")
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    series = fill_periods(revenue_series(db, effective, granularity), start, end, granularity)
    return {
        "granularity": granularity,
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "points": series,
        "totals": {
            "revenue": round(sum(point["revenue"] for point in series), 2),
            "orders": sum(point["orders"] for point in series),
        },
    }


def city_performance(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    rows = city_totals(db, effective)
    cogs_by_city = cogs_by_city_map(db, effective)
    for row in rows:
        cogs = cogs_by_city.get(row["city_id"], 0.0)
        gross = row["revenue"] - cogs
        row["cogs"] = round(cogs, 2)
        row["gross_profit"] = round(gross, 2)
        row["gross_margin_pct"] = (
            round(safe_pct(gross, row["revenue"]), 2) if row["revenue"] else None
        )
    return {"period": _period(start, end), "cities": rows}


def cogs_by_city_map(db: Session, filters: Filters) -> Dict[int, float]:
    return cogs_by_city(db, filters)


def category_performance(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    rows = category_totals(db, effective)
    return {
        "period": _period(start, end),
        "categories": rows,
        "note": "Category revenue is item-level (order_item.line_value) so category shares add up to 100%.",
    }


def _period(start: date, end: date) -> Dict[str, str]:
    return {"start": start.isoformat(), "end": end.isoformat()}
