"""
RFM segmentation and customer-behaviour analytics (Part 6).

Everything here is descriptive analytics computed from the recorded orders.
Nothing in this module is a trained machine-learning model: RFM scores are
percentile ranks, segments are fixed business rules, and the risk indicator is
a transparent threshold rule.

Definitions
-----------
Recency
    ``(analysis_end − last completed order date).days``. The reference date is
    the end of the selected analysis window, so recency answers "how long before
    the end of this period did the customer last buy?".

Frequency
    Count of completed, non-returned orders inside the analysis window.

Monetary
    ``SUM(orders.order_value)`` inside the analysis window — the same
    post-discount net revenue used by the revenue module.

Cohort
    Customers with at least one completed, non-returned order inside the
    window. Customers who never ordered in the window are reported separately
    as dormant rather than being scored with a fabricated frequency of zero.

Scores
    1–5 per dimension. Scoring is rank-percentile based (see
    :func:`score_dimension`), so it adapts to the data instead of using fixed
    rupee or order-count cut-offs.
"""

from datetime import date
from math import floor
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.sa_models import City, Customer, Order
from app.services.filters import Filters
from app.services.scope import scope_subquery

SCORE_MIN = 1
SCORE_MAX = 5

# Ordered segment rules. First matching rule wins, which is what makes the
# assignment deterministic when several rules could apply.
SEGMENT_ORDER = [
    "Champions",
    "Loyal Customers",
    "Cannot Lose Them",
    "At Risk",
    "Potential Loyalists",
    "New Customers",
    "Promising Customers",
    "Need Attention",
    "Lost Customers",
]

SEGMENT_DEFINITIONS = {
    "Champions": "R>=4, F>=4, M>=4 — recent, frequent and high-spending.",
    "Loyal Customers": "R>=3, F>=4 — buys often and bought recently; may not be top spenders.",
    "Cannot Lose Them": "R<=2, F>=4, M>=4 — historically valuable but has gone quiet.",
    "At Risk": "R<=2, F>=3 — used to buy repeatedly, now lapsing.",
    "Potential Loyalists": "R>=4, F>=2 — recent, more than one order, still building habit.",
    "New Customers": "R>=4, F=1 — first purchase inside the recent part of the window.",
    "Promising Customers": "R=3, F<=2 — moderate recency and low frequency.",
    "Need Attention": "R=3 — middling recency with no stronger signal.",
    "Lost Customers": "R<=2, F<=2 — low frequency and no recent order.",
}


# --------------------------------------------------------------------- scoring


def _tie_averaged_ranks(values: Sequence[float]) -> List[float]:
    """1-based ranks where equal values share their average rank."""
    order = sorted(range(len(values)), key=lambda index: values[index])
    ranks = [0.0] * len(values)
    position = 0
    while position < len(order):
        end = position
        current = values[order[position]]
        while end + 1 < len(order) and values[order[end + 1]] == current:
            end += 1
        average_rank = (position + end) / 2.0 + 1.0
        for offset in range(position, end + 1):
            ranks[order[offset]] = average_rank
        position = end + 1
    return ranks


def score_dimension(
    values: Sequence[float],
    higher_is_better: bool = True,
) -> List[int]:
    """Rank-percentile score in ``1..5`` for each value.

    Safeguards required by the specification:

    * an empty input returns an empty list;
    * a single record, or a dimension where every value is identical, returns a
      neutral ``3`` for everyone instead of inventing a spread;
    * tied values always receive the same score, because ranks are averaged
      inside each tie block.

    With ``higher_is_better=False`` (recency) the ordering is reversed before
    ranking, so a shorter recency earns a higher score.
    """
    if not values:
        return []
    if len(values) == 1 or len(set(values)) == 1:
        return [3] * len(values)

    ranked = [float(value) if higher_is_better else -float(value) for value in values]
    ranks = _tie_averaged_ranks(ranked)
    total = float(len(values))

    # Mid-rank percentile: (rank - 0.5) / n spans (0, 1) instead of (0, 1],
    # so the lowest and highest ranks land inside the first and last band. Using
    # rank / n would push the top rank to exactly 1.0, overflow into a sixth
    # band and clamp, leaving score 1 unused on small samples.
    scores: List[int] = []
    for rank in ranks:
        percentile = (rank - 0.5) / total
        score = int(floor(percentile * SCORE_MAX)) + 1
        scores.append(max(SCORE_MIN, min(SCORE_MAX, score)))
    return scores


def segment_for(recency_score: int, frequency_score: int, monetary_score: int) -> str:
    """Map RFM scores to one of the nine named segments.

    Rules are evaluated top to bottom and the first match wins; the ordering
    guarantees that the "valuable but lapsing" segment is checked before the
    generic "at risk" rule. The rules cover every 1..5 combination, so no
    customer is left unsegmented.
    """
    r, f, m = recency_score, frequency_score, monetary_score

    if r >= 4 and f >= 4 and m >= 4:
        return "Champions"
    if r >= 3 and f >= 4:
        return "Loyal Customers"
    if r <= 2 and f >= 4 and m >= 4:
        return "Cannot Lose Them"
    if r <= 2 and f >= 3:
        return "At Risk"
    if r >= 4 and f >= 2:
        return "Potential Loyalists"
    if r >= 4 and f == 1:
        return "New Customers"
    if r == 3 and f <= 2:
        return "Promising Customers"
    if r == 3:
        return "Need Attention"
    return "Lost Customers"


def rfm_code(recency_score: int, frequency_score: int, monetary_score: int) -> str:
    return "{}{}{}".format(recency_score, frequency_score, monetary_score)


# -------------------------------------------------------------------- data pull


def _window_totals(db: Session, filters: Filters) -> Dict[str, Dict]:
    """Per-customer aggregates inside the analysis window."""
    scope = scope_subquery(filters)
    rows = db.execute(
        select(
            scope.c.customer_id,
            func.count(scope.c.order_id).label("orders"),
            func.coalesce(func.sum(scope.c.order_value), 0.0).label("revenue"),
            func.max(scope.c.order_day).label("last_order_date"),
            func.min(scope.c.order_day).label("first_order_date"),
        )
        .select_from(scope)
        .group_by(scope.c.customer_id)
    ).all()

    totals: Dict[str, Dict] = {}
    for customer_id, orders, revenue, last_order, first_order in rows:
        totals[str(customer_id)] = {
            "orders": int(orders or 0),
            "revenue": float(revenue or 0.0),
            "last_order_date": str(last_order) if last_order else None,
            "first_order_date": str(first_order) if first_order else None,
        }
    return totals


def _lifetime_totals(db: Session, filters: Filters) -> Dict[str, Dict]:
    """Per-customer all-time aggregates, ignoring the date window."""
    scope = scope_subquery(filters.without_dates())
    rows = db.execute(
        select(
            scope.c.customer_id,
            func.count(scope.c.order_id),
            func.coalesce(func.sum(scope.c.order_value), 0.0),
            func.max(scope.c.order_day),
            func.min(scope.c.order_day),
        )
        .select_from(scope)
        .group_by(scope.c.customer_id)
    ).all()

    totals: Dict[str, Dict] = {}
    for customer_id, orders, revenue, last_order, first_order in rows:
        totals[str(customer_id)] = {
            "lifetime_orders": int(orders or 0),
            "lifetime_revenue": float(revenue or 0.0),
            "last_order_date_all_time": str(last_order) if last_order else None,
            "first_order_date_all_time": str(first_order) if first_order else None,
        }
    return totals


def _previous_window_customers(db: Session, filters: Filters) -> set:
    from app.services.scope import previous_period_filters

    previous_filters, _, _ = previous_period_filters(db, filters)
    scope = scope_subquery(previous_filters)
    rows = db.execute(select(scope.c.customer_id).distinct().select_from(scope)).all()
    return {str(row[0]) for row in rows}


def build_rfm_cohort(db: Session, filters: Filters) -> List[Dict]:
    """Per-customer RFM record with scores and segment for the window."""
    if not filters.start_date or not filters.end_date:
        raise ValueError("build_rfm_cohort requires resolved start and end dates")

    analysis_end: date = filters.end_date
    window = _window_totals(db, filters)
    lifetime = _lifetime_totals(db, filters)
    previous = _previous_window_customers(db, filters)

    customer_rows = db.execute(
        select(
            Customer.customer_id,
            Customer.name,
            Customer.email,
            Customer.city_id,
            Customer.signup_date,
            City.name.label("city"),
            City.city_id.label("city_code"),
        ).join(City, City.id == Customer.city_id)
    ).all()

    records: List[Dict] = []
    for row in customer_rows:
        customer_id = str(row.customer_id)
        activity = window.get(customer_id)
        if activity is None:
            continue  # dormant in this window; reported separately
        last_order = date.fromisoformat(activity["last_order_date"])
        recency_days = max((analysis_end - last_order).days, 0)
        extra = lifetime.get(customer_id, {})
        records.append(
            {
                "customer_id": customer_id,
                "name": row.name,
                "email": row.email,
                "city_id": int(row.city_id),
                "city": row.city,
                "city_code": row.city_code,
                "signup_date": str(row.signup_date)[:10],
                "orders": activity["orders"],
                "revenue": round(activity["revenue"], 2),
                "avg_order_value": round(activity["revenue"] / activity["orders"], 2)
                if activity["orders"]
                else None,
                "first_order_date": activity["first_order_date"],
                "last_order_date": activity["last_order_date"],
                "recency_days": recency_days,
                "lifetime_orders": extra.get("lifetime_orders", activity["orders"]),
                "lifetime_revenue": round(
                    extra.get("lifetime_revenue", activity["revenue"]), 2
                ),
                "was_active_previous_window": customer_id in previous,
            }
        )

    recency_scores = score_dimension(
        [record["recency_days"] for record in records], higher_is_better=False
    )
    frequency_scores = score_dimension([record["orders"] for record in records])
    monetary_scores = score_dimension([record["revenue"] for record in records])

    for record, r, f, m in zip(records, recency_scores, frequency_scores, monetary_scores):
        record["r_score"] = r
        record["f_score"] = f
        record["m_score"] = m
        record["rfm_score"] = r + f + m
        record["rfm_code"] = rfm_code(r, f, m)
        record["segment"] = segment_for(r, f, m)

    return records


def dormant_customers(db: Session, filters: Filters) -> List[Dict]:
    """Registered customers with no completed order inside the window."""
    if not filters.start_date or not filters.end_date:
        raise ValueError("dormant_customers requires resolved start and end dates")

    window = _window_totals(db, filters)
    stmt = (
        select(
            Customer.customer_id,
            Customer.name,
            Customer.signup_date,
            City.name.label("city"),
            Customer.city_id,
        )
        .join(City, City.id == Customer.city_id)
    )
    if filters.city_id is not None:
        stmt = stmt.where(Customer.city_id == filters.city_id)
    if filters.segment is not None:
        stmt = stmt.where(Customer.segment == filters.segment)

    rows = db.execute(stmt).all()
    dormant: List[Dict] = []
    for row in rows:
        if str(row.customer_id) in window:
            continue
        signup = date.fromisoformat(str(row.signup_date)[:10])
        dormant.append(
            {
                "customer_id": str(row.customer_id),
                "name": row.name,
                "city": row.city,
                "city_id": int(row.city_id),
                "signup_date": signup.isoformat(),
            }
        )
    return dormant


# ------------------------------------------------------------------ aggregation


# Public aliases used by the services and tests.
window_totals = _window_totals
lifetime_totals = _lifetime_totals


def segment_summary(records: Iterable[Dict], total_revenue: float) -> List[Dict]:
    """Per-segment customers, revenue, orders and repeat rate."""
    buckets: Dict[str, Dict] = {}
    for record in records:
        bucket = buckets.setdefault(
            record["segment"],
            {
                "segment": record["segment"],
                "customers": 0,
                "revenue": 0.0,
                "orders": 0,
                "repeat_customers": 0,
                "recency_days_total": 0,
                "monetary_total": 0.0,
            },
        )
        bucket["customers"] += 1
        bucket["revenue"] += record["revenue"]
        bucket["orders"] += record["orders"]
        bucket["recency_days_total"] += record["recency_days"]
        bucket["monetary_total"] += record["revenue"]
        if record["orders"] >= 2:
            bucket["repeat_customers"] += 1

    rows: List[Dict] = []
    for segment in SEGMENT_ORDER:
        bucket = buckets.get(segment)
        if bucket is None:
            continue
        customers = bucket["customers"]
        rows.append(
            {
                "segment": segment,
                "customers": customers,
                "revenue": round(bucket["revenue"], 2),
                "orders": bucket["orders"],
                "avg_revenue_per_customer": round(bucket["revenue"] / customers, 2)
                if customers
                else None,
                "avg_orders_per_customer": round(bucket["orders"] / customers, 2)
                if customers
                else None,
                "avg_recency_days": round(bucket["recency_days_total"] / customers, 1)
                if customers
                else None,
                "repeat_customers": bucket["repeat_customers"],
                "repeat_purchase_rate_pct": round(
                    bucket["repeat_customers"] / customers * 100, 2
                )
                if customers
                else None,
                "share_of_customers_pct": None,
                "share_of_revenue_pct": round(bucket["revenue"] / total_revenue * 100, 2)
                if total_revenue
                else None,
                "definition": SEGMENT_DEFINITIONS.get(segment),
            }
        )
    return rows


def score_distribution(records: Sequence[Dict], field: str) -> List[Dict]:
    counts = {score: 0 for score in range(SCORE_MIN, SCORE_MAX + 1)}
    for record in records:
        counts[record[field]] = counts.get(record[field], 0) + 1
    return [{"score": score, "customers": counts[score]} for score in sorted(counts)]


def score_matrix(records: Sequence[Dict]) -> List[Dict]:
    """Customer counts for each recency × frequency cell."""
    cells: Dict[Tuple[int, int], int] = {}
    for record in records:
        key = (record["r_score"], record["f_score"])
        cells[key] = cells.get(key, 0) + 1
    return [
        {"r_score": r, "f_score": f, "customers": cells.get((r, f), 0)}
        for r in range(SCORE_MAX, SCORE_MIN - 1, -1)
        for f in range(SCORE_MIN, SCORE_MAX + 1)
    ]


def rfm_code_distribution(records: Sequence[Dict], limit: int = 12) -> List[Dict]:
    buckets: Dict[str, int] = {}
    for record in records:
        buckets[record["rfm_code"]] = buckets.get(record["rfm_code"], 0) + 1
    ranked = sorted(buckets.items(), key=lambda item: item[1], reverse=True)[:limit]
    return [{"rfm_code": code, "customers": count} for code, count in ranked]
