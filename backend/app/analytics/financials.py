"""
Financial snapshot and the accounting definitions behind it.

Definitions (used by /overview, /revenue and /finance):

* Net revenue      = SUM(orders.order_value) for completed, non-returned orders
                     (order_value is the post-discount amount charged).
* COGS             = SUM(order_item.line_cost) for those same orders, summed
                     once per line item.
* Gross profit     = Net revenue - COGS
* Gross margin %   = Gross profit / Net revenue * 100
* Delivery cost    = SUM(delivery.delivery_cost) for those orders (one row per order).
* Contribution profit = Gross profit - Delivery cost
* Contribution margin % = Contribution profit / Net revenue * 100
* Operating expenses = SUM(expense.amount) recorded inside the window.
* Net profit       = Gross profit - Operating expenses
* Net margin %     = Net profit / Net revenue * 100

Operating expenses are reported separately and are never subtracted twice:
they are not part of COGS or of contribution profit.

Expense coverage rule (the demo expense table covers 2024 while orders cover
late 2025 – 2026): expense-based metrics are only computed when operating
expense records overlap the requested window. With no overlap,
``operating_expenses``, ``net_profit`` and ``net_margin_pct`` are ``null`` and
``expense_data_status`` is ``"unavailable"`` — zero is never assumed. With
partial overlap the values are returned but flagged ``"partial"`` with a
coverage percentage, so understatement is visible.
"""

from datetime import date
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.analytics.metrics import safe_pct
from app.analytics.queries import expense_data_coverage, expense_totals
from app.services.filters import Filters
from app.services.scope import (
    cogs_from_scope,
    data_range,
    delivery_from_scope,
    scope_subquery,
    totals_from_scope,
)


def snapshot(db: Session, filters: Filters) -> Dict[str, Any]:
    if filters.start_date is None or filters.end_date is None:
        start, end = data_range(db, filters)
        filters = filters.with_dates(start, end)
    else:
        start, end = filters.start_date, filters.end_date

    scope = scope_subquery(filters)
    totals = totals_from_scope(db, scope)
    cogs = cogs_from_scope(db, scope, filters.category)
    delivery = delivery_from_scope(db, scope)
    expenses = expense_totals(db, filters)
    coverage = expense_data_coverage(db, start, end)

    gross = totals.revenue - cogs
    contribution = gross - delivery.cost

    if coverage["status"] == "unavailable":
        operating_expenses: Optional[float] = None
        fixed_expenses: Optional[float] = None
        variable_expenses: Optional[float] = None
        net_profit: Optional[float] = None
        net_margin_pct: Optional[float] = None
    else:
        operating_expenses = round(expenses["total"], 2)
        fixed_expenses = round(expenses["fixed"], 2)
        variable_expenses = round(expenses["variable"], 2)
        net_profit = round(gross - expenses["total"], 2)
        net_margin_pct = _round_pct(safe_pct(gross - expenses["total"], totals.revenue))

    return {
        "revenue": round(totals.revenue, 2),
        "orders": totals.orders,
        "cogs": round(cogs, 2),
        "gross_profit": round(gross, 2),
        "gross_margin_pct": _round_pct(safe_pct(gross, totals.revenue)),
        "delivery_cost": round(delivery.cost, 2),
        "delivery_fee_collected": round(delivery.fee, 2),
        "contribution_profit": round(contribution, 2),
        "contribution_margin_pct": _round_pct(safe_pct(contribution, totals.revenue)),
        "operating_expenses": operating_expenses,
        "fixed_expenses": fixed_expenses,
        "variable_expenses": variable_expenses,
        "net_profit": net_profit,
        "net_margin_pct": net_margin_pct,
        "expense_records": expenses["count"],
        "expense_data_status": coverage["status"],
        "expense_coverage_pct": coverage["coverage_pct"],
        "expense_coverage": coverage,
    }


def _round_pct(value: Optional[float]) -> Optional[float]:
    return None if value is None else round(value, 2)
