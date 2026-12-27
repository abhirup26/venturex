"""Central Facts and Evidence Layer for VentureX.

Every analytical module in the app reads business facts through this layer so
that numbers, their sources, the calculation method, the assumptions and the
known gaps travel together. A fact is never a bare number: it carries

  - scope: which users, date range and filters produced it
  - source: the database tables and query that produced it
  - methodology: the definition and the formula
  - assumptions: what has to be true for the number to mean something
  - gaps: missing data, coverage limits and excluded rows
  - uncertainty: a numeric range where the method supports one, and a text
    note where it does not

Rules implemented here
----------------------
1. All figures come from SQL aggregation over the current session. Nothing is
   hardcoded and nothing is computed from a literal.
2. Modules may ask for a named fact (``get``) and receive a ``Fact`` object.
   If the fact cannot be produced from the available data, the result is an
   ``InsufficientData`` error instead of a plausible number.
3. ``evidence_for`` builds a short, human-readable evidence list from facts so
   that answers, recommendations and explanations share one wording.
4. ``facts_report`` returns the full machine-readable record for an endpoint
   response (used by /api/ai/ask and /api/ml/*).
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.sa_models import (
    City,
    Customer,
    Expense,
    MarketingCampaign,
    Order,
    OrderItem,
    Payment,
    Product,
)
from app.services.filters import Filters
from app.services.scope import (
    data_range,
    order_scope,
    scope_subquery,
    totals_from_scope,
)

FACT_VERSION = "1.0"


class InsufficientData(Exception):
    """Raised when a fact cannot be produced from the available data.

    It carries a machine-readable reason so callers can return an explicit
    insufficient-data response instead of a generic recommendation.
    """

    def __init__(self, reason: str, required: Optional[str] = None):
        super().__init__(reason)
        self.reason = reason
        self.required = required


@dataclass
class Fact:
    """A single verified analytical result."""

    key: str
    label: str
    value: Any
    unit: str = "count"
    scope: Dict[str, Any] = field(default_factory=dict)
    source: str = ""
    methodology: str = ""
    assumptions: List[str] = field(default_factory=list)
    gaps: List[str] = field(default_factory=list)
    uncertainty: Dict[str, Any] = field(default_factory=dict)
    data_status: str = "complete"
    as_of: str = ""
    fact_id: str = field(default_factory=lambda: uuid4().hex[:16])

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def has_value(self) -> bool:
        return self.value is not None and self.value != 0


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _scope_dict(filters: Filters, start: date, end: date) -> Dict[str, Any]:
    return {
        "data_source": "venturex.sqlite",
        "start": start.isoformat(),
        "end": end.isoformat(),
        "city_id": filters.city_id,
        "city": filters.city_name,
        "category": filters.category,
        "segment": filters.segment,
        "order_status": filters.order_status,
        "timezone": "UTC",
    }


def _counts_scope(filters: Filters, start: date, end: date) -> Dict[str, Any]:
    scope = _scope_dict(filters, start, end)
    scope["row_filter"] = "completed, non-returned orders"
    return scope


def _window_bounds(db: Session, filters: Filters) -> Tuple[date, date]:
    """Resolve the window, converting a no-data window into InsufficientData.

    ``data_range`` raises when the database has no orders at all. Facts must
    report a clear "insufficient data" reason instead, so the error type is
    normalised here.
    """
    from app.core.errors import InvalidParameterError

    try:
        start, end = data_range(db, filters)
    except InvalidParameterError as exc:
        raise InsufficientData(str(exc), "orders in the database") from exc
    return start, end


def _window(filters: Filters, start: date, end: date):
    """Completed, non-returned orders inside ``start``..``end``.

    ``order_scope`` applies the accounting rule (completed, non-returned) and
    the optional city/category/segment filters; dates are applied here so a
    fact and a report always use the same window.
    """
    return order_scope(filters).where(
        func.date(Order.order_date) >= start.isoformat(),
        func.date(Order.order_date) <= end.isoformat(),
    )


def _gaps_for_counts(scope: Mapping[str, Any]) -> List[str]:
    gaps: List[str] = []
    if not scope.get("include_returns"):
        gaps.append("Returned orders are excluded from revenue and order counts.")
    if scope.get("status") and scope["status"] != "completed":
        gaps.append(f"Only orders with status '{scope['status']}' are included.")
    return gaps


def _uncertainty_for_counts(scope: Mapping[str, Any], rows: int, revenue: float) -> Dict[str, Any]:
    """Revenue uncertainty from a simple Poisson-style approximation.

    This is a small-sample approximation for the sum of independent order
    amounts, not a business forecast. It is shown only when there is enough
    data to be meaningful and is always labelled as such.
    """
    if rows < 30 or revenue <= 0:
        return {"method": "not_estimated", "note": "Too few orders to estimate a range."}
    # Order-level amounts are not retained here; use the coefficient of
    # variation implied by a conservative lognormal assumption of 0.6.
    # This is an assumption, and it is reported as one.
    cv = 0.6
    se = revenue / math.sqrt(rows) * cv
    return {
        "method": "approximate_95_percent",
        "formula": "value +/- 1.96 * revenue / sqrt(rows) * cv",
        "assumptions": ["Order amounts are independent", "Coefficient of variation of order amounts is 0.6 (assumption)"],
        "lower": round(revenue - 1.96 * se, 2),
        "upper": round(revenue + 1.96 * se, 2),
        "note": "Approximation for ranking and sanity checks only. It is not a forecast and does not include seasonality.",
    }


def revenue_fact(db: Session, filters: Filters) -> Fact:
    """Total revenue and completed-order counts for the current scope."""
    start, end = _window_bounds(db, filters)
    scope = _counts_scope(filters, start, end)
    order_scope_subq = _window(filters, start, end).subquery("scope_orders")
    row = db.execute(
        select(
            func.coalesce(func.sum(order_scope_subq.c.order_value), 0.0),
            func.count(order_scope_subq.c.order_id),
        )
    ).first()
    revenue = float(row[0] or 0.0)
    orders = int(row[1] or 0)
    gaps = _gaps_for_counts(scope)
    if orders == 0:
        gaps.append("No completed, non-returned orders in the selected scope.")
    return Fact(
        key="revenue.total",
        label="Total revenue",
        value=round(revenue, 2),
        unit="INR",
        scope=scope,
        source="SELECT SUM(order_value), COUNT(id) FROM orders WHERE status='completed' AND is_return=0",
        methodology="Sum of order_value for completed, non-returned orders in the selected date range.",
        assumptions=[
            "order_value is the net amount after discounts and before tax unless the uploader states otherwise.",
            "Returns are excluded; they are not netted against revenue.",
        ],
        gaps=gaps,
        uncertainty=_uncertainty_for_counts(scope, orders, revenue),
        as_of=_now_iso(),
    )


def order_count_fact(db: Session, filters: Filters) -> Fact:
    start, end = _window_bounds(db, filters)
    scope = _counts_scope(filters, start, end)
    order_scope_subq = _window(filters, start, end).subquery("scope_orders")
    row = db.execute(select(func.count(order_scope_subq.c.order_id))).scalar_one()
    return Fact(
        key="orders.count",
        label="Completed orders",
        value=int(row or 0),
        unit="orders",
        scope=scope,
        source="SELECT COUNT(id) FROM orders WHERE status='completed' AND is_return=0",
        methodology="Count of completed, non-returned orders in scope.",
        assumptions=["An order is one row in the orders table."],
        gaps=_gaps_for_counts(scope),
        as_of=_now_iso(),
    )


def customer_count_fact(db: Session, filters: Filters) -> Fact:
    start, end = _window_bounds(db, filters)
    scope = _scope_dict(filters, start, end)
    scope["row_filter"] = "all customer records"
    total = db.execute(select(func.count(Customer.id))).scalar_one() or 0
    return Fact(
        key="customers.count",
        label="Registered customers",
        value=int(total),
        unit="customers",
        scope=scope,
        source="SELECT COUNT(id) FROM customer",
        methodology="Count of customer rows in the database.",
        assumptions=["A customer is one row in the customer table."],
        gaps=["Customer records with no orders still count as customers."],
        as_of=_now_iso(),
    )


def city_revenue_fact(db: Session, filters: Filters) -> Fact:
    start, end = _window_bounds(db, filters)
    scope = _scope_dict(filters, start, end)
    scope["row_filter"] = "completed, non-returned orders"
    rows = db.execute(
        select(
            City.id,
            City.name,
            func.coalesce(func.sum(Order.order_value), 0.0).label("revenue"),
            func.count(Order.id).label("orders"),
        )
        .join(Order, Order.city_id == City.id)
        .where(Order.status == "completed", Order.is_return == 0)
        .where(func.date(Order.order_date) >= start.isoformat(), func.date(Order.order_date) <= end.isoformat())
        .group_by(City.id, City.name)
        .order_by(func.sum(Order.order_value).desc())
    ).all()
    if not rows:
        raise InsufficientData("No city revenue data in scope", "completed orders in a city")
    payload = [
        {
            "city_id": r[0],
            "city": r[1],
            "revenue": round(float(r[2] or 0), 2),
            "orders": int(r[3] or 0),
        }
        for r in rows
    ]
    return Fact(
        key="revenue.by_city",
        label="Revenue by city",
        value=payload,
        unit="INR",
        scope=scope,
        source="SELECT city.name, SUM(order_value) FROM orders JOIN city ON city.id=orders.city_id WHERE status='completed' AND is_return=0 GROUP BY city.id",
        methodology="Sum of order_value grouped by city for completed, non-returned orders.",
        assumptions=["Order city is recorded on the order and cannot be reassigned later."],
        gaps=["Cities with no completed orders are absent from this list."],
        as_of=_now_iso(),
    )


def product_revenue_fact(db: Session, filters: Filters) -> Fact:
    start, end = _window_bounds(db, filters)
    scope = _scope_dict(filters, start, end)
    scope["row_filter"] = "completed, non-returned orders"
    rows = db.execute(
        select(
            Product.product_id,
            Product.name,
            Product.category,
            func.coalesce(func.sum(OrderItem.line_value), 0.0).label("revenue"),
            func.coalesce(func.sum(OrderItem.line_cost), 0.0).label("cost"),
        )
        .join(OrderItem, OrderItem.product_id == Product.product_id)
        .join(Order, Order.order_id == OrderItem.order_id)
        .where(Order.status == "completed", Order.is_return == 0)
        .where(func.date(Order.order_date) >= start.isoformat(), func.date(Order.order_date) <= end.isoformat())
        .group_by(Product.product_id, Product.name, Product.category)
        .order_by(func.sum(OrderItem.line_value).desc())
    ).all()
    if not rows:
        raise InsufficientData("No product sales data in scope", "order items on completed orders")
    payload = [
        {
            "product_id": r[0],
            "product": r[1],
            "category": r[2],
            "revenue": round(float(r[3] or 0), 2),
            "cost": round(float(r[4] or 0), 2),
            "gross_margin": round(float(r[3] or 0) - float(r[4] or 0), 2),
        }
        for r in rows
    ]
    return Fact(
        key="revenue.by_product",
        label="Revenue by product",
        value=payload,
        unit="INR",
        scope=scope,
        source="SELECT product, SUM(line_value), SUM(line_cost) FROM order_item JOIN order ... GROUP BY product",
        methodology="Sum of order_item line_value and line_cost for completed, non-returned orders.",
        assumptions=["line_value and line_cost are recorded per order item."],
        gaps=["Products without order items are absent."],
        as_of=_now_iso(),
    )


def payment_coverage_fact(db: Session, filters: Filters) -> Fact:
    """How many completed orders have a matching payment record."""
    start, end = _window_bounds(db, filters)
    scope = _counts_scope(filters, start, end)
    row = db.execute(
        select(
            func.count(Order.id),
            func.count(Payment.id),
        )
        .outerjoin(Payment, Payment.order_id == Order.order_id)
        .where(Order.status == "completed", Order.is_return == 0)
        .where(func.date(Order.order_date) >= start.isoformat(), func.date(Order.order_date) <= end.isoformat())
    ).first()
    orders = int(row[0] or 0)
    paid = int(row[1] or 0)
    if orders == 0:
        raise InsufficientData("No completed orders to check payment coverage", "completed orders")
    return Fact(
        key="payments.coverage",
        label="Payment record coverage",
        value=round(paid / orders, 4),
        unit="ratio",
        scope=scope,
        source="SELECT COUNT(orders.id), COUNT(payment.id) FROM orders LEFT JOIN payment ON payment.order_id=orders.id WHERE orders.status='completed' AND orders.is_return=0",
        methodology="Share of completed orders with at least one payment row.",
        assumptions=["One payment row per order in this dataset."],
        gaps=[
            "A payment row is a record, not proof that funds settled.",
            "Cash or offline orders may not have a payment row.",
        ],
        as_of=_now_iso(),
    )


def expense_coverage_fact(db: Session, filters: Filters) -> Fact:
    start, end = _window_bounds(db, filters)
    scope = _scope_dict(filters, start, end)
    scope["row_filter"] = "all expense rows"
    total_expenses = db.execute(select(func.coalesce(func.sum(Expense.amount), 0.0))).scalar_one() or 0.0
    rows = db.execute(select(func.count(Expense.id))).scalar_one() or 0
    if rows == 0:
        raise InsufficientData("No expense records in scope", "expense rows")
    return Fact(
        key="expenses.coverage",
        label="Expense records",
        value=round(float(total_expenses), 2),
        unit="INR",
        scope=scope,
        source="SELECT SUM(amount), COUNT(id) FROM expense",
        methodology="Sum of expense amounts and count of expense rows.",
        assumptions=["Expenses are recorded once per row."],
        gaps=[
            "Expense data may not cover every cost category; the source does not declare coverage.",
            "Expenses are not matched to orders, so they cannot be attributed to a product or campaign.",
        ],
        as_of=_now_iso(),
    )


def marketing_performance_fact(db: Session, filters: Filters) -> Fact:
    start, end = _window_bounds(db, filters)
    scope = _scope_dict(filters, start, end)
    scope["row_filter"] = "all campaigns"
    rows = db.execute(
        select(
            MarketingCampaign.id,
            MarketingCampaign.name,
            MarketingCampaign.channel,
            MarketingCampaign.spend_inr,
            MarketingCampaign.conversions,
            MarketingCampaign.total_revenue_attributed,
        )
    ).all()
    if not rows:
        raise InsufficientData("No marketing campaign records", "campaign rows")
    payload = [
        {
            "campaign_id": r[0],
            "campaign": r[1],
            "channel": r[2],
            "spend": round(float(r[3] or 0), 2),
            "conversions": int(r[4] or 0),
            "revenue_attributed": round(float(r[5] or 0), 2),
            "roas": round(float(r[5] or 0) / float(r[3]), 4) if float(r[3] or 0) else None,
        }
        for r in rows
    ]
    return Fact(
        key="marketing.performance",
        label="Marketing campaign performance",
        value=payload,
        unit="INR",
        scope=scope,
        source="SELECT id, name, channel, spend_inr, conversions, total_revenue_attributed FROM marketing_campaign",
        methodology="Campaign spend, conversions and attributed revenue as recorded.",
        assumptions=[
            "total_revenue_attributed is as recorded by the campaign system; VentureX does not re-derive attribution.",
            "ROAS is attributed revenue divided by spend, where spend is non-zero.",
        ],
        gaps=[
            "Attribution windows and model are not stored, so attribution is not independently verified.",
            "Campaigns with zero spend cannot produce a ROAS and show null.",
        ],
        as_of=_now_iso(),
    )


def data_coverage_fact(db: Session, filters: Filters) -> Fact:
    """How much of the selected period has order data."""
    start, end = _window_bounds(db, filters)
    span_days = max(1, (end - start).days + 1)
    scope_orders = _window(filters, start, end).subquery("scope_orders")
    row = db.execute(
        select(
            func.count(func.distinct(scope_orders.c.order_day)),
            func.count(scope_orders.c.order_id),
        )
    ).first()
    active_days = int(row[0] or 0)
    orders = int(row[1] or 0)
    if orders == 0:
        raise InsufficientData("No completed orders in the selected range", "completed orders")
    return Fact(
        key="data.coverage",
        label="Order data coverage",
        value=round(active_days / span_days, 4),
        unit="ratio",
        scope=_scope_dict(filters, start, end),
        source="SELECT COUNT(DISTINCT date(order_date)), COUNT(id) FROM orders WHERE status='completed' AND is_return=0",
        methodology="Active days divided by the number of calendar days in the selected range.",
        assumptions=["A day is active when at least one completed, non-returned order exists."],
        gaps=[
            f"{span_days - active_days} day(s) in the range have no completed orders.",
            "Weekends or store closures may legitimately have no orders; coverage alone is not a data quality verdict.",
        ],
        uncertainty={"method": "descriptive", "lower": round(active_days / span_days, 4), "upper": 1.0},
        as_of=_now_iso(),
    )


def orders_daily_fact(db: Session, filters: Filters) -> Fact:
    """Daily revenue series, including zero days, used for trend and anomaly work."""
    start, end = _window_bounds(db, filters)
    scope = _scope_dict(filters, start, end)
    scope["row_filter"] = "completed, non-returned orders"
    rows = db.execute(
        select(func.date(Order.order_date).label("day"), func.sum(Order.order_value).label("revenue"))
        .where(Order.status == "completed", Order.is_return == 0)
        .where(func.date(Order.order_date) >= start.isoformat(), func.date(Order.order_date) <= end.isoformat())
        .group_by(func.date(Order.order_date))
        .order_by(func.date(Order.order_date))
    ).all()
    if not rows:
        raise InsufficientData("No daily revenue data in scope", "completed orders")
    by_day = {str(r[0])[:10]: float(r[1] or 0) for r in rows}
    series = []
    cursor = start
    while cursor <= end:
        series.append({"day": cursor.isoformat(), "revenue": round(by_day.get(cursor.isoformat(), 0.0), 2)})
        cursor = cursor.fromordinal(cursor.toordinal() + 1)
    return Fact(
        key="revenue.daily",
        label="Daily revenue",
        value=series,
        unit="INR",
        scope=scope,
        source="SELECT date(order_date), SUM(order_value) FROM orders WHERE status='completed' AND is_return=0 GROUP BY date(order_date)",
        methodology="Daily sum of order_value, with missing calendar days set to zero.",
        assumptions=[
            "A missing day means no completed, non-returned order, not zero revenue for the business.",
            "order_date is stored as text; the date part is used.",
        ],
        gaps=["Weekends, holidays and closed days may appear as zero."],
        as_of=_now_iso(),
    )



def payment_coverage_fact(db: Session, filters: Filters) -> Fact:
    """How many completed orders have a matching payment record."""
    start, end = _window_bounds(db, filters)
    scope = _counts_scope(filters, start, end)
    window = _window(filters, start, end).subquery("scope_orders")
    row = db.execute(
        select(
            func.count(window.c.order_id),
            func.count(Payment.id),
        )
        .select_from(window)
        .outerjoin(Payment, Payment.order_id == window.c.order_id)
    ).first()
    orders = int(row[0] or 0)
    paid = int(row[1] or 0)
    if orders == 0:
        raise InsufficientData("No completed orders to check payment coverage", "completed orders in range")
    return Fact(
        key="payments.coverage",
        label="Payment record coverage",
        value=round(paid / orders, 4),
        unit="ratio",
        scope=scope,
        source="SELECT COUNT(scope.order_id), COUNT(payment.id) FROM (scope orders) LEFT JOIN payment ON payment.order_id = scope.order_id",
        methodology="Share of completed orders in range that have at least one payment row.",
        assumptions=["One payment row per order in this dataset."],
        gaps=[
            "A payment row is a record, not proof that funds settled.",
            "Cash or offline orders may not have a payment row.",
        ],
        as_of=_now_iso(),
    )


def expense_coverage_fact(db: Session, filters: Filters) -> Fact:
    start, end = _window_bounds(db, filters)
    scope = _scope_dict(filters, start, end)
    scope["row_filter"] = "all expense rows"
    total_expenses = db.execute(select(func.coalesce(func.sum(Expense.amount), 0.0))).scalar_one() or 0.0
    rows = db.execute(select(func.count(Expense.id))).scalar_one() or 0
    if rows == 0:
        raise InsufficientData("No expense records", "expense rows")
    return Fact(
        key="expenses.coverage",
        label="Expense records",
        value=round(float(total_expenses), 2),
        unit="INR",
        scope=scope,
        source="SELECT SUM(amount), COUNT(id) FROM expense",
        methodology="Sum of expense amounts and count of expense rows.",
        assumptions=["Expenses are recorded once per row."],
        gaps=[
            "Expense data may not cover every cost category; the source does not declare coverage.",
            "Expenses are not matched to orders, so they cannot be attributed to a product or campaign.",
        ],
        as_of=_now_iso(),
    )


def marketing_performance_fact(db: Session, filters: Filters) -> Fact:
    start, end = _window_bounds(db, filters)
    scope = _scope_dict(filters, start, end)
    scope["row_filter"] = "all campaigns"
    rows = db.execute(
        select(
            MarketingCampaign.id,
            MarketingCampaign.name,
            MarketingCampaign.channel,
            MarketingCampaign.spend_inr,
            MarketingCampaign.conversions,
            MarketingCampaign.total_revenue_attributed,
        )
    ).all()
    if not rows:
        raise InsufficientData("No marketing campaign records", "campaign rows")
    payload = [
        {
            "campaign_id": r[0],
            "campaign": r[1],
            "channel": r[2],
            "spend": round(float(r[3] or 0), 2),
            "conversions": int(r[4] or 0),
            "revenue_attributed": round(float(r[5] or 0), 2),
            "roas": round(float(r[5] or 0) / float(r[3]), 4) if float(r[3] or 0) else None,
        }
        for r in rows
    ]
    return Fact(
        key="marketing.performance",
        label="Marketing campaign performance",
        value=payload,
        unit="INR",
        scope=scope,
        source="SELECT id, name, channel, spend_inr, conversions, total_revenue_attributed FROM marketing_campaign",
        methodology="Campaign spend, conversions and attributed revenue as recorded.",
        assumptions=[
            "total_revenue_attributed is as recorded by the campaign system; VentureX does not re-derive attribution.",
            "ROAS is attributed revenue divided by spend, where spend is non-zero.",
        ],
        gaps=[
            "Attribution windows and model are not stored, so attribution is not independently verified.",
            "Campaigns with zero spend cannot produce a ROAS and show null.",
        ],
        as_of=_now_iso(),
    )

def facts_for_filters(db: Session, filters: Filters) -> Dict[str, Fact]:
    """Build the core fact set once so all modules share the same numbers."""
    facts: Dict[str, Fact] = {
        "revenue": revenue_fact(db, filters),
        "orders": order_count_fact(db, filters),
        "customers": customer_count_fact(db, filters),
        "data_coverage": data_coverage_fact(db, filters),
    }
    # Optional facts: a missing table does not invalidate the core set.
    for builder in (city_revenue_fact, product_revenue_fact, payment_coverage_fact,
                    expense_coverage_fact, marketing_performance_fact):
        try:
            facts[builder.__name__.replace("_fact", "")] = builder(db, filters)
        except InsufficientData:
            continue
    return facts


def facts_all(db: Session, filters: Filters) -> Dict[str, Fact]:
    """Every buildable fact for a scope, keyed by short name."""
    facts: Dict[str, Fact] = {}
    for builder in (revenue_fact, order_count_fact, customer_count_fact,
                   data_coverage_fact, city_revenue_fact, product_revenue_fact,
                   payment_coverage_fact, expense_coverage_fact,
                   marketing_performance_fact, orders_daily_fact):
        try:
            facts[builder.__name__.replace("_fact", "")] = builder(db, filters)
        except InsufficientData:
            continue
    return facts


def facts_report(
    facts: Sequence[Fact],
    *,
    period: Mapping[str, str],
    limitations: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Serialise facts into a stable envelope for API responses."""
    return {
        "facts_version": FACT_VERSION,
        "period": dict(period),
        "generated_at": _now_iso(),
        "facts": [f.to_dict() for f in facts],
        "limitations": list(limitations or []),
    }


def evidence_lines(facts: Sequence[Fact], *, max_items: int = 6) -> List[str]:
    """Short evidence strings derived from facts, never from literal numbers."""
    lines: List[str] = []
    for fact in facts[:max_items]:
        value = fact.value
        if isinstance(value, (list, dict)):
            detail = f"{len(value)} rows"
        elif isinstance(value, float):
            detail = f"{value:,.2f}"
        else:
            detail = str(value)
        lines.append(f"{fact.label}: {detail}. Source: {fact.source}.")
    if not lines:
        lines.append("No facts were produced for this scope.")
    return lines


def gaps_for(facts: Iterable[Fact]) -> List[str]:
    out: List[str] = []
    seen = set()
    for fact in facts:
        for gap in fact.gaps:
            if gap not in seen:
                seen.add(gap)
                out.append(gap)
    return out


def assumptions_for(facts: Iterable[Fact]) -> List[str]:
    out: List[str] = []
    seen = set()
    for fact in facts:
        for assumption in fact.assumptions:
            if assumption not in seen:
                seen.add(assumption)
                out.append(assumption)
    return out


def uncertainty_for(facts: Iterable[Fact]) -> Dict[str, Any]:
    """Collect the numeric ranges the facts can support."""
    ranges = []
    for fact in facts:
        u = fact.uncertainty or {}
        if isinstance(u, dict) and u.get("lower") is not None and u.get("upper") is not None:
            ranges.append(
                {
                    "fact": fact.key,
                    "lower": u["lower"],
                    "upper": u["upper"],
                    "method": u.get("method", "unspecified"),
                }
            )
    return {"ranges": ranges, "note": "Ranges are where the fact definition supports one; absence means no range was estimated."}


def insufficient(reason: str, required: Optional[str] = None, *, period: Mapping[str, str]) -> Dict[str, Any]:
    """Standard insufficient-data response shape."""
    return {
        "status": "insufficient_data",
        "reason": reason,
        "required": required,
        "period": dict(period),
        "facts": [],
        "evidence": [],
        "gaps": [reason],
        "note": "VentureX did not produce a number or a recommendation because the data does not support one.",
    }

def get_fact(db: Session, key: str, filters: Filters) -> Fact:
    """Return one named fact or raise :class:`InsufficientData`.

    Named keys: revenue.total, orders.count, customers.count, data.coverage,
    revenue.by_city, revenue.by_product, payments.coverage, expenses.coverage,
    marketing.performance, revenue.daily.
    """
    builders = {
        "revenue.total": revenue_fact,
        "orders.count": order_count_fact,
        "customers.count": customer_count_fact,
        "data.coverage": data_coverage_fact,
        "revenue.by_city": city_revenue_fact,
        "revenue.by_product": product_revenue_fact,
        "payments.coverage": payment_coverage_fact,
        "expenses.coverage": expense_coverage_fact,
        "marketing.performance": marketing_performance_fact,
        "revenue.daily": orders_daily_fact,
    }
    builder = builders.get(key)
    if builder is None:
        raise InsufficientData(f"Unknown fact '{key}'.", "a supported fact key")
    return builder(db, filters)


def core_facts(db: Session, filters: Filters) -> List[Fact]:
    """The ordered core facts used by the advisor and by recommendation logic."""
    builders = [
        revenue_fact,
        order_count_fact,
        data_coverage_fact,
        city_revenue_fact,
        product_revenue_fact,
        payment_coverage_fact,
        expense_coverage_fact,
        marketing_performance_fact,
    ]
    out: List[Fact] = []
    for builder in builders:
        try:
            out.append(builder(db, filters))
        except InsufficientData:
            continue
    return out
