"""
Finance analytics: P&L summary, monthly profitability and operating expenses.

Honesty rule for operating expenses: the Part 2 demo expense table covers
2024 only, while orders span late 2025 – 2026. Expense-based metrics are
therefore computed only where expense records overlap the requested window:

* ``unavailable`` — no overlap: operating expenses, net profit and net margin
  are ``null`` (never assumed zero) and a warning explains why.
* ``partial`` — some overlap: recorded expenses are used, with the coverage
  percentage and dates exposed so the understatement is visible.
* ``complete`` — the whole window is covered by the expense date range.
"""

from datetime import date
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.financials import snapshot
from app.analytics.metrics import safe_pct
from app.analytics.queries import (
    expense_data_coverage,
    expense_rows,
    fill_periods,
    monthly_cogs,
    revenue_series,
)
from app.database.sa_models import Delivery, Order
from app.services.filters import Filters
from app.services.scope import (
    data_range,
    discount_spend_from_scope,
    scope_subquery,
    totals_from_scope,
)
from app.utils.dates import month_end, month_start
from app.utils.sql_compat import sql_date

UNKNOWN_EXPENSE_NOTE = (
    "Operating expenses are unavailable for this window, so net profit and net margin "
    "are null rather than assumed equal to gross profit."
)


def summary(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    financials = snapshot(db, effective)

    rows = expense_rows(db, effective)
    by_category: Dict[str, Dict] = {}
    for row in rows:
        bucket = by_category.setdefault(
            row["category"],
            {"category": row["category"], "amount": 0.0, "records": 0, "is_fixed": row["is_fixed"]},
        )
        bucket["amount"] += row["amount"]
        bucket["records"] += 1

    expenses = sorted(by_category.values(), key=lambda item: item["amount"], reverse=True)
    for item in expenses:
        item["amount"] = round(item["amount"], 2)

    coverage = financials["expense_coverage"]
    status = financials["expense_data_status"]

    # Top-line transparency: gross sales, discounts and excluded returns.
    scope = scope_subquery(effective)
    discounts = discount_spend_from_scope(db, scope)
    refunds = _refunds(db, effective)
    gross_sales = round(financials["revenue"] + discounts, 2)

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "expense_data_status": status,
        "expense_coverage_pct": financials["expense_coverage_pct"],
        "revenue": financials["revenue"],
        "gross_sales": gross_sales,
        "discounts": round(discounts, 2),
        "refunds": refunds,
        "cogs": financials["cogs"],
        "gross_profit": financials["gross_profit"],
        "gross_margin_pct": financials["gross_margin_pct"],
        "delivery_cost": financials["delivery_cost"],
        "contribution_profit": financials["contribution_profit"],
        "contribution_margin_pct": financials["contribution_margin_pct"],
        "operating_expenses": financials["operating_expenses"],
        "fixed_expenses": financials["fixed_expenses"],
        "variable_expenses": financials["variable_expenses"],
        "net_profit": financials["net_profit"],
        "net_margin_pct": financials["net_margin_pct"],
        "net_profit_available": financials["net_profit"] is not None,
        "expense_records": financials["expense_records"],
        "expense_coverage": coverage,
        "expenses_by_category": expenses,
        "definitions": {
            "revenue": "SUM(orders.order_value) for completed, non-returned orders (post-discount amount charged)",
            "gross_sales": "net revenue + recorded discount amounts for the same scoped orders",
            "discounts": "SUM(discount_usage.discount_applied) for completed, non-returned orders",
            "refunds": "SUM(order_value) for returned orders in the window; excluded from net revenue, shown for transparency",
            "cogs": "SUM(order_item.line_cost) for those orders",
            "gross_profit": "net revenue - COGS",
            "gross_margin_pct": "gross profit / net revenue * 100",
            "contribution_profit": "gross profit - delivery cost",
            "contribution_margin_pct": "contribution profit / net revenue * 100",
            "operating_expenses": "SUM(expense.amount) recorded inside the window; null when no expense record overlaps it",
            "net_profit": "gross profit - operating expenses; null when operating expenses are unavailable",
            "net_margin_pct": "net profit / net revenue * 100; null when operating expenses are unavailable",
        },
        "warnings": coverage_warnings(start, end, coverage),
    }


def profitability(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)

    revenue_points = fill_periods(revenue_series(db, effective, "month"), start, end, "month")
    cogs_by_month = monthly_cogs(db, effective)
    coverage = expense_data_coverage(db, start, end)

    expenses_by_month: Dict[str, Dict[str, float]] = {}
    for row in expense_rows(db, effective):
        bucket = expenses_by_month.setdefault(row["month"], {"fixed": 0.0, "variable": 0.0})
        bucket["fixed" if row["is_fixed"] else "variable"] += row["amount"]

    months: List[Dict] = []
    for point in revenue_points:
        month = point["period"]
        revenue = point["revenue"]
        cogs = cogs_by_month.get(month, 0.0)
        gross = revenue - cogs

        expense_available = _month_has_expense_data(month, coverage)
        if expense_available:
            expenses = expenses_by_month.get(month, {"fixed": 0.0, "variable": 0.0})
            opex: Optional[float] = round(expenses["fixed"] + expenses["variable"], 2)
            fixed: Optional[float] = round(expenses["fixed"], 2)
            variable: Optional[float] = round(expenses["variable"], 2)
            net: Optional[float] = round(gross - (opex or 0.0), 2)
            net_margin = _pct(net, revenue)
        else:
            opex = fixed = variable = net = net_margin = None

        months.append(
            {
                "month": month,
                "revenue": round(revenue, 2),
                "orders": point["orders"],
                "cogs": round(cogs, 2),
                "gross_profit": round(gross, 2),
                "gross_margin_pct": _pct(gross, revenue),
                "expense_data_available": expense_available,
                "operating_expenses": opex,
                "fixed_expenses": fixed,
                "variable_expenses": variable,
                "net_profit": net,
                "net_margin_pct": net_margin,
            }
        )

    covered_months = [month for month in months if month["expense_data_available"]]
    totals = {
        "revenue": round(sum(month["revenue"] for month in months), 2),
        "cogs": round(sum(month["cogs"] for month in months), 2),
        "gross_profit": round(sum(month["gross_profit"] for month in months), 2),
        "operating_expenses": round(
            sum(month["operating_expenses"] or 0.0 for month in covered_months), 2
        )
        if covered_months
        else None,
        "net_profit": round(sum(month["net_profit"] or 0.0 for month in covered_months), 2)
        if covered_months
        else None,
        "months_with_expense_data": len(covered_months),
        "months_total": len(months),
    }

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "expense_data_status": coverage["status"],
        "expense_coverage_pct": coverage["coverage_pct"],
        "months": months,
        "totals": totals,
        "expense_coverage": coverage,
        "warnings": coverage_warnings(start, end, coverage),
        "note": "Delivery cost is part of contribution profit on /api/finance/summary; monthly rows show "
        "gross profit, operating expenses and net profit. Months without expense coverage report null "
        "expenses and null net profit.",
    }


def monthly_expenses(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    rows = expense_rows(db, effective)
    coverage = expense_data_coverage(db, start, end)

    by_month: Dict[str, Dict] = {}
    for row in rows:
        bucket = by_month.setdefault(
            row["month"],
            {"month": row["month"], "fixed": 0.0, "variable": 0.0, "categories": {}},
        )
        bucket["fixed" if row["is_fixed"] else "variable"] += row["amount"]
        category = bucket["categories"].setdefault(
            row["category"], {"category": row["category"], "is_fixed": row["is_fixed"], "amount": 0.0}
        )
        category["amount"] += row["amount"]

    months: List[Dict] = []
    for month in sorted(by_month):
        bucket = by_month[month]
        categories = sorted(bucket["categories"].values(), key=lambda item: item["amount"], reverse=True)
        for category in categories:
            category["amount"] = round(category["amount"], 2)
        months.append(
            {
                "month": month,
                "fixed": round(bucket["fixed"], 2),
                "variable": round(bucket["variable"], 2),
                "total": round(bucket["fixed"] + bucket["variable"], 2),
                "categories": categories,
            }
        )

    status = coverage["status"]
    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "expense_data_status": status,
        "expense_coverage_pct": coverage["coverage_pct"],
        "months": months,
        "total_expenses": None
        if status == "unavailable"
        else round(sum(month["total"] for month in months), 2),
        "expense_coverage": coverage,
        "warnings": coverage_warnings(start, end, coverage),
    }


def coverage_warnings(start: date, end: date, coverage: Dict) -> List[str]:
    status = coverage.get("status")
    available_from = coverage.get("expenses_available_from")
    available_to = coverage.get("expenses_available_to")

    if status == "unavailable":
        if not available_from or not available_to:
            return [
                "No operating-expense records exist. Operating expenses, net profit and net margin "
                "are null rather than assumed zero."
            ]
        return [
            f"No operating-expense records overlap {start.isoformat()} to {end.isoformat()} "
            f"(expense data covers {available_from} to {available_to}). Operating expenses, net profit "
            "and net margin are null rather than assumed zero."
        ]

    if status == "partial":
        return [
            f"Operating-expense records cover only {coverage['overlap_start']} to "
            f"{coverage['overlap_end']} of the requested window "
            f"({coverage['coverage_pct']}% of days). Operating expenses and net profit include "
            "recorded expenses only and may understate the full period."
        ]

    return []


def _month_has_expense_data(month: str, coverage: Dict) -> bool:
    if coverage["status"] == "unavailable":
        return False
    overlap_start = date.fromisoformat(coverage["overlap_start"])
    overlap_end = date.fromisoformat(coverage["overlap_end"])
    current_start = month_start(date.fromisoformat(f"{month}-01"))
    current_end = month_end(current_start)
    return not (current_end < overlap_start or current_start > overlap_end)


def _pct(part: Optional[float], whole: float):
    value = safe_pct(part, whole)
    return round(value, 2) if value is not None else None


def expense_by_category(db: Session, filters: Filters) -> List[Dict]:
    """Raw category totals (kept separate for reuse by future reports)."""
    rows = db.execute(
        select(Expense.category, func.coalesce(func.sum(Expense.amount), 0.0), func.count(Expense.id))
        .group_by(Expense.category)
        .order_by(func.coalesce(func.sum(Expense.amount), 0.0).desc())
    ).all()
    return [
        {"category": category, "amount": round(float(amount or 0.0), 2), "records": int(records or 0)}
        for category, amount, records in rows
    ]


# ------------------------------------------------------------------- helpers

def _refunds(db: Session, filters: Filters) -> float:
    """SUM(order_value) for returned orders in the effective window.

    Returned orders are excluded from net revenue; this figure is reported for
    transparency as "Refunds / Returns", not netted against revenue.
    """
    stmt = select(func.coalesce(func.sum(Order.order_value), 0.0)).where(Order.is_return == 1)
    if filters.start_date:
        stmt = stmt.where(sql_date(Order.order_date) >= filters.start_date.isoformat())
    if filters.end_date:
        stmt = stmt.where(sql_date(Order.order_date) <= filters.end_date.isoformat())
    if filters.city_id is not None:
        stmt = stmt.where(Order.city_id == filters.city_id)
    if filters.category is not None:
        from app.services.scope import category_order_ids

        stmt = stmt.where(Order.order_id.in_(category_order_ids(filters.category)))
    return float(db.execute(stmt).scalar() or 0.0)


def _scope_totals(db: Session, filters: Filters):
    """Reused by breakdown / scenario / insights: revenue, orders, discounts."""
    scope = scope_subquery(filters)
    totals = totals_from_scope(db, scope)
    discounts = discount_spend_from_scope(db, scope)
    return totals, discounts


# ------------------------------------------------------------------- P&L breakdown

def profitability_breakdown(db: Session, filters: Filters) -> Dict:
    """Full P&L with gross sales, discounts, refunds and every intermediate line.

    Net Revenue    = Gross Sales - Discounts - Refunds
    Gross Profit  = Net Revenue - COGS
    Gross Margin  = Gross Profit / Net Revenue * 100
    Contribution  = Gross Profit - Delivery cost
    Contribution Margin = Contribution / Net Revenue * 100
    Operating Expenses  = SUM(expense.amount) in window (fixed + variable)
    Operating Result    = Gross Profit - Operating Expenses (only when expenses exist)

    Discounts are already reflected in order_value (post-discount), so they are
    shown as a transparency line between gross sales and net revenue, not
    subtracted twice.
    """
    from app.analytics.financials import snapshot
    from app.services.scope import delivery_from_scope

    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    financials = snapshot(db, effective)
    coverage = financials["expense_data_status"]

    totals, discounts = _scope_totals(db, effective)
    refunds = _refunds(db, effective)
    delivery = delivery_from_scope(db, scope_subquery(effective))

    gross_sales = round(totals.revenue + discounts, 2)
    net_revenue = round(totals.revenue, 2)
    cogs = financials["cogs"]
    gross_profit = financials["gross_profit"]
    gross_margin = financials["gross_margin_pct"]
    contribution = financials["contribution_profit"]
    contribution_margin = financials["contribution_margin_pct"]

    if coverage == "unavailable":
        operating_expenses = None
        fixed_expenses = None
        variable_expenses = None
        operating_result = None
        net_profit = None
        net_margin = None
    else:
        operating_expenses = financials["operating_expenses"]
        fixed_expenses = financials["fixed_expenses"]
        variable_expenses = financials["variable_expenses"]
        net_profit = financials["net_profit"]
        net_margin = financials["net_margin_pct"]
        operating_result = round(gross_profit - operating_expenses, 2)

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "revenue": net_revenue,
        "gross_sales": gross_sales,
        "discounts": round(discounts, 2),
        "refunds": round(refunds, 2),
        "cogs": cogs,
        "gross_profit": gross_profit,
        "gross_margin_pct": gross_margin,
        "delivery_cost": round(delivery.cost, 2),
        "contribution_profit": contribution,
        "contribution_margin_pct": contribution_margin,
        "operating_expenses": operating_expenses,
        "fixed_expenses": fixed_expenses,
        "variable_expenses": variable_expenses,
        "net_profit": net_profit,
        "net_margin_pct": net_margin,
        "operating_result": operating_result,
        "expense_data_status": coverage,
        "expense_coverage_pct": financials["expense_coverage_pct"],
        "expense_coverage": financials["expense_coverage"],
        "definitions": {
            "revenue": "SUM(orders.order_value) for completed, non-returned orders (post-discount amount charged)",
            "gross_sales": "net revenue + recorded discount amounts for the same scoped orders",
            "discounts": "SUM(discount_usage.discount_applied) for completed, non-returned orders",
            "refunds": "SUM(order_value) for returned orders in the window; excluded from net revenue, shown for transparency",
            "cogs": "SUM(order_item.line_cost) for completed, non-returned orders",
            "gross_profit": "net revenue - COGS",
            "gross_margin_pct": "gross profit / net revenue * 100",
            "delivery_cost": "SUM(delivery.delivery_cost) for completed, non-returned orders",
            "contribution_profit": "gross profit - delivery cost",
            "contribution_margin_pct": "contribution profit / net revenue * 100",
            "operating_expenses": "SUM(expense.amount) recorded inside the window; null when no expense record overlaps it",
            "operating_result": "gross profit - operating expenses; null when operating expenses are unavailable",
            "net_profit": "gross profit - operating expenses; null when operating expenses are unavailable",
            "net_margin_pct": "net profit / net revenue * 100; null when operating expenses are unavailable",
        },
        "warnings": coverage_warnings(start, end, financials["expense_coverage"]),
    }


# ------------------------------------------------------------------- expenses by category (endpoint)

def expenses_by_category_endpoint(db: Session, filters: Filters) -> Dict:
    """Operating expenses grouped by category with fixed/variable and share."""
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    rows = expense_rows(db, effective)
    coverage = expense_data_coverage(db, start, end)

    by_category: Dict[str, Dict] = {}
    total = 0.0
    for row in rows:
        bucket = by_category.setdefault(
            row["category"],
            {
                "category": row["category"],
                "amount": 0.0,
                "records": 0,
                "is_fixed": row["is_fixed"],
                "share_of_expenses_pct": None,
            },
        )
        bucket["amount"] += row["amount"]
        bucket["records"] += 1
        total += row["amount"]

    categories = sorted(by_category.values(), key=lambda item: item["amount"], reverse=True)
    for item in categories:
        item["amount"] = round(item["amount"], 2)
        item["share_of_expenses_pct"] = (
            round(safe_pct(item["amount"], total), 2) if total else None
        )

    status = coverage["status"]
    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "expense_data_status": status,
        "expense_coverage_pct": coverage["coverage_pct"],
        "expense_coverage": coverage,
        "total_expenses": None if status == "unavailable" else round(total, 2),
        "categories": categories,
        "warnings": coverage_warnings(start, end, coverage),
    }


# ------------------------------------------------------------------- city profitability

def city_profitability(db: Session, filters: Filters) -> Dict:
    """Per-city contribution economics.

    Cities are compared on metrics the dataset can support:
      revenue, cogs, delivery_cost, other_variable_costs (= delivery only;
      expenses have no city link), contribution_profit, contribution_margin.

    Operating expenses are NOT allocated to cities (no city column in expense),
    so operating_result is not reliably calculable per city and is null.
    """
    from app.analytics.queries import city_totals, cogs_by_city

    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    coverage = expense_data_coverage(db, start, end)

    rows = city_totals(db, effective)
    cogs_map = cogs_by_city(db, effective)

    # Delivery cost per city (from delivery table, joined to scoped orders).
    scope = scope_subquery(effective)
    delivery_rows = db.execute(
        select(
            scope.c.city_id,
            func.coalesce(func.sum(Delivery.delivery_cost), 0.0),
            func.count(Delivery.order_id),
        )
        .select_from(scope)
        .join(Delivery, Delivery.order_id == scope.c.order_id)
        .group_by(scope.c.city_id)
    ).all()
    delivery_map = {int(cid): float(cost or 0.0) for cid, cost, _ in delivery_rows}

    cities: List[Dict] = []
    for row in rows:
        cid = row["city_id"]
        revenue = row["revenue"]
        cogs = cogs_map.get(cid, 0.0)
        delivery_cost = delivery_map.get(cid, 0.0)
        other_variable = delivery_cost  # expenses not city-linked
        contribution = revenue - cogs - delivery_cost
        margin = safe_pct(contribution, revenue)
        cities.append(
            {
                "city_id": cid,
                "city_code": row["city_code"],
                "city": row["city"],
                "revenue": round(revenue, 2),
                "cogs": round(cogs, 2),
                "delivery_cost": round(delivery_cost, 2),
                "other_variable_costs": round(other_variable, 2),
                "contribution_profit": round(contribution, 2),
                "contribution_margin_pct": round(margin, 2) if margin is not None else None,
                "operating_expenses": None,
                "operating_result": None,
                "note": (
                    "Operating expenses are not allocated to cities (expense records have no city link), "
                    "so operating result is not reliably calculable per city."
                ),
            }
        )

    cities.sort(key=lambda r: r["contribution_profit"], reverse=True)

    total_revenue = round(sum(c["revenue"] for c in cities), 2)
    total_contribution = round(sum(c["contribution_profit"] for c in cities), 2)
    total_delivery = round(sum(c["delivery_cost"] for c in cities), 2)

    highest_profit = cities[0] if cities else None
    lowest_profit = cities[-1] if cities else None
    by_margin = sorted(
        [c for c in cities if c["contribution_margin_pct"] is not None],
        key=lambda c: c["contribution_margin_pct"],
        reverse=True,
    )
    highest_margin = by_margin[0] if by_margin else None

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "expense_data_status": coverage["status"],
        "expense_coverage_pct": coverage["coverage_pct"],
        "expense_coverage": coverage,
        "cities": cities,
        "totals": {
            "revenue": total_revenue,
            "cogs": round(sum(c["cogs"] for c in cities), 2),
            "delivery_cost": total_delivery,
            "contribution_profit": total_contribution,
            "operating_expenses": None,
            "operating_result": None,
        },
        "highlights": {
            "highest_contribution_profit_city": (
                {"city": highest_profit["city"], "contribution_profit": highest_profit["contribution_profit"]}
                if highest_profit
                else None
            ),
            "highest_contribution_margin_city": (
                {"city": highest_margin["city"], "contribution_margin_pct": highest_margin["contribution_margin_pct"]}
                if highest_margin
                else None
            ),
            "lowest_contribution_profit_city": (
                {"city": lowest_profit["city"], "contribution_profit": lowest_profit["contribution_profit"]}
                if lowest_profit
                else None
            ),
        },
        "definitions": {
            "revenue": "SUM(orders.order_value) for completed, non-returned orders per city",
            "cogs": "SUM(order_item.line_cost) for those orders per city",
            "delivery_cost": "SUM(delivery.delivery_cost) for those orders per city",
            "other_variable_costs": "delivery cost only; operating expenses have no city link and are not allocated",
            "contribution_profit": "revenue - COGS - delivery cost",
            "contribution_margin_pct": "contribution profit / revenue * 100",
            "operating_expenses": None,
            "operating_result": None,
        },
        "warnings": coverage_warnings(start, end, coverage),
    }


# ------------------------------------------------------------------- break-even

def break_even(db: Session, filters: Filters, aov: float, variable_per_order: float, fixed_costs: float, expected_orders: int) -> Dict:
    """Break-even from user-adjusted assumptions.

    Contribution per Order = AOV - Variable cost per order
    Contribution Margin Ratio = Contribution per Order / AOV
    Break-even Orders = Fixed Costs / Contribution per Order
    Break-even Revenue = Fixed Costs / Contribution Margin Ratio

    Zero or negative contribution margin is handled safely (null break-even,
    with a clear reason). These are scenario estimates, not accounting results.
    """
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    totals, discounts = _scope_totals(db, effective)

    cpo = aov - variable_per_order
    cmr = cpo / aov if aov else None
    be_orders = None
    be_revenue = None
    if cpo is not None and cpo > 0 and fixed_costs > 0:
        be_orders = fixed_costs / cpo
        be_revenue = fixed_costs / cmr if cmr else None
    elif fixed_costs == 0:
        be_orders = 0.0
        be_revenue = 0.0

    expected_revenue = aov * expected_orders
    surplus_orders = expected_orders - (be_orders or 0.0)
    surplus_revenue = expected_revenue - (be_revenue or 0.0)

    return {
        "baseline": {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "average_order_value": round(aov, 2),
            "variable_cost_per_order": round(variable_per_order, 2),
            "fixed_costs": round(fixed_costs, 2),
            "expected_monthly_orders": expected_orders,
            "contribution_per_order": round(cpo, 2),
            "contribution_margin_ratio": round(cmr, 4) if cmr is not None else None,
            "actual_aov": round(totals.avg_order_value, 2) if totals.avg_order_value is not None else None,
            "actual_revenue": round(totals.revenue, 2),
            "actual_orders": totals.orders,
        },
        "current": {
            "contribution_per_order": round(cpo, 2),
            "contribution_margin_ratio": round(cmr, 4) if cmr is not None else None,
            "break_even_orders": round(be_orders, 1) if be_orders is not None else None,
            "break_even_revenue": round(be_revenue, 2) if be_revenue is not None else None,
            "expected_monthly_revenue": round(expected_revenue, 2),
            "surplus_orders": round(surplus_orders, 1),
            "surplus_revenue": round(surplus_revenue, 2),
            "reason": (
                None
                if cpo is not None and cpo >= 0
                else "Contribution per order is zero or negative, so break-even is not meaningful."
            ),
        },
        "note": "Scenario estimate from user-adjusted inputs, not an accounting result. Actual AOV and revenue are shown for reference only.",
    }


# ------------------------------------------------------------------- scenario

def scenario(db: Session, filters: Filters, selling_price_pct: float, order_volume_pct: float, delivery_cost_pct: float, discount_pct: float, operating_expense_pct: float) -> Dict:
    """Interactive scenario simulator.

    Baseline = actual snapshot for the window.
    Scenarios adjust revenue, discounts, delivery cost and operating expenses;
    COGS is held at the baseline (product costs are not changed by these levers).

    Revenue            = baseline_revenue * selling_price_pct * order_volume_pct
    Discounts          = baseline_discounts * discount_pct
    Gross Profit       = revenue - baseline_cogs
    Delivery cost      = baseline_delivery_cost * delivery_cost_pct
    Contribution profit = gross_profit - delivery_cost
    Contribution margin = contribution / revenue * 100
    Operating expenses  = baseline_opex * operating_expense_pct (null if baseline null)
    Break-even orders   = fixed_costs / contribution_per_order (only if fixed_costs > 0 and positive contribution)
    """
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    financials = snapshot(db, effective)
    totals, discounts = _scope_totals(db, effective)
    delivery = financials["delivery_cost"]
    baseline_opex = financials["operating_expenses"]

    baseline_revenue = totals.revenue
    baseline_cogs = financials["cogs"]
    baseline_discounts = discounts

    revenue = baseline_revenue * selling_price_pct * order_volume_pct
    gross_profit = revenue - baseline_cogs
    delivery_cost = delivery * delivery_cost_pct
    contribution = gross_profit - delivery_cost
    contribution_margin = (contribution / revenue * 100) if revenue else None
    operating_expenses = round(baseline_opex * operating_expense_pct, 2) if baseline_opex is not None else None

    # Break-even under scenario: use scenario contribution per order.
    actual_orders = totals.orders
    cpo = (contribution / actual_orders) if actual_orders else None
    be_orders = None
    if cpo is not None and cpo > 0 and baseline_opex is not None and baseline_opex > 0:
        be_orders = baseline_opex / cpo
    elif baseline_opex == 0:
        be_orders = 0.0

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "baseline": {
            "revenue": round(baseline_revenue, 2),
            "discounts": round(baseline_discounts, 2),
            "cogs": round(baseline_cogs, 2),
            "gross_profit": round(baseline_revenue - baseline_cogs, 2),
            "delivery_cost": round(delivery, 2),
            "contribution_profit": round(financials["contribution_profit"], 2),
            "contribution_margin_pct": financials["contribution_margin_pct"],
            "operating_expenses": baseline_opex,
            "actual_orders": actual_orders,
        },
        "scenario": {
            "revenue": round(revenue, 2),
            "discounts": round(discounts * discount_pct, 2),
            "gross_profit": round(gross_profit, 2),
            "delivery_cost": round(delivery_cost, 2),
            "contribution_profit": round(contribution, 2),
            "contribution_margin_pct": round(contribution_margin, 2) if contribution_margin is not None else None,
            "operating_expenses": operating_expenses,
            "break_even_orders": round(be_orders, 1) if be_orders is not None else None,
        },
        "formulas": {
            "revenue": "baseline_revenue * selling_price_pct * order_volume_pct",
            "discounts": "baseline_discounts * discount_pct",
            "gross_profit": "revenue - baseline_cogs (COGS held at baseline)",
            "delivery_cost": "baseline_delivery_cost * delivery_cost_pct",
            "contribution_profit": "gross_profit - delivery_cost",
            "contribution_margin_pct": "contribution_profit / revenue * 100",
            "operating_expenses": "baseline_operating_expenses * operating_expense_pct",
            "break_even_orders": "baseline_operating_expenses / scenario_contribution_per_order (null when operating expenses are unavailable for the window)",
        },
        "note": "Scenario estimate from user-adjusted assumptions, not a forecast or guaranteed outcome. COGS is held at the baseline because product costs are not changed by these levers. Operating expenses may be null when the dataset has no expense coverage for the window.",
    }


# ------------------------------------------------------------------- insights

def finance_insights(db: Session, filters: Filters) -> Dict:
    """Financial health insights generated from actual calculations.

    Each insight: observation, supporting metric, business implication, suggested
    action, priority. No hardcoded generic recommendations — every rule is
    evaluated against the current response values and skipped when it cannot be.
    """
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    financials = snapshot(db, effective)
    totals, discounts = _scope_totals(db, effective)
    delivery = financials["delivery_cost"]
    coverage = financials["expense_coverage"]
    opex = financials["operating_expenses"]

    revenue = financials["revenue"]
    cogs = financials["cogs"]
    gross_profit = financials["gross_profit"]
    gross_margin = financials["gross_margin_pct"]
    contribution = financials["contribution_profit"]
    contribution_margin = financials["contribution_margin_pct"]

    insights: List[Dict] = []
    by_id: Dict[str, Dict] = {}

    def add(insight: Dict) -> None:
        if insight["id"] not in by_id:
            insights.append(insight)
            by_id[insight["id"]] = insight

    # 1. Revenue growth vs previous window (from revenue_service.summary).
    from app.services.revenue_service import summary as revenue_summary

    rev = revenue_summary(db, filters)
    growth = rev.get("revenue_growth_pct")
    if growth is not None:
        direction = "grew" if growth >= 0 else "declined"
        add(
            {
                "id": "revenue_growth",
                "title": f"Revenue {direction} {abs(growth):.2f}%",
                "observation": f"Net revenue {direction} {abs(growth):.2f}% versus the previous comparison period.",
                "metric": {
                    "label": "Revenue growth",
                    "value": round(growth, 2),
                    "unit": "percent",
                    "secondary_label": "Net revenue",
                    "secondary_value": round(revenue, 2),
                },
                "implication": (
                    "Top-line movement changes the scale of every cost and margin figure below."
                    if abs(growth) >= 1
                    else "Revenue is broadly flat, so cost and margin trends are the more meaningful signals."
                ),
                "action": (
                    "Scale variable costs and contribution analysis with the new revenue base."
                    if growth >= 0
                    else "Review the mix and pricing behind the decline before adjusting spend."
                ),
                "priority": "high" if abs(growth) >= 5 else "medium",
                "tone": "positive" if growth >= 0 else "negative",
            }
        )

    # 2. Delivery cost gap between gross and contribution margin.
    if revenue > 0 and delivery > 0 and gross_margin is not None and contribution_margin is not None:
        gap = gross_margin - contribution_margin
        if gap >= 1:
            add(
                {
                    "id": "delivery_margin_gap",
                    "title": "Delivery cost is the main margin drag",
                    "observation": f"Gross margin is {gross_margin:.2f}% but contribution margin is {contribution_margin:.2f}%; delivery cost accounts for {gap:.2f} percentage points of the gap.",
                    "metric": {
                        "label": "Delivery cost",
                        "value": round(delivery, 2),
                        "unit": "currency",
                        "secondary_label": "Delivery cost as % of revenue",
                        "secondary_value": round(safe_pct(delivery, revenue), 2),
                    },
                    "implication": "Delivery cost reduces contribution profit without affecting gross profit, so it is the lever closest to contribution margin.",
                    "action": "Review delivery cost per order and city delivery economics before discounting further.",
                    "priority": "high" if gap >= 5 else "medium",
                    "tone": "warning",
                }
            )

    # 3. Discount impact on net revenue.
    if discounts > 0 and revenue > 0:
        discount_share = safe_pct(discounts, revenue)
        if discount_share is not None and discount_share >= 1:
            add(
                {
                    "id": "discount_impact",
                    "title": "Discount expenditure is material to net revenue",
                    "observation": f"Discounts total {round(discounts, 2)} INR, {discount_share:.2f}% of net revenue.",
                    "metric": {
                        "label": "Discount share of revenue",
                        "value": round(discount_share, 2),
                        "unit": "percent",
                        "secondary_label": "Discount expenditure",
                        "secondary_value": round(discounts, 2),
                    },
                    "implication": "Discounts reduce the amount charged per order; sustained deep discounts compress gross profit even when revenue grows.",
                    "action": "Review discount depth and campaign ROI before expanding promotional spend.",
                    "priority": "medium",
                    "tone": "warning",
                }
            )

    # 4. City with high revenue but weak contribution profit.
    cp = city_profitability(db, filters)
    cities = cp["cities"]
    if cities:
        by_revenue = sorted(cities, key=lambda c: c["revenue"], reverse=True)
        top_rev = by_revenue[0]
        by_contribution = sorted(cities, key=lambda c: c["contribution_profit"] or 0, reverse=True)
        top_contrib = by_contribution[0] if by_contribution else None
        if top_rev and top_contrib and top_rev["city_id"] != top_contrib["city_id"] and top_rev["contribution_margin_pct"] is not None:
            add(
                {
                    "id": "high_revenue_weak_contribution",
                    "title": f"{top_rev['city']} has high revenue but weaker contribution",
                    "observation": f"{top_rev['city']} leads on revenue ({round(top_rev['revenue'], 2)} INR) but its contribution margin is {top_rev['contribution_margin_pct']:.2f}%, below the top contribution-margin city ({top_contrib['city']}).",
                    "metric": {
                        "label": "Revenue vs contribution margin",
                        "value": round(top_rev["contribution_margin_pct"], 2),
                        "unit": "percent",
                        "secondary_label": "City revenue",
                        "secondary_value": round(top_rev["revenue"], 2),
                    },
                    "implication": "High revenue does not guarantee strong contribution profit; delivery cost and mix can erode it.",
                    "action": f"Compare {top_rev['city']}'s delivery cost and category mix with {top_contrib['city']} before shifting budget.",
                    "priority": "medium",
                    "tone": "warning",
                }
            )

    # 5. Expense trend — only available when expense data covers the window.
    if opex is not None and opex > 0 and coverage["status"] in ("complete", "partial"):
        monthly = profitability(db, filters)
        expense_months = [m for m in monthly["months"] if m["operating_expenses"] is not None]
        if len(expense_months) >= 2:
            first = expense_months[0]["operating_expenses"]
            last = expense_months[-1]["operating_expenses"]
            if first and last and first > 0:
                change = (last - first) / first * 100
                if abs(change) >= 5:
                    direction = "rising" if change >= 0 else "falling"
                    add(
                        {
                            "id": "expense_trend",
                            "title": f"Operating expenses are {direction}",
                            "observation": f"Recorded operating expenses moved {abs(change):.2f}% from {round(first, 2)} to {round(last, 2)} INR across the covered months.",
                            "metric": {
                                "label": "Expense change",
                                "value": round(change, 2),
                                "unit": "percent",
                                "secondary_label": "Latest month expenses",
                                "secondary_value": round(last, 2),
                            },
                            "implication": "Expense movement changes net profit even when gross profit is stable.",
                            "action": "Review the largest expense categories for cost control opportunities.",
                            "priority": "medium" if abs(change) < 15 else "high",
                            "tone": "negative" if change >= 0 else "positive",
                        }
                    )

    # 6. Negative contribution profit flag.
    if contribution is not None and contribution < 0:
        add(
            {
                "id": "negative_contribution",
                "title": "Contribution profit is negative in this window",
                "observation": f"Contribution profit is {round(contribution, 2)} INR: gross profit is not enough to cover delivery cost.",
                "metric": {
                    "label": "Contribution profit",
                    "value": round(contribution, 2),
                    "unit": "currency",
                    "secondary_label": "Contribution margin",
                    "secondary_value": round(contribution_margin, 2),
                },
                "implication": "Each order loses money after delivery cost, so scale alone cannot fix profitability.",
                "action": "Reduce delivery cost per order or raise effective order value before growing volume.",
                "priority": "high",
                "tone": "negative",
            }
        )

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "insights": insights,
        "note": "Every insight is generated from the current response values. Rules that cannot be evaluated (for example, no prior period to compare) are skipped rather than estimated.",
    }
