"""
Business Recommendation Engine (Part 10).

Generates data-driven recommendations from the VentureX dataset using
transparent, rule-based logic. Every recommendation cites the metric that
triggered it, the threshold applied and the data period used, so the "Why am
I seeing this?" panel can be populated directly from the DB row.

The engine is stateless: ``generate_recommendations`` recomputes everything
from the DB each call and upserts into the ``recommendation`` table by
( rule_name , city_or_segment ). That prevents duplicate rows across repeated
generation cycles while still allowing a rule to fire for a different city or
segment when the underlying data changes.

Financial-impact estimates are explicit scenario assumptions, never guaranteed
savings. Where impact cannot be computed reliably the field is null and the
explanation panel shows "Not enough data".
"""

import inspect
import json
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.analytics.metrics import percent_change, safe_pct
from app.analytics.queries import category_totals, city_totals, cogs_by_city, revenue_series
from app.api.deps import envelope
from app.core.errors import NotFoundError
from app.database.sa_models import (
    City,
    Competitor,
    Customer,
    Delivery,
    Expense,
    ImportedCompetitor,
    MarketResearch,
    Order,
    OrderItem,
    Product,
    Recommendation,
    RecommendationNote,
)
from app.database.session import engine
from app.schemas.recommendations import (
    ImpactAnalysisRow,
    PriorityAnalysisRow,
    RecommendationDetail,
    RecommendationNoteRow,
    RecommendationRow,
    RecommendationsData,
    RecommendationsSummary,
    RuleExplanation,
    ScoringBreakdown,
    InsightRow,
)
from app.services.filters import Filters

logger = logging.getLogger(__name__)

# Fields the user owns after a recommendation is generated. Regenerating must
# never overwrite them, or triage work (status, owner, target date, notes) is lost.
USER_MANAGED_FIELDS = ("status", "owner", "target_completion_date", "notes")
from app.services.scope import (
    data_range,
    order_scope,
    scope_subquery,
    totals_from_scope,
)
from app.utils.sql_compat import sql_date

# ---------------------------------------------------------------------------
# Constants & helpers
# ---------------------------------------------------------------------------

TODAY = datetime.utcnow().strftime("%Y-%m-%d")

CATEGORY_CHOICES = [
    "Revenue Growth",
    "Customer Retention",
    "Product Performance",
    "Marketing Optimization",
    "Financial Improvement",
    "Market Expansion",
]

PRIORITY_ORDER = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
CONFIDENCE_ORDER = {"High": 0, "Medium": 1, "Low": 2}


def _next_id() -> str:
    """Monotonic recommendation id of the form rec-0001."""
    with Session(engine) as s:
        rows = s.execute(
            select(Recommendation.id)
        ).scalars().all()
    nums = []
    for rid in rows:
        if rid and rid.startswith("rec-"):
            try:
                nums.append(int(rid[4:]))
            except ValueError:
                pass
    n = (max(nums) if nums else 0) + 1
    return f"rec-{n:04d}"


def _days_between_iso(a: Optional[str], b: Optional[str]) -> Optional[int]:
    """Signed day count between two ISO date strings, or None when either is missing."""
    if not a or not b:
        return None
    from datetime import date

    try:
        da = date.fromisoformat(a[:10])
        db = date.fromisoformat(b[:10])
    except ValueError:
        return None
    return (db - da).days


def _rule_explanation(
    rule_name: str,
    metric_label: str,
    current_value: Any,
    benchmark_value: Any,
    threshold: str,
    data_period: Dict[str, str],
    calculation: str,
    limitations: List[str],
    suggested_next_action: str,
) -> RuleExplanation:
    return RuleExplanation(
        rule_name=rule_name,
        metric_label=metric_label,
        current_value=current_value,
        benchmark_value=benchmark_value,
        threshold=threshold,
        data_period=data_period,
        calculation=calculation,
        limitations=limitations,
        suggested_next_action=suggested_next_action,
    )


def _scoring(
    impact: float, urgency: float, confidence: float, effort: float
) -> ScoringBreakdown:
    """Normalize four 0-10 scores into an overall 0-100 priority score.

    Formula: overall = (impact * 0.35 + urgency * 0.30 + confidence * 0.20
             + (10 - effort) * 0.15) * 10

    Impact and urgency carry the most weight; confidence dampens the score when
    the underlying data is thin; effort is inverted so low-effort wins score
    higher. The result is rounded to one decimal place.
    """
    overall = (impact * 0.35 + urgency * 0.30 + confidence * 0.20 + (10 - effort) * 0.15) * 10
    return ScoringBreakdown(
        impact_score=impact,
        urgency_score=urgency,
        confidence_score=confidence,
        effort_score=effort,
        overall_score=round(overall, 1),
        formula=(
            "overall = (impact*0.35 + urgency*0.30 + confidence*0.20 + (10-effort)*0.15) * 10"
        ),
        normalization="Each input is a 0-10 score; effort is inverted before weighting.",
    )


def _priority_from_overall(overall: float) -> str:
    if overall >= 70:
        return "Critical"
    if overall >= 50:
        return "High"
    if overall >= 30:
        return "Medium"
    return "Low"


def _confidence_label(metrics_available: int, metrics_total: int) -> Tuple[str, float]:
    """Map data completeness to a confidence label and 0-10 score.

    High  -> >= 80% of expected metrics present  (score 8-10)
    Medium -> 50-79%                              (score 5-7)
    Low   -> < 50%                               (score 1-4)
    """
    ratio = metrics_available / metrics_total if metrics_total else 0
    if ratio >= 0.8:
        label = "High"
        score = 8 + min(2, ratio - 0.8) * 10  # 8-10
    elif ratio >= 0.5:
        label = "Medium"
        score = 5 + min(2, ratio - 0.5) * 10  # 5-7
    else:
        label = "Low"
        score = max(1, min(4, ratio * 10))  # 1-4
    return label, round(score, 1)


def _city_perf(db: Session, effective: Filters) -> Dict[int, Dict]:
    """Per-city revenue, orders, AOV, COGS, gross profit, margin, delivery cost."""
    from app.analytics.queries import city_totals as _ct
    from app.analytics.metrics import safe_pct as _sp

    rows = _ct(db, effective)
    cogs_map = cogs_by_city(db, effective)
    delivery_map = _delivery_by_city(db, effective)
    out = {}
    for row in rows:
        cid = row["city_id"]
        rev = float(row["revenue"] or 0.0)
        cogs = cogs_map.get(cid, 0.0)
        out[cid] = {
            "revenue": round(rev, 2),
            "orders": int(row["orders"] or 0),
            "avg_order_value": round(rev / int(row["orders"] or 1), 2) if row["orders"] else None,
            "cogs": round(cogs, 2),
            "gross_profit": round(rev - cogs, 2),
            "gross_margin_pct": round(_sp(rev - cogs, rev), 2) if rev else None,
            "delivery_cost": round(delivery_map.get(cid, 0.0), 2),
        }
    return out


def _delivery_by_city(db: Session, effective: Filters) -> Dict[int, float]:
    start, end = data_range(db, effective)
    conditions = [
        Order.is_return == 0,
        sql_date(Order.order_date) >= start.isoformat(),
        sql_date(Order.order_date) <= end.isoformat(),
    ]
    rows = db.execute(
        select(
            Order.city_id,
            func.coalesce(func.sum(Delivery.delivery_cost), 0.0),
        )
        .join(Delivery, Delivery.order_id == Order.order_id)
        .where(*conditions)
        .group_by(Order.city_id)
    ).all()
    return {int(city_id): float(cost or 0.0) for city_id, cost in rows}


def _company_avg_aov(db: Session, effective: Filters) -> Optional[float]:
    totals = totals_from_scope(db, scope_subquery(effective))
    return round(totals.avg_order_value, 2) if totals.avg_order_value else None


def _company_avg_margin(db: Session, effective: Filters) -> Optional[float]:
    from app.analytics.financials import snapshot

    snap = snapshot(db, effective)
    return snap.get("gross_margin_pct")


def _customer_recency(db: Session, effective: Filters) -> Dict[str, Any]:
    """Per-customer last order date and order count in the effective window."""
    conditions = [
        Order.is_return == 0,
        Order.status == "completed",
        sql_date(Order.order_date) >= effective.start_date.isoformat(),
        sql_date(Order.order_date) <= effective.end_date.isoformat(),
    ]
    rows = db.execute(
        select(
            Order.customer_id,
            func.max(sql_date(Order.order_date)).label("last_order"),
            func.count(Order.id).label("orders"),
        )
        .where(*conditions)
        .group_by(Order.customer_id)
    ).all()
    return {
        row.customer_id: {"last_order": row.last_order, "orders": int(row.orders or 0)}
        for row in rows
    }


def _segment_repeat_rate(db: Session, effective: Filters) -> Dict[str, Dict]:
    """Repeat purchase rate per customer segment in the effective window."""
    from app.analytics.customers import per_customer_subquery

    pc = per_customer_subquery(effective)
    rows = db.execute(
        select(
            Customer.segment,
            func.count(Customer.id).label("customers"),
            func.coalesce(func.sum(case((pc.c.orders >= 1, 1), else_=0)), 0).label("active_customers"),
            func.coalesce(func.sum(case((pc.c.orders >= 2, 1), else_=0)), 0).label("repeaters"),
        )
        .join(pc, pc.c.customer_id == Customer.customer_id, isouter=True)
        .group_by(Customer.segment)
    ).all()
    out = {}
    for segment, customers, active, repeaters in rows:
        n = int(customers or 0)
        a = int(active or 0)
        r = int(repeaters or 0)
        out[segment or "Unsegmented"] = {
            "customers": n,
            "active_customers": a,
            "repeaters": r,
            "repeat_rate_pct": round(safe_pct(r, n), 2) if n else None,
        }
    return out


def _monthly_revenue_series(db: Session, effective: Filters) -> List[Dict]:
    return revenue_series(db, effective, "month")


def _month_over_month_changes(series: List[Dict]) -> List[Dict]:
    """Attach prev/change to each month point."""
    out = []
    for i, point in enumerate(series):
        prev = series[i - 1]["revenue"] if i > 0 else None
        change = percent_change(point["revenue"], prev)
        out.append(
            {
                "month": point["period"],
                "revenue": point["revenue"],
                "orders": point["orders"],
                "prev_revenue": prev,
                "change_pct": round(change, 2) if change is not None else None,
            }
        )
    return out


def _std_dev(values: List[float]) -> Optional[float]:
    """Population standard deviation, or None for < 2 values."""
    if len(values) < 2:
        return None
    mean = sum(values) / len(values)
    variance = sum((v - mean) ** 2 for v in values) / len(values)
    return variance**0.5


def _mean(values: List[float]) -> Optional[float]:
    return sum(values) / len(values) if values else None


# ---------------------------------------------------------------------------
# Recommendation rules
# ---------------------------------------------------------------------------

def _rule_revenue_declining_city(
    db: Session, effective: Filters, city_perf: Dict[int, Dict]
) -> List[Dict]:
    """Cities whose revenue declined vs the previous equal window."""
    results = []
    prev_start, prev_end = _previous_window_start_end(db, effective)
    if prev_start is None:
        return results
    prev_filters = effective.with_dates(prev_start, prev_end)
    prev_city = {r["city_id"]: r for r in city_totals(db, prev_filters)}
    company_avg = _company_avg_aov(db, effective)

    for cid, perf in city_perf.items():
        prev = prev_city.get(cid)
        if not prev or not prev["revenue"]:
            continue
        change = percent_change(perf["revenue"], prev["revenue"])
        if change is None or change >= -5:
            continue
        results.append(
            {
                "city_id": cid,
                "city": _city_name(db, cid),
                "revenue": perf["revenue"],
                "prev_revenue": round(prev["revenue"], 2),
                "change_pct": round(change, 2),
                "orders": perf["orders"],
                "aov": perf["avg_order_value"],
                "company_avg_aov": company_avg,
            }
        )
    return results


def _rule_high_potential_category(
    db: Session, effective: Filters
) -> List[Dict]:
    """Categories with high revenue and above-average margin."""
    rows = category_totals(db, effective)
    if not rows:
        return []
    total_rev = sum(r["revenue"] for r in rows)
    company_margin = _company_avg_margin(db, effective)
    results = []
    for row in rows:
        if row["revenue"] <= 0:
            continue
        share = safe_pct(row["revenue"], total_rev)
        margin = row["gross_margin_pct"]
        # High potential: top-half revenue AND margin above company average (when available)
        if share and share >= 10 and (company_margin is None or (margin is not None and margin >= company_margin)):
            results.append(
                {
                    "category": row["category"],
                    "revenue": row["revenue"],
                    "units": row["units"],
                    "gross_margin_pct": margin,
                    "share_of_revenue_pct": round(share, 2),
                    "company_avg_margin": company_margin,
                }
            )
    return results


def _rule_declining_month(
    db: Session, effective: Filters
) -> List[Dict]:
    """Months with a revenue drop exceeding one standard deviation of monthly changes."""
    series = _monthly_revenue_series(db, effective)
    if len(series) < 2:
        return []
    changes = [m["revenue"] for m in _month_over_month_changes(series)]
    drops = [c for c in changes if c is not None and c < 0]
    std = _std_dev([-c for c in drops]) if drops else None
    threshold = std * 0.75 if std else None
    results = []
    for point in _month_over_month_changes(series):
        if point["change_pct"] is None:
            continue
        if threshold is None or point["change_pct"] <= -threshold:
            results.append(
                {
                    "month": point["month"],
                    "revenue": point["revenue"],
                    "prev_revenue": point["prev_revenue"],
                    "change_pct": point["change_pct"],
                    "orders": point["orders"],
                    "threshold_pct": round(threshold, 2) if threshold else None,
                    "std_dev": round(std, 2) if std else None,
                }
            )
    return results


def _rule_increasing_demand_product(
    db: Session, effective: Filters
) -> List[Dict]:
    """Products with positive monthly revenue trend and below-median units."""
    from app.services.product_service import _product_monthly_map, _trend_slope, _percentile

    products = _active_products(db, effective)
    if not products:
        return []
    monthly = _product_monthly_map(db, effective)
    units_vals = [p["units"] for p in products]
    median_units = _percentile(units_vals, 0.5) or 0
    results = []
    for p in products:
        per_product = monthly.get(p["product_id"], {})
        if len(per_product) < 2:
            continue
        slope = _trend_slope(sorted(per_product.keys()), per_product)
        if slope is None or slope <= 0:
            continue
        if p["units"] >= median_units:
            continue
        results.append(
            {
                "product_id": p["product_id"],
                "name": p["name"],
                "category": p["category"],
                "units": p["units"],
                "revenue": p["revenue"],
                "monthly_trend_slope": round(slope, 2),
                "median_units": round(median_units, 2),
                "growth_rate": p.get("order_growth_rate"),
            }
        )
    return results


def _rule_low_aov_city(
    db: Session, effective: Filters, city_perf: Dict[int, Dict]
) -> List[Dict]:
    """Cities with AOV below company average and room to improve."""
    company_avg = _company_avg_aov(db, effective)
    if company_avg is None:
        return []
    results = []
    for cid, perf in city_perf.items():
        aov = perf["avg_order_value"]
        if aov is None or aov >= company_avg:
            continue
        gap = company_avg - aov
        results.append(
            {
                "city_id": cid,
                "city": _city_name(db, cid),
                "aov": aov,
                "company_avg_aov": company_avg,
                "gap": round(gap, 2),
                "orders": perf["orders"],
                "revenue": perf["revenue"],
            }
        )
    return results


def _rule_revenue_concentration(
    db: Session, effective: Filters
) -> List[Dict]:
    """Cities contributing >= 25% of revenue."""
    rows = city_totals(db, effective)
    total = sum(r["revenue"] for r in rows)
    if not total:
        return []
    results = []
    for row in rows:
        share = safe_pct(row["revenue"], total)
        if share and share >= 25:
            results.append(
                {
                    "city_id": row["city_id"],
                    "city": row["city"],
                    "revenue": row["revenue"],
                    "share_of_revenue_pct": round(share, 2),
                    "orders": row["orders"],
                    "total_revenue": round(total, 2),
                }
            )
    return results


def _rule_at_risk_customers(
    db: Session, effective: Filters
) -> List[Dict]:
    """Customers in At Risk segment with declining recent activity."""
    from app.services.customer_service import segments

    seg_data = segments(db, effective)
    at_risk = next((s for s in seg_data["segments"] if s["segment"] == "At Risk"), None)
    if not at_risk:
        return []
    recency = _customer_recency(db, effective)
    at_risk_customers = _at_risk_customer_ids(db)
    results = {
        "segment": "At Risk",
        "customers": at_risk["customers"],
        "active_customers": at_risk["active_customers"],
        "revenue": at_risk["revenue"],
        "repeat_rate_pct": at_risk["repeat_purchase_rate_pct"],
        "high_value_at_risk": 0,
        "avg_days_since_order": None,
        "total_at_risk_revenue": at_risk["revenue"],
    }
    high_value = 0
    days_list = []
    for cid in at_risk_customers:
        info = recency.get(cid)
        if not info:
            continue
        days = _days_between_iso(info["last_order"], effective.end_date.isoformat())
        if days is not None:
            days_list.append(days)
        if info["orders"] >= 2:
            high_value += 1
    if days_list:
        results["avg_days_since_order"] = round(sum(days_list) / len(days_list), 1)
    results["high_value_at_risk"] = high_value
    return [results]


def _at_risk_customer_ids(db: Session) -> List[str]:
    rows = db.execute(
        select(Customer.customer_id).where(Customer.churn_risk == "At Risk")
    ).scalars().all()
    return list(rows)


def _rule_poor_repeat_city(
    db: Session, effective: Filters, city_perf: Dict[int, Dict]
) -> List[Dict]:
    """Cities with repeat purchase rate below 15%."""
    from app.analytics.customers import per_customer_subquery

    start, end = data_range(db, effective)
    effective = effective.with_dates(start, end)
    pc = per_customer_subquery(effective)
    rows = db.execute(
        select(
            Order.city_id,
            func.count(func.distinct(Order.customer_id)).label("active"),
            func.count(func.distinct(Order.customer_id)).label("repeaters"),
        )
        .where(*[
            Order.is_return == 0,
            Order.status == "completed",
            sql_date(Order.order_date) >= start.isoformat(),
            sql_date(Order.order_date) <= end.isoformat(),
        ])
        .group_by(Order.city_id)
    ).all()
    # Compute repeat rate properly
    repeat_rows = db.execute(
        select(
            Order.city_id,
            func.count(func.distinct(Order.customer_id)).label("active_customers"),
            func.count(Order.customer_id).label("total_orders"),
        )
        .where(*[
            Order.is_return == 0,
            Order.status == "completed",
            sql_date(Order.order_date) >= start.isoformat(),
            sql_date(Order.order_date) <= end.isoformat(),
        ])
        .group_by(Order.city_id)
    ).all()
    multi_order_customers = db.execute(
        select(Order.customer_id, Order.city_id)
        .where(*[
            Order.is_return == 0,
            Order.status == "completed",
            sql_date(Order.order_date) >= start.isoformat(),
            sql_date(Order.order_date) <= end.isoformat(),
        ])
        .group_by(Order.customer_id, Order.city_id)
        .having(func.count(Order.id) >= 2)
    ).all()
    multi_by_city = {}
    for cust_id, city_id in multi_order_customers:
        multi_by_city.setdefault(int(city_id), set()).add(cust_id)

    results = []
    active_by_city = {int(r.city_id): int(r.active_customers or 0) for r in repeat_rows}
    for cid, perf in city_perf.items():
        active = active_by_city.get(cid, 0)
        repeaters = len(multi_by_city.get(cid, set()))
        rate = safe_pct(repeaters, active) if active else None
        if rate is None or rate >= 15:
            continue
        results.append(
            {
                "city_id": cid,
                "city": _city_name(db, cid),
                "active_customers": active,
                "repeaters": repeaters,
                "repeat_rate_pct": round(rate, 2),
                "revenue": perf["revenue"],
                "orders": perf["orders"],
            }
        )
    return results


def _rule_declining_segment(
    db: Session, effective: Filters
) -> List[Dict]:
    """Customer segments with repeat rate below company average."""
    seg_data = _segment_repeat_rate(db, effective)
    company_rate = _customer_repeat_rate(db, effective)
    results = []
    for segment, data in seg_data.items():
        rate = data["repeat_rate_pct"]
        if rate is None or company_rate is None or rate >= company_rate:
            continue
        results.append(
            {
                "segment": segment,
                "customers": data["customers"],
                "repeat_rate_pct": rate,
                "company_avg_repeat_rate": company_rate,
                "active_customers": data["active_customers"],
                "revenue": None,  # computed below
            }
        )
    # Add revenue per segment
    from app.services.customer_service import segments as seg_rev
    seg_rev_data = seg_rev(db, effective)
    for r in results:
        match = next((s for s in seg_rev_data["segments"] if s["segment"] == r["segment"]), None)
        r["revenue"] = match["revenue"] if match else None
    return results


def _customer_repeat_rate(db: Session, effective: Filters) -> Optional[float]:
    from app.analytics.customers import retention_summary

    ret = retention_summary(db, effective)
    return ret.get("retention_rate_pct")


def _rule_declining_hv_customer(
    db: Session, effective: Filters
) -> List[Dict]:
    """High-value customers (lifetime_value >= company 75th percentile) with declining frequency."""
    from app.analytics.metrics import median

    hv_threshold = _high_value_threshold(db, effective)
    if hv_threshold is None:
        return []
    recency = _customer_recency(db, effective)
    hv_customers = _high_value_customer_ids(db, hv_threshold)
    results = []
    for cid in hv_customers:
        info = recency.get(cid)
        if not info:
            continue
        days = _days_between_iso(info["last_order"], effective.end_date.isoformat())
        if days is not None and days > 30:
            results.append(
                {
                    "customer_id": cid,
                    "days_since_order": days,
                    "orders_in_window": info["orders"],
                    "hv_threshold": hv_threshold,
                }
            )
    return results


def _high_value_threshold(db: Session, effective: Filters) -> Optional[float]:
    from app.analytics.customers import per_customer_subquery

    pc = per_customer_subquery(effective)
    rows = db.execute(select(pc.c.revenue)).all()
    values = [float(r.revenue or 0) for r in rows if r.revenue]
    return _percentile(values, 0.75) if values else None


def _high_value_customer_ids(db: Session, threshold: float) -> List[str]:
    rows = db.execute(
        select(Customer.customer_id).where(
            Customer.lifetime_value >= threshold
        )
    ).scalars().all()
    return list(rows)


def _percentile(values: List[float], fraction: float) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    idx = min(int(round((len(ordered) - 1) * fraction)), len(ordered) - 1)
    return ordered[idx]


def _rule_high_margin_product(
    db: Session, effective: Filters
) -> List[Dict]:
    """Products with above-average margin and strong volume."""
    from app.services.product_service import _products, _rank, PROFIT_SORTS

    effective = effective.with_dates(*data_range(db, effective))
    _, products = _products(db, effective)
    if not products:
        return []
    company_margin = _company_avg_margin(db, effective)
    ranked = _rank(products, PROFIT_SORTS, "margin")
    results = []
    for p in ranked[:15]:
        margin = p["gross_margin_pct"]
        if margin is None:
            continue
        if company_margin is not None and margin < company_margin:
            continue
        if p["units"] < 50:
            continue
        results.append(
            {
                "product_id": p["product_id"],
                "name": p["name"],
                "category": p["category"],
                "gross_margin_pct": margin,
                "units": p["units"],
                "revenue": p["revenue"],
                "company_avg_margin": company_margin,
            }
        )
    return results


def _rule_weak_product(
    db: Session, effective: Filters
) -> List[Dict]:
    """Products with zero units or very low revenue in the window."""
    from app.services.product_service import _products, _low_performer_reasons, _low_performer_threshold

    effective = effective.with_dates(*data_range(db, effective))
    _, products = _products(db, effective)
    if not products:
        return []
    reference, threshold = _low_performer_threshold(products)
    results = []
    for p in products:
        reasons = _low_performer_reasons(p, reference, threshold)
        if not reasons:
            continue
        results.append(
            {
                "product_id": p["product_id"],
                "name": p["name"],
                "category": p["category"],
                "units": p["units"],
                "revenue": p["revenue"],
                "gross_margin_pct": p["gross_margin_pct"],
                "reasons": reasons,
                "median_revenue": round(reference, 2),
            }
        )
    return results


def _rule_category_opportunity(
    db: Session, effective: Filters
) -> List[Dict]:
    """Categories with below-average revenue share but above-average margin."""
    rows = category_totals(db, effective)
    if not rows:
        return []
    total = sum(r["revenue"] for r in rows)
    company_margin = _company_avg_margin(db, effective)
    avg_share = 100 / len(rows) if rows else 0
    results = []
    for row in rows:
        share = safe_pct(row["revenue"], total)
        margin = row["gross_margin_pct"]
        if share is None or margin is None:
            continue
        if share < avg_share * 0.5:
            continue
        if company_margin is not None and margin < company_margin:
            continue
        results.append(
            {
                "category": row["category"],
                "revenue": row["revenue"],
                "share_of_revenue_pct": round(share, 2),
                "gross_margin_pct": margin,
                "company_avg_margin": company_margin,
                "units": row["units"],
                "avg_share": round(avg_share, 2),
            }
        )
    return results


def _rule_campaign_positive_roi(
    db: Session, effective: Filters
) -> List[Dict]:
    """Campaigns with positive ROI based on attributed revenue vs spend."""
    from app.services.marketing_service import roi as campaign_roi

    roi_data = campaign_roi(db, effective)
    results = []
    for campaign in roi_data.get("per_campaign", []):
        roi = campaign.get("roi_pct")
        if roi is None or roi <= 0:
            continue
        results.append(
            {
                "campaign_id": campaign["campaign_id"],
                "name": campaign["name"],
                "channel": campaign["channel"],
                "spend": campaign["spend"],
                "attributed_revenue": campaign["attributed_revenue"],
                "roi_pct": roi,
                "attributed_orders": campaign["attributed_orders"],
                "cac": campaign.get("cac"),
            }
        )
    return results


def _rule_campaign_poor_performance(
    db: Session, effective: Filters
) -> List[Dict]:
    """Campaigns with negative or very low ROI."""
    from app.services.marketing_service import roi as campaign_roi

    roi_data = campaign_roi(db, effective)
    results = []
    for campaign in roi_data.get("per_campaign", []):
        roi = campaign.get("roi_pct")
        spend = campaign.get("spend", 0)
        if roi is not None and roi < 0 and spend and spend > 0:
            results.append(
                {
                    "campaign_id": campaign["campaign_id"],
                    "name": campaign["name"],
                    "channel": campaign["channel"],
                    "spend": spend,
                    "attributed_revenue": campaign["attributed_revenue"],
                    "roi_pct": roi,
                    "attributed_orders": campaign["attributed_orders"],
                }
            )
    return results


def _rule_excessive_discounting(
    db: Session, effective: Filters
) -> List[Dict]:
    """High discount share relative to revenue."""
    from app.services.scope import discount_spend_from_scope

    scope = scope_subquery(effective)
    totals = totals_from_scope(db, scope)
    discounts = discount_spend_from_scope(db, scope)
    if not totals.revenue:
        return []
    discount_share = safe_pct(discounts, totals.revenue)
    if discount_share is None or discount_share < 5:
        return []
    discounted_orders = db.execute(
        select(func.count(scope.c.order_id))
        .select_from(scope)
        .where(scope.c.discount_id.isnot(None))
    ).scalar() or 0
    results = [
        {
            "discount_spend": round(discounts, 2),
            "total_revenue": round(totals.revenue, 2),
            "discount_share_pct": round(discount_share, 2),
            "discounted_orders": int(discounted_orders),
            "discounted_order_share_pct": round(
                safe_pct(discounted_orders, totals.orders) or 0, 2
            ),
            "avg_order_value": round(totals.avg_order_value, 2)
            if totals.avg_order_value
            else None,
        }
    ]
    return results


def _rule_discount_vs_no_discount(
    db: Session, effective: Filters
) -> List[Dict]:
    """Compare discounted vs non-discounted order AOV."""
    start, end = data_range(db, effective)
    effective = effective.with_dates(start, end)
    scope = scope_subquery(effective)
    discounted = db.execute(
        select(
            func.count(scope.c.order_id).label("orders"),
            func.coalesce(func.sum(scope.c.order_value), 0.0).label("revenue"),
        )
        .select_from(scope)
        .where(scope.c.discount_id.isnot(None))
    ).one()
    non_discounted = db.execute(
        select(
            func.count(scope.c.order_id).label("orders"),
            func.coalesce(func.sum(scope.c.order_value), 0.0).label("revenue"),
        )
        .select_from(scope)
        .where(scope.c.discount_id.is_(None))
    ).one()
    d_orders = int(discounted[0] or 0)
    d_rev = float(discounted[1] or 0)
    nd_orders = int(non_discounted[0] or 0)
    nd_rev = float(non_discounted[1] or 0)
    if d_orders == 0 or nd_orders == 0:
        return []
    d_aov = d_rev / d_orders
    nd_aov = nd_rev / nd_orders
    diff = d_aov - nd_aov
    results = [
        {
            "discounted_aov": round(d_aov, 2),
            "non_discounted_aov": round(nd_aov, 2),
            "aov_difference": round(diff, 2),
            "discounted_orders": d_orders,
            "non_discounted_orders": nd_orders,
            "discounted_revenue": round(d_rev, 2),
            "non_discounted_revenue": round(nd_rev, 2),
        }
    ]
    return results


def _rule_target_segment_opportunity(
    db: Session, effective: Filters
) -> List[Dict]:
    """Segments with high potential but low campaign coverage."""
    from app.services.customer_service import segments

    seg_data = segments(db, effective)
    results = []
    for seg in seg_data.get("segments", []):
        if seg["customers"] < 50:
            continue
        revenue_per_customer = seg["revenue"] / seg["customers"] if seg["customers"] else 0
        if revenue_per_customer > 500 and seg["active_customers"] / seg["customers"] < 0.5:
            results.append(
                {
                    "segment": seg["segment"],
                    "customers": seg["customers"],
                    "active_customers": seg["active_customers"],
                    "revenue": seg["revenue"],
                    "revenue_per_customer": round(revenue_per_customer, 2),
                    "activity_rate_pct": round(
                        safe_pct(seg["active_customers"], seg["customers"]) or 0, 2
                    ),
                }
            )
    return results


def _rule_expense_increase(
    db: Session, effective: Filters
) -> List[Dict]:
    """Expense categories with increasing trend."""
    from app.analytics.queries import expense_rows

    rows = expense_rows(db, effective)
    if not rows:
        return []
    by_category = {}
    for row in rows:
        by_category.setdefault(row["category"], []).append(float(row["amount"]))
    results = []
    for category, amounts in by_category.items():
        if len(amounts) < 2:
            continue
        changes = [amounts[i] - amounts[i - 1] for i in range(1, len(amounts))]
        avg_change = sum(changes) / len(changes)
        if avg_change > 0:
            results.append(
                {
                    "category": category,
                    "total_amount": round(sum(amounts), 2),
                    "records": len(amounts),
                    "avg_monthly_change": round(avg_change, 2),
                    "is_fixed": rows[0]["is_fixed"] if rows else False,
                }
            )
    return results


def _rule_low_margin_city(
    db: Session, effective: Filters, city_perf: Dict[int, Dict]
) -> List[Dict]:
    """Cities with gross margin below 25%."""
    results = []
    for cid, perf in city_perf.items():
        margin = perf["gross_margin_pct"]
        if margin is None or margin >= 25:
            continue
        results.append(
            {
                "city_id": cid,
                "city": _city_name(db, cid),
                "gross_margin_pct": margin,
                "revenue": perf["revenue"],
                "gross_profit": perf["gross_profit"],
                "cogs": perf["cogs"],
                "delivery_cost": perf["delivery_cost"],
            }
        )
    return results


def _rule_weak_city_profitability(
    db: Session, effective: Filters, city_perf: Dict[int, Dict]
) -> List[Dict]:
    """Cities with negative contribution profit (revenue - cogs - delivery)."""
    results = []
    for cid, perf in city_perf.items():
        contribution = perf["gross_profit"] - perf["delivery_cost"]
        if contribution >= 0:
            continue
        results.append(
            {
                "city_id": cid,
                "city": _city_name(db, cid),
                "revenue": perf["revenue"],
                "gross_profit": perf["gross_profit"],
                "delivery_cost": perf["delivery_cost"],
                "contribution_profit": round(contribution, 2),
                "orders": perf["orders"],
            }
        )
    return results


def _rule_high_delivery_cost_city(
    db: Session, effective: Filters, city_perf: Dict[int, Dict]
) -> List[Dict]:
    """Cities with delivery cost per order above company average."""
    avg_delivery = _avg_delivery_cost(db, effective)
    if avg_delivery is None:
        return []
    results = []
    for cid, perf in city_perf.items():
        dc = perf["delivery_cost"]
        if dc <= avg_delivery:
            continue
        results.append(
            {
                "city_id": cid,
                "city": _city_name(db, cid),
                "delivery_cost": dc,
                "company_avg_delivery": round(avg_delivery, 2),
                "premium": round(dc - avg_delivery, 2),
                "orders": perf["orders"],
            }
        )
    return results


def _avg_delivery_cost(db: Session, effective: Filters) -> Optional[float]:
    start, end = data_range(db, effective)
    conditions = [
        Order.is_return == 0,
        sql_date(Order.order_date) >= start.isoformat(),
        sql_date(Order.order_date) <= end.isoformat(),
    ]
    row = db.execute(
        select(
            func.coalesce(func.sum(Delivery.delivery_cost), 0.0),
            func.count(Delivery.order_id),
        )
        .join(Order, Order.order_id == Delivery.order_id)
        .where(*conditions)
    ).one()
    total_cost = float(row[0] or 0)
    count = int(row[1] or 0)
    return round(total_cost / count, 2) if count else None


def _rule_break_even_challenge(
    db: Session, effective: Filters
) -> List[Dict]:
    """Cities where contribution profit is low relative to order volume."""
    results = []
    for cid, perf in _city_perf(db, effective).items():
        contribution = perf["gross_profit"] - perf["delivery_cost"]
        per_order = contribution / perf["orders"] if perf["orders"] else 0
        if per_order >= 0:
            continue
        results.append(
            {
                "city_id": cid,
                "city": _city_name(db, cid),
                "per_order_contribution": round(per_order, 2),
                "revenue": perf["revenue"],
                "orders": perf["orders"],
                "gross_profit": perf["gross_profit"],
                "delivery_cost": perf["delivery_cost"],
            }
        )
    return results


def _rule_cost_control_opportunity(
    db: Session, effective: Filters
) -> List[Dict]:
    """Expense categories with high total spend that may have optimization potential."""
    from app.analytics.queries import expense_rows

    rows = expense_rows(db, effective)
    if not rows:
        return []
    total = sum(float(r["amount"]) for r in rows)
    results = []
    for row in rows:
        share = safe_pct(float(row["amount"]), total)
        if share and share >= 10:
            results.append(
                {
                    "category": row["category"],
                    "amount": round(float(row["amount"]), 2),
                    "share_of_expenses_pct": round(share, 2),
                    "is_fixed": bool(row["is_fixed"]),
                    "records": 1,
                    "description": row.get("description"),
                }
            )
    return results


def _rule_strong_opportunity_city(
    db: Session, effective: Filters
) -> List[Dict]:
    """Cities with high opportunity score from Part 9."""
    from app.services.market_service import compute_scores

    scores = compute_scores(db, effective)
    results = []
    for r in scores.scored_cities:
        if r.opportunity_score is None or r.opportunity_score < 5:
            continue
        results.append(
            {
                "city_id": r.city_id,
                "city": r.city,
                "opportunity_score": r.opportunity_score,
                "rank": r.rank,
                "population_estimate": r.population_estimate,
                "existing_customers": r.existing_customers,
                "gross_margin_pct": r.gross_margin_pct,
                "delivery_cost": r.delivery_cost,
                "has_quickbite_center": r.has_quickbite_center,
                "data_confidence": r.data_confidence,
            }
        )
    return results


def _rule_insufficient_market_research(
    db: Session, effective: Filters
) -> List[Dict]:
    """Cities without imported market research."""
    city_ids_with_research = set(
        db.execute(select(MarketResearch.city_id)).scalars().all()
    )
    all_cities = db.execute(select(City.id, City.name)).all()
    results = []
    for city_id, city_name in all_cities:
        if city_id in city_ids_with_research:
            continue
        results.append(
            {
                "city_id": city_id,
                "city": city_name,
                "existing_customers": _city_existing_customers(db, city_id),
                "has_quickbite_center": _city_has_center(db, city_id),
            }
        )
    return results


def _rule_high_competitive_intensity(
    db: Session, effective: Filters
) -> List[Dict]:
    """Cities with high competitor count."""
    demo = db.execute(
        select(Competitor.city_id, func.count(Competitor.id).label("count"))
        .group_by(Competitor.city_id)
    ).all()
    imp = db.execute(
        select(ImportedCompetitor.city_id, func.count(ImportedCompetitor.id).label("count"))
        .group_by(ImportedCompetitor.city_id)
    ).all()
    demo_d = {int(c.city_id): int(c.count) for c in demo}
    imp_d = {int(c.city_id): int(c.count) for c in imp}
    results = []
    for cid in set(demo_d) | set(imp_d):
        total = demo_d.get(cid, 0) + imp_d.get(cid, 0)
        if total < 3:
            continue
        results.append(
            {
                "city_id": cid,
                "city": _city_name(db, cid),
                "demo_competitors": demo_d.get(cid, 0),
                "imported_competitors": imp_d.get(cid, 0),
                "total_competitors": total,
            }
        )
    return results


def _rule_expansion_validation_needed(
    db: Session, effective: Filters
) -> List[Dict]:
    """Cities with opportunity score but insufficient data confidence."""
    from app.services.market_service import compute_scores

    scores = compute_scores(db, effective)
    results = []
    for r in scores.scored_cities:
        if r.opportunity_score is None:
            continue
        if r.data_confidence == "imported research available":
            continue
        if r.opportunity_score < 4:
            continue
        results.append(
            {
                "city_id": r.city_id,
                "city": r.city,
                "opportunity_score": r.opportunity_score,
                "rank": r.rank,
                "data_confidence": r.data_confidence,
                "gross_margin_pct": r.gross_margin_pct,
                "delivery_cost": r.delivery_cost,
                "population_estimate": r.population_estimate,
                "existing_customers": r.existing_customers,
                "has_quickbite_center": r.has_quickbite_center,
            }
        )
    return results


def _rule_expansion_operational_risk(
    db: Session, effective: Filters
) -> List[Dict]:
    """Cities without QuickBite center and low opportunity score."""
    from app.services.market_service import compute_scores

    scores = compute_scores(db, effective)
    results = []
    for r in scores.scored_cities:
        if r.opportunity_score is None:
            continue
        if r.city_id not in _cities_without_center(db):
            continue
        if r.gross_margin_pct is not None and r.gross_margin_pct > 40:
            continue
        results.append(
            {
                "city_id": r.city_id,
                "city": r.city,
                "opportunity_score": r.opportunity_score,
                "rank": r.rank,
                "has_quickbite_center": bool(r.has_quickbite_center),
                "gross_margin_pct": r.gross_margin_pct,
                "delivery_cost": r.delivery_cost,
            }
        )
    return results


def _city_existing_customers(db: Session, city_id: int) -> int:
    city = db.get(City, city_id)
    return int(city.existing_quickbite_customers) if city else 0


def _city_has_center(db: Session, city_id: int) -> bool:
    city = db.get(City, city_id)
    return bool(city.has_quickbite_center) if city else False


def _cities_without_center(db: Session) -> List[int]:
    rows = db.execute(
        select(City.id).where(City.has_quickbite_center == 0)
    ).scalars().all()
    return list(rows)


def _active_products(db: Session, effective: Filters) -> List[Dict]:
    from app.services.product_service import _products

    effective = effective.with_dates(*data_range(db, effective))
    _, products = _products(db, effective)
    return products


def _city_name(db: Session, city_id: int) -> Optional[str]:
    city = db.get(City, city_id)
    return city.name if city else None


def _previous_window_start_end(
    db: Session, effective: Filters
) -> Tuple[Optional[str], Optional[str]]:
    """Return (prev_start, prev_end) for the equal-length window before effective."""
    from app.services.scope import previous_period_filters

    _, prev_start, prev_end = previous_period_filters(db, effective)
    return (prev_start.isoformat() if prev_start else None, prev_end.isoformat() if prev_end else None)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

RULES = [
    # Revenue Growth
    ("revenue_declining_city", _rule_revenue_declining_city, "Revenue Growth"),
    ("high_potential_category", _rule_high_potential_category, "Revenue Growth"),
    ("declining_month", _rule_declining_month, "Revenue Growth"),
    ("increasing_demand_product", _rule_increasing_demand_product, "Revenue Growth"),
    ("low_aov_city", _rule_low_aov_city, "Revenue Growth"),
    ("revenue_concentration", _rule_revenue_concentration, "Revenue Growth"),
    # Customer Retention
    ("at_risk_customers", _rule_at_risk_customers, "Customer Retention"),
    ("poor_repeat_city", _rule_poor_repeat_city, "Customer Retention"),
    ("declining_segment", _rule_declining_segment, "Customer Retention"),
    ("declining_hv_customer", _rule_declining_hv_customer, "Customer Retention"),
    # Product Performance
    ("high_margin_product", _rule_high_margin_product, "Product Performance"),
    ("weak_product", _rule_weak_product, "Product Performance"),
    ("category_opportunity", _rule_category_opportunity, "Product Performance"),
    # Marketing Optimization
    ("campaign_positive_roi", _rule_campaign_positive_roi, "Marketing Optimization"),
    ("campaign_poor_performance", _rule_campaign_poor_performance, "Marketing Optimization"),
    ("excessive_discounting", _rule_excessive_discounting, "Marketing Optimization"),
    ("discount_vs_no_discount", _rule_discount_vs_no_discount, "Marketing Optimization"),
    ("target_segment_opportunity", _rule_target_segment_opportunity, "Marketing Optimization"),
    # Financial Improvement
    ("expense_increase", _rule_expense_increase, "Financial Improvement"),
    ("low_margin_city", _rule_low_margin_city, "Financial Improvement"),
    ("weak_city_profitability", _rule_weak_city_profitability, "Financial Improvement"),
    ("high_delivery_cost_city", _rule_high_delivery_cost_city, "Financial Improvement"),
    ("break_even_challenge", _rule_break_even_challenge, "Financial Improvement"),
    ("cost_control_opportunity", _rule_cost_control_opportunity, "Financial Improvement"),
    # Market Expansion
    ("strong_opportunity_city", _rule_strong_opportunity_city, "Market Expansion"),
    ("insufficient_market_research", _rule_insufficient_market_research, "Market Expansion"),
    ("high_competitive_intensity", _rule_high_competitive_intensity, "Market Expansion"),
    ("expansion_validation_needed", _rule_expansion_validation_needed, "Market Expansion"),
    ("expansion_operational_risk", _rule_expansion_operational_risk, "Market Expansion"),
]


def generate_recommendations(db: Session, filters: Filters) -> RecommendationsData:
    """Run all rules and upsert recommendations into the DB."""
    effective = filters.with_dates(*data_range(db, filters))
    city_perf = _city_perf(db, effective)

    # Collect raw matches from every rule
    raw_matches: List[Dict] = []
    for rule_name, rule_fn, category in RULES:
        try:
            # Rules take (db, effective) or (db, effective, city_perf).
            takes_city_perf = len(inspect.signature(rule_fn).parameters) >= 3
            matches = (
                rule_fn(db, effective, city_perf)
                if takes_city_perf
                else rule_fn(db, effective)
            )
        except Exception:
            logger.exception("Recommendation rule %r failed; it returned no matches", rule_name)
            matches = []
        for m in matches:
            m["_rule_name"] = rule_name
            m["_category"] = category
            raw_matches.append(m)

    # Deduplicate and build recommendation rows
    seen = set()
    recommendations = []
    for raw in raw_matches:
        key = _dedup_key(raw)
        if key in seen:
            continue
        seen.add(key)
        rec = _build_recommendation(db, raw, effective)
        recommendations.append(rec)

    # Persist
    _upsert_recommendations(db, recommendations)

    # Summary
    total = len(recommendations)
    high_priority = sum(1 for r in recommendations if r["priority"] in ("Critical", "High"))
    pending = sum(1 for r in recommendations if r["status"] == "Pending")
    accepted = sum(1 for r in recommendations if r["status"] == "Accepted")
    in_progress = sum(1 for r in recommendations if r["status"] == "In Progress")
    completed = sum(1 for r in recommendations if r["status"] == "Completed")
    rejected = sum(1 for r in recommendations if r["status"] == "Rejected")

    avg_priority = round(sum(r["overall_score"] for r in recommendations) / total, 1) if total else None
    avg_completeness = round(sum(r["confidence_score"] for r in recommendations) / total, 1) if total else None
    return RecommendationsData(
        recommendations=recommendations,
        summary=RecommendationsSummary(
            total_recommendations=total,
            high_and_critical_priority=high_priority,
            estimated_revenue_impact=_estimate_revenue_improvement(recommendations),
            estimated_cost_reduction=_estimate_cost_reduction(recommendations),
            average_priority_score=avg_priority,
            average_data_completeness=avg_completeness,
        ),
    )


def get_recommendations(db: Session, filters: Filters) -> List[Dict[str, Any]]:
    """Return the full recommendation list as plain dicts (used by reports)."""
    data = generate_recommendations(db, filters)
    return [rec.model_dump() for rec in data.recommendations]


def get_recommendations_summary(db: Session, filters: Filters) -> RecommendationsSummary:
    """Alias kept for existing callers; returns the recommendation summary."""
    return get_summary(db, filters)


def _dedup_key(raw: Dict) -> Tuple[str, ...]:
    """Unique key per (rule, city/segment, dimension)."""
    rule = raw.get("_rule_name", "")
    category = raw.get("_category", "")
    city = raw.get("city_id") or raw.get("city")
    segment = raw.get("segment")
    product = raw.get("product_id")
    campaign = raw.get("campaign_id")
    category_name = raw.get("category")
    month = raw.get("month")
    parts = [rule or "", category or ""]
    if city:
        parts.append(str(city))
    if segment:
        parts.append(segment)
    if product:
        parts.append(product)
    if campaign:
        parts.append(campaign)
    if category_name:
        parts.append(category_name)
    if month:
        parts.append(month)
    return tuple(parts)


def _build_recommendation(
    db: Session, raw: Dict, effective: Filters
) -> Dict[str, Any]:
    rule_name = raw["_rule_name"]
    category = raw["_category"]

    title, description, observation, metrics, impact, action, outcome, resources, city_or_segment = _rule_content(rule_name, raw)

    # Scoring
    impact_score, urgency_score, confidence_score, effort_score = _score_rule(rule_name, raw, effective)
    overall = _scoring(impact_score, urgency_score, confidence_score, effort_score).overall_score
    priority = _priority_from_overall(overall)
    confidence_label, confidence_val = _confidence_label(
        _metrics_available_count(rule_name, raw), _metrics_total_count(rule_name, raw)
    )

    # Use the higher of computed confidence and rule-specific override
    confidence = confidence_label

    return {
        "id": "",
        "title": title,
        "category": category,
        "description": description,
        "supporting_observation": observation,
        "supporting_metrics": metrics,
        "business_impact": impact,
        "priority": priority,
        "confidence": confidence,
        "suggested_action": action,
        "expected_outcome": outcome,
        "required_resources": resources,
        "city_or_segment": city_or_segment,
        "status": "Pending",
        "created_at": TODAY,
        "rule_name": rule_name,
        "impact_score": impact_score,
        "urgency_score": urgency_score,
        "confidence_score": confidence_val,
        "effort_score": effort_score,
        "overall_score": overall,
        "explanation": _build_explanation(rule_name, raw, effective),
    }


def _rule_content(
    rule_name: str, raw: Dict
) -> Tuple[str, str, str, str, str, str, str, str, str]:
    """Generate title, description, etc. from rule name and raw data."""
    city = raw.get("city") or raw.get("city_or_segment")
    city_id = raw.get("city_id")
    segment = raw.get("segment")
    category_name = raw.get("category")
    product_name = raw.get("name")
    campaign_name = raw.get("name")

    city_or_segment = city or segment or category_name or product_name or campaign_name or ""

    if rule_name == "revenue_declining_city":
        return (
            f"{city} revenue declining",
            f"{city} revenue fell from ₹{raw['prev_revenue']:,.0f} to ₹{raw['revenue']:,.0f} ({raw['change_pct']:.1f}%).",
            f"Revenue change: {raw['change_pct']:.1f}% vs previous period.",
            f"Previous: ₹{raw['prev_revenue']:,.0f}, Current: ₹{raw['revenue']:,.0f}, Change: {raw['change_pct']:.1f}%, Orders: {raw['orders']}.",
            f"Revenue loss of approximately ₹{raw['prev_revenue'] - raw['revenue']:,.0f} vs previous period.",
            f"Investigate order volume, AOV and customer retention in {city}.",
            f"Stabilize {city} revenue through targeted retention and AOV improvement.",
            "Analyst time for city-level deep-dive.",
            city,
        )
    elif rule_name == "high_potential_category":
        return (
            f"{category_name} shows high potential",
            f"{category_name} revenue is ₹{raw['revenue']:,.0f} with {raw['gross_margin_pct']:.1f}% margin.",
            f"Category revenue: ₹{raw['revenue']:,.0f}, Margin: {raw['gross_margin_pct']:.1f}%.",
            f"Revenue: ₹{raw['revenue']:,.0f}, Units: {raw['units']}, Margin: {raw['gross_margin_pct']:.1f}%, Share: {raw['share_of_revenue_pct']:.1f}%.",
            f"Opportunity to grow {category_name} revenue.",
            f"Promote {category_name} products and analyze customer demand.",
            f"Increase {category_name} revenue share.",
            "Marketing and product team coordination.",
            category_name,
        )
    elif rule_name == "declining_month":
        return (
            f"Unusual revenue drop in {raw['month']}",
            f"{raw['month']} revenue dropped {raw['change_pct']:.1f}% vs previous month.",
            f"Revenue change: {raw['change_pct']:.1f}% in {raw['month']}.",
            f"Month: {raw['month']}, Revenue: ₹{raw['revenue']:,.0f}, Previous: ₹{raw['prev_revenue']:,.0f}, Change: {raw['change_pct']:.1f}%, Orders: {raw['orders']}.",
            f"Investigation needed for {raw['month']} drop.",
            f"Analyze {raw['month']} orders, customer activity and external factors.",
            f"Understand and address {raw['month']} revenue decline.",
            "Analyst time for monthly deep-dive.",
            raw['month'],
        )
    elif rule_name == "increasing_demand_product":
        return (
            f"{product_name} demand increasing",
            f"{product_name} shows positive growth trend with {raw['units']} units sold.",
            f"Monthly trend slope: {raw['monthly_trend_slope']:.2f}, Units: {raw['units']}.",
            f"Product: {product_name}, Category: {raw['category']}, Units: {raw['units']}, Revenue: ₹{raw['revenue']:,.0f}, Trend slope: {raw['monthly_trend_slope']:.2f}.",
            f"Potential to grow {product_name} revenue.",
            f"Feature {product_name} in promotions and analyze demand drivers.",
            f"Increase {product_name} sales volume.",
            "Marketing promotion support.",
            product_name,
        )
    elif rule_name == "low_aov_city":
        return (
            f"{city} AOV below company average",
            f"{city} AOV is ₹{raw['aov']:,.0f} vs company average ₹{raw['company_avg_aov']:,.0f}.",
            f"AOV gap: ₹{raw['gap']:,.0f} below company average.",
            f"City AOV: ₹{raw['aov']:,.0f}, Company AOV: ₹{raw['company_avg_aov']:,.0f}, Gap: ₹{raw['gap']:,.0f}, Orders: {raw['orders']}.",
            f"Improving {city} AOV by ₹{raw['gap']:,.0f} could add significant revenue.",
            f"Test bundles and minimum-order incentives in {city}.",
            f"Raise {city} AOV toward company average.",
            "Test campaign design and analysis.",
            city,
        )
    elif rule_name == "revenue_concentration":
        return (
            f"{city} revenue concentration risk",
            f"{city} contributes {raw['share_of_revenue_pct']:.1f}% of total revenue.",
            f"City revenue share: {raw['share_of_revenue_pct']:.1f}%.",
            f"City: {city}, Revenue: ₹{raw['revenue']:,.0f}, Share: {raw['share_of_revenue_pct']:.1f}%, Total: ₹{raw['total_revenue']:,.0f}.",
            f"Concentration risk: disruption in {city} would impact {raw['share_of_revenue_pct']:.1f}% of revenue.",
            f"Diversify revenue across more cities.",
            f"Reduce {city} revenue concentration.",
            "Expansion planning.",
            city,
        )
    elif rule_name == "at_risk_customers":
        repeat_pct = raw.get("repeat_rate_pct")
        repeat_text = f"{repeat_pct:.1f}%" if repeat_pct is not None else "unavailable"
        return (
            "At Risk customers need attention",
            f"At Risk segment has {raw['customers']} customers with {repeat_text} repeat rate.",
            f"At Risk segment: {raw['customers']} customers, {raw['active_customers']} active.",
            f"Segment: At Risk, Customers: {raw['customers']}, Active: {raw['active_customers']}, Revenue: ₹{raw['total_at_risk_revenue']:,.0f}, Repeat rate: {repeat_text}, High-value at risk: {raw['high_value_at_risk']}.",
            f"At Risk customers represent ₹{raw['total_at_risk_revenue']:,.0f} in revenue.",
            f"Launch targeted reactivation campaign for At Risk customers.",
            f"Reactivate At Risk customers and improve retention.",
            "Campaign design and customer outreach.",
            "At Risk segment",
        )
    elif rule_name == "poor_repeat_city":
        return (
            f"{city} repeat purchase rate low",
            f"{city} repeat rate is {raw['repeat_rate_pct']:.1f}% with {raw['active_customers']} active customers.",
            f"Repeat rate: {raw['repeat_rate_pct']:.1f}% in {city}.",
            f"City: {city}, Active: {raw['active_customers']}, Repeaters: {raw['repeaters']}, Rate: {raw['repeat_rate_pct']:.1f}%, Revenue: ₹{raw['revenue']:,.0f}.",
            f"Low repeat rate limits {city} revenue growth.",
            f"Improve {city} customer retention and repeat purchase incentives.",
            f"Increase {city} repeat purchase rate.",
            "Retention program design.",
            city,
        )
    elif rule_name == "declining_segment":
        return (
            f"{segment} segment repeat rate declining",
            f"{segment} segment has {raw['repeat_rate_pct']:.1f}% repeat rate vs company average {raw['company_avg_repeat_rate']:.1f}%.",
            f"Segment repeat rate: {raw['repeat_rate_pct']:.1f}% vs company {raw['company_avg_repeat_rate']:.1f}%.",
            f"Segment: {segment}, Customers: {raw['customers']}, Repeat rate: {raw['repeat_rate_pct']:.1f}%, Company avg: {raw['company_avg_repeat_rate']:.1f}%, Revenue: ₹{raw['revenue']:,.0f}.",
            f"{segment} segment retention is below company average.",
            f"Test targeted retention campaigns for {segment} segment.",
            f"Improve {segment} segment retention.",
            "Segment-specific campaign design.",
            segment,
        )
    elif rule_name == "declining_hv_customer":
        return (
            f"High-value customer {raw['customer_id']} declining",
            f"High-value customer {raw['customer_id']} has not ordered in {raw['days_since_order']} days.",
            f"Days since last order: {raw['days_since_order']}.",
            f"Customer: {raw['customer_id']}, Days since order: {raw['days_since_order']}, Orders in window: {raw['orders_in_window']}.",
            f"High-value customer at risk of churn.",
            f"Reach out to high-value customer {raw['customer_id']} with personalized offer.",
            f"Retain high-value customer.",
            "Customer outreach.",
            raw['customer_id'],
        )
    elif rule_name == "high_margin_product":
        return (
            f"{product_name} high margin opportunity",
            f"{product_name} has {raw['gross_margin_pct']:.1f}% margin with {raw['units']} units sold.",
            f"Product margin: {raw['gross_margin_pct']:.1f}%, Units: {raw['units']}.",
            f"Product: {product_name}, Category: {raw['category']}, Margin: {raw['gross_margin_pct']:.1f}%, Units: {raw['units']}, Revenue: ₹{raw['revenue']:,.0f}.",
            f"High-margin {product_name} can drive profitability.",
            f"Feature {product_name} in high-margin promotions.",
            f"Increase {product_name} sales.",
            "Product promotion.",
            product_name,
        )
    elif rule_name == "weak_product":
        reasons_str = "; ".join(raw.get("reasons", []))
        return (
            f"{product_name} underperforming",
            f"{product_name} has {raw['units']} units with {reasons_str}.",
            f"Product units: {raw['units']}, Revenue: ₹{raw['revenue']:,.0f}.",
            f"Product: {product_name}, Category: {raw['category']}, Units: {raw['units']}, Revenue: ₹{raw['revenue']:,.0f}, Reasons: {reasons_str}.",
            f"{product_name} contributes minimally to revenue.",
            f"Review {product_name} pricing, placement and quality.",
            f"Improve or discontinue {product_name}.",
            "Product review.",
            product_name,
        )
    elif rule_name == "category_opportunity":
        return (
            f"{category_name} growth opportunity",
            f"{category_name} has {raw['gross_margin_pct']:.1f}% margin with {raw['share_of_revenue_pct']:.1f}% revenue share.",
            f"Category margin: {raw['gross_margin_pct']:.1f}%, Share: {raw['share_of_revenue_pct']:.1f}%.",
            f"Category: {category_name}, Revenue: ₹{raw['revenue']:,.0f}, Share: {raw['share_of_revenue_pct']:.1f}%, Margin: {raw['gross_margin_pct']:.1f}%, Units: {raw['units']}.",
            f"{category_name} has margin strength with growth potential.",
            f"Invest in {category_name} product development and promotion.",
            f"Grow {category_name} revenue share.",
            "Category development.",
            category_name,
        )
    elif rule_name == "campaign_positive_roi":
        return (
            f"{campaign_name} campaign performing well",
            f"{campaign_name} has {raw['roi_pct']:.1f}% ROI with ₹{raw['attributed_revenue']:,.0f} attributed revenue.",
            f"Campaign ROI: {raw['roi_pct']:.1f}%, Attributed revenue: ₹{raw['attributed_revenue']:,.0f}.",
            f"Campaign: {campaign_name}, Channel: {raw['channel']}, Spend: ₹{raw['spend']:,.0f}, Revenue: ₹{raw['attributed_revenue']:,.0f}, ROI: {raw['roi_pct']:.1f}%, Orders: {raw['attributed_orders']}.",
            f"{campaign_name} is delivering positive returns.",
            f"Continue and potentially scale {campaign_name}.",
            f"Maximize {campaign_name} ROI.",
            "Campaign optimization.",
            campaign_name,
        )
    elif rule_name == "campaign_poor_performance":
        return (
            f"{campaign_name} underperforming",
            f"{campaign_name} has {raw['roi_pct']:.1f}% ROI with ₹{raw['spend']:,.0f} spend.",
            f"Campaign ROI: {raw['roi_pct']:.1f}%, Spend: ₹{raw['spend']:,.0f}.",
            f"Campaign: {campaign_name}, Channel: {raw['channel']}, Spend: ₹{raw['spend']:,.0f}, Revenue: ₹{raw['attributed_revenue']:,.0f}, ROI: {raw['roi_pct']:.1f}%, Orders: {raw['attributed_orders']}.",
            f"{campaign_name} is losing money.",
            f"Review or pause {campaign_name} and reallocate budget.",
            f"Stop {campaign_name} losses.",
            "Campaign review.",
            campaign_name,
        )
    elif rule_name == "excessive_discounting":
        return (
            "Excessive discounting detected",
            f"Discount spend is {raw['discount_share_pct']:.1f}% of revenue.",
            f"Discount share: {raw['discount_share_pct']:.1f}% of revenue.",
            f"Discount spend: ₹{raw['discount_spend']:,.0f}, Revenue: ₹{raw['total_revenue']:,.0f}, Share: {raw['discount_share_pct']:.1f}%, Discounted orders: {raw['discounted_orders']}.",
            f"High discounting may erode margins.",
            f"Review discount strategy and optimize discount depth.",
            f"Reduce excessive discounting.",
            "Discount policy review.",
            "Company-wide",
        )
    elif rule_name == "discount_vs_no_discount":
        return (
            "Discounted orders have lower AOV",
            f"Discounted AOV is ₹{raw['discounted_aov']:,.0f} vs ₹{raw['non_discounted_aov']:,.0f} for non-discounted.",
            f"AOV difference: ₹{raw['aov_difference']:,.0f}.",
            f"Discounted AOV: ₹{raw['discounted_aov']:,.0f}, Non-discounted AOV: ₹{raw['non_discounted_aov']:,.0f}, Difference: ₹{raw['aov_difference']:,.0f}, Discounted orders: {raw['discounted_orders']}.",
            f"Discounts reduce AOV by ₹{raw['aov_difference']:,.0f} per order.",
            f"Review discount structure to minimize AOV impact.",
            f"Optimize discount strategy.",
            "Discount analysis.",
            "Company-wide",
        )
    elif rule_name == "target_segment_opportunity":
        return (
            f"{segment} segment target opportunity",
            f"{segment} segment has {raw['revenue_per_customer']:,.0f} revenue per customer with {raw['activity_rate_pct']:.1f}% activity.",
            f"Segment revenue per customer: ₹{raw['revenue_per_customer']:,.0f}.",
            f"Segment: {segment}, Customers: {raw['customers']}, Active: {raw['active_customers']}, Revenue: ₹{raw['revenue']:,.0f}, Revenue per customer: ₹{raw['revenue_per_customer']:,.0f}, Activity: {raw['activity_rate_pct']:.1f}%.",
            f"{segment} segment has high-value inactive customers.",
            f"Target {segment} segment with reactivation campaigns.",
            f"Activate {segment} segment customers.",
            "Segment targeting.",
            segment,
        )
    elif rule_name == "expense_increase":
        return (
            f"{raw['category']} expenses increasing",
            f"{raw['category']} expenses total ₹{raw['total_amount']:,.0f} with ₹{raw['avg_monthly_change']:,.0f} avg monthly change.",
            f"Expense change: ₹{raw['avg_monthly_change']:,.0f}/month.",
            f"Category: {raw['category']}, Total: ₹{raw['total_amount']:,.0f}, Records: {raw['records']}, Avg change: ₹{raw['avg_monthly_change']:,.0f}, Fixed: {raw['is_fixed']}.",
            f"{raw['category']} expenses are trending up.",
            f"Review {raw['category']} expense drivers.",
            f"Control {raw['category']} expense growth.",
            "Expense analysis.",
            raw['category'],
        )
    elif rule_name == "low_margin_city":
        return (
            f"{city} low margin concern",
            f"{city} gross margin is {raw['gross_margin_pct']:.1f}%.",
            f"City margin: {raw['gross_margin_pct']:.1f}%.",
            f"City: {city}, Margin: {raw['gross_margin_pct']:.1f}%, Revenue: ₹{raw['revenue']:,.0f}, Gross profit: ₹{raw['gross_profit']:,.0f}, COGS: ₹{raw['cogs']:,.0f}, Delivery: ₹{raw['delivery_cost']:,.0f}.",
            f"{city} margins are below target.",
            f"Analyze {city} cost structure and pricing.",
            f"Improve {city} margins.",
            "City profitability analysis.",
            city,
        )
    elif rule_name == "weak_city_profitability":
        return (
            f"{city} weak profitability",
            f"{city} contribution profit is ₹{raw['contribution_profit']:,.0f}.",
            f"City contribution profit: ₹{raw['contribution_profit']:,.0f}.",
            f"City: {city}, Revenue: ₹{raw['revenue']:,.0f}, Gross profit: ₹{raw['gross_profit']:,.0f}, Delivery: ₹{raw['delivery_cost']:,.0f}, Contribution: ₹{raw['contribution_profit']:,.0f}, Orders: {raw['orders']}.",
            f"{city} is not covering costs.",
            f"Improve {city} economics or reconsider presence.",
            f"Address {city} profitability.",
            "City economics review.",
            city,
        )
    elif rule_name == "high_delivery_cost_city":
        return (
            f"{city} high delivery cost",
            f"{city} delivery cost is ₹{raw['delivery_cost']:,.0f} vs company avg ₹{raw['company_avg_delivery']:,.0f}.",
            f"Delivery cost premium: ₹{raw['premium']:,.0f}.",
            f"City: {city}, Delivery cost: ₹{raw['delivery_cost']:,.0f}, Company avg: ₹{raw['company_avg_delivery']:,.0f}, Premium: ₹{raw['premium']:,.0f}, Orders: {raw['orders']}.",
            f"{city} delivery costs are above average.",
            f"Negotiate better delivery rates for {city}.",
            f"Reduce {city} delivery costs.",
            "Delivery partner negotiation.",
            city,
        )
    elif rule_name == "break_even_challenge":
        return (
            f"{city} break-even challenge",
            f"{city} per-order contribution is ₹{raw['per_order_contribution']:,.0f}.",
            f"Per-order contribution: ₹{raw['per_order_contribution']:,.0f}.",
            f"City: {city}, Per-order: ₹{raw['per_order_contribution']:,.0f}, Revenue: ₹{raw['revenue']:,.0f}, Orders: {raw['orders']}, Gross profit: ₹{raw['gross_profit']:,.0f}, Delivery: ₹{raw['delivery_cost']:,.0f}.",
            f"{city} per-order economics are negative.",
            f"Improve {city} order economics.",
            f"Address {city} break-even gap.",
            "City economics review.",
            city,
        )
    elif rule_name == "cost_control_opportunity":
        return (
            f"{raw['category']} cost control opportunity",
            f"{raw['category']} expenses are ₹{raw['amount']:,.0f} ({raw['share_of_expenses_pct']:.1f}% of total).",
            f"Category share: {raw['share_of_expenses_pct']:.1f}% of expenses.",
            f"Category: {raw['category']}, Amount: ₹{raw['amount']:,.0f}, Share: {raw['share_of_expenses_pct']:.1f}%, Fixed: {raw['is_fixed']}.",
            f"{raw['category']} is a significant expense.",
            f"Review {raw['category']} for optimization opportunities.",
            f"Optimize {raw['category']} spend.",
            "Expense review.",
            raw['category'],
        )
    elif rule_name == "strong_opportunity_city":
        return (
            f"{city} expansion opportunity",
            f"{city} has opportunity score {raw['opportunity_score']:.1f}/100 (rank #{raw['rank']}).",
            f"City opportunity score: {raw['opportunity_score']:.1f}/100.",
            f"City: {city}, Score: {raw['opportunity_score']:.1f}, Rank: {raw['rank']}, Population: {raw['population_estimate']:,}, Existing customers: {raw['existing_customers']}, Margin: {(raw.get('gross_margin_pct') or 0):.1f}%, Confidence: {raw['data_confidence']}.",
            f"{city} shows strong expansion potential.",
            f"Evaluate {city} for expansion with proper due diligence.",
            f"Expand into {city}.",
            "Expansion planning and market research.",
            city,
        )
    elif rule_name == "insufficient_market_research":
        return (
            f"{city} needs market research",
            f"{city} has {raw['existing_customers']} existing customers but no imported market research.",
            f"City has no external market data.",
            f"City: {city}, Existing customers: {raw['existing_customers']}, QuickBite center: {raw['has_quickbite_center']}.",
            f"Expansion decisions lack external market data.",
            f"Import market research for {city} before expansion decisions.",
            f" Gather {city} market intelligence.",
            "Market research import.",
            city,
        )
    elif rule_name == "high_competitive_intensity":
        return (
            f"{city} high competition",
            f"{city} has {raw['total_competitors']} competitor records (demo: {raw['demo_competitors']}, imported: {raw['imported_competitors']}).",
            f"Total competitors: {raw['total_competitors']}.",
            f"City: {city}, Demo competitors: {raw['demo_competitors']}, Imported: {raw['imported_competitors']}, Total: {raw['total_competitors']}.",
            f"{city} competitive landscape is crowded.",
            f"Analyze {city} competition before expansion.",
            f"Understand {city} competitive dynamics.",
            "Competitive analysis.",
            city,
        )
    elif rule_name == "expansion_validation_needed":
        return (
            f"{city} expansion needs validation",
            f"{city} has score {raw['opportunity_score']:.1f}/100 but {raw['data_confidence']}.",
            f"Data confidence: {raw['data_confidence']}.",
            f"City: {city}, Score: {raw['opportunity_score']:.1f}, Rank: {raw['rank']}, Confidence: {raw['data_confidence']}, Margin: {(raw.get('gross_margin_pct') or 0):.1f}%, Delivery: ₹{(raw.get('delivery_cost') or 0):,.0f}.",
            f"{city} expansion decision needs more data.",
            f"Validate {city} opportunity with additional research.",
            f"Validate {city} before expansion.",
            "Additional market research.",
            city,
        )
    elif rule_name == "expansion_operational_risk":
        return (
            f"{city} operational risk",
            f"{city} lacks QuickBite center with {(raw.get('gross_margin_pct') or 0):.1f}% margin.",
            f"City has no QuickBite center.",
            f"City: {city}, Score: {raw['opportunity_score']:.1f}, Rank: {raw['rank']}, Center: {raw['has_quickbite_center']}, Margin: {(raw.get('gross_margin_pct') or 0):.1f}%, Delivery: ₹{(raw.get('delivery_cost') or 0):,.0f}.",
            f"{city} expansion requires hub investment.",
            f"Plan {city} hub setup and validate economics.",
            f"Address {city} operational requirements.",
            "Hub setup planning.",
            city,
        )
    else:
        return (
            f"Recommendation for {city_or_segment}",
            f"Based on analysis of {city_or_segment}.",
            "See supporting metrics.",
            "See details.",
            "See impact analysis.",
            "Review and act.",
            "Improve business outcomes.",
            "Review required.",
            city_or_segment,
        )


def _score_rule(
    rule_name: str, raw: Dict, effective: Filters
) -> Tuple[float, float, float, float]:
    """Return (impact, urgency, confidence, effort) 0-10 scores for a rule."""
    # Default scores
    impact = 5.0
    urgency = 5.0
    effort = 5.0

    if rule_name == "revenue_declining_city":
        impact = min(9, 5 + abs(raw.get("change_pct", 0)) / 5)
        urgency = min(9, 5 + abs(raw.get("change_pct", 0)) / 5)
        effort = 6
    elif rule_name == "high_potential_category":
        impact = min(8, 5 + raw.get("share_of_revenue_pct", 0) / 5)
        urgency = 5
        effort = 4
    elif rule_name == "declining_month":
        impact = min(7, 5 + abs(raw.get("change_pct", 0)) / 10)
        urgency = min(8, 5 + abs(raw.get("change_pct", 0)) / 5)
        effort = 5
    elif rule_name == "increasing_demand_product":
        impact = min(7, 4 + raw.get("units", 0) / 50)
        urgency = 4
        effort = 3
    elif rule_name == "low_aov_city":
        impact = min(8, 5 + raw.get("gap", 0) / 50)
        urgency = 6
        effort = 5
    elif rule_name == "revenue_concentration":
        impact = min(9, 5 + raw.get("share_of_revenue_pct", 0) / 5)
        urgency = 7
        effort = 6
    elif rule_name == "at_risk_customers":
        impact = min(9, 5 + raw.get("customers", 0) / 100)
        urgency = 8
        effort = 5
    elif rule_name == "poor_repeat_city":
        impact = min(7, 4 + (15 - raw.get("repeat_rate_pct", 15)) / 3)
        urgency = 6
        effort = 5
    elif rule_name == "declining_segment":
        impact = min(7, 4 + (raw.get("company_avg_repeat_rate", 20) - raw.get("repeat_rate_pct", 10)) / 3)
        urgency = 6
        effort = 4
    elif rule_name == "declining_hv_customer":
        impact = 8
        urgency = min(9, 5 + raw.get("days_since_order", 30) / 15)
        effort = 2
    elif rule_name == "high_margin_product":
        impact = min(7, 4 + raw.get("units", 0) / 50)
        urgency = 4
        effort = 3
    elif rule_name == "weak_product":
        impact = 4
        urgency = 3
        effort = 3
    elif rule_name == "category_opportunity":
        impact = min(7, 4 + raw.get("gross_margin_pct", 30) / 10)
        urgency = 4
        effort = 4
    elif rule_name == "campaign_positive_roi":
        impact = min(7, 4 + raw.get("roi_pct", 0) / 10)
        urgency = 3
        effort = 2
    elif rule_name == "campaign_poor_performance":
        impact = min(8, 5 + abs(raw.get("roi_pct", 0)) / 10)
        urgency = min(8, 5 + abs(raw.get("roi_pct", 0)) / 10)
        effort = 3
    elif rule_name == "excessive_discounting":
        impact = min(8, 5 + raw.get("discount_share_pct", 0) / 5)
        urgency = 7
        effort = 5
    elif rule_name == "discount_vs_no_discount":
        impact = min(6, 4 + abs(raw.get("aov_difference", 0)) / 20)
        urgency = 5
        effort = 4
    elif rule_name == "target_segment_opportunity":
        impact = min(7, 4 + raw.get("revenue_per_customer", 0) / 200)
        urgency = 5
        effort = 4
    elif rule_name == "expense_increase":
        impact = min(6, 4 + raw.get("avg_monthly_change", 0) / 50)
        urgency = 5
        effort = 4
    elif rule_name == "low_margin_city":
        impact = min(7, 4 + (25 - raw.get("gross_margin_pct", 20)) / 3)
        urgency = 6
        effort = 5
    elif rule_name == "weak_city_profitability":
        impact = min(8, 5 + abs(raw.get("contribution_profit", 0)) / 50000)
        urgency = 7
        effort = 6
    elif rule_name == "high_delivery_cost_city":
        impact = min(6, 4 + raw.get("premium", 0) / 10)
        urgency = 5
        effort = 4
    elif rule_name == "break_even_challenge":
        impact = min(7, 4 + abs(raw.get("per_order_contribution", 0)) / 10)
        urgency = 6
        effort = 5
    elif rule_name == "cost_control_opportunity":
        impact = min(6, 3 + raw.get("share_of_expenses_pct", 0) / 5)
        urgency = 4
        effort = 4
    elif rule_name == "strong_opportunity_city":
        impact = min(9, 5 + raw.get("opportunity_score", 5) / 2)
        urgency = 5
        effort = 7
    elif rule_name == "insufficient_market_research":
        impact = 6
        urgency = 4
        effort = 3
    elif rule_name == "high_competitive_intensity":
        impact = min(7, 4 + raw.get("total_competitors", 3) / 2)
        urgency = 5
        effort = 5
    elif rule_name == "expansion_validation_needed":
        impact = min(7, 4 + raw.get("opportunity_score", 4) / 3)
        urgency = 5
        effort = 4
    elif rule_name == "expansion_operational_risk":
        impact = min(6, 3 + (100 - raw.get("opportunity_score", 50)) / 15)
        urgency = 4
        effort = 6
    else:
        impact = 5
        urgency = 5
        effort = 5

    # Confidence: based on data availability for this rule
    confidence = _confidence_label(_metrics_available_count(rule_name, raw), _metrics_total_count(rule_name, raw))[1]

    return (round(impact, 1), round(urgency, 1), round(confidence, 1), round(effort, 1))


def _metrics_available_count(rule_name: str, raw: Dict) -> int:
    """Count of metrics available for this rule."""
    count = 0
    if rule_name == "revenue_declining_city":
        if raw.get("revenue") is not None: count += 1
        if raw.get("prev_revenue") is not None: count += 1
        if raw.get("change_pct") is not None: count += 1
        if raw.get("orders") is not None: count += 1
        if raw.get("aov") is not None: count += 1
    elif rule_name == "high_potential_category":
        if raw.get("revenue") is not None: count += 1
        if raw.get("gross_margin_pct") is not None: count += 1
        if raw.get("units") is not None: count += 1
        if raw.get("share_of_revenue_pct") is not None: count += 1
    elif rule_name == "declining_month":
        if raw.get("revenue") is not None: count += 1
        if raw.get("prev_revenue") is not None: count += 1
        if raw.get("change_pct") is not None: count += 1
        if raw.get("orders") is not None: count += 1
    elif rule_name == "at_risk_customers":
        if raw.get("customers") is not None: count += 1
        if raw.get("repeat_rate_pct") is not None: count += 1
        if raw.get("total_at_risk_revenue") is not None: count += 1
        if raw.get("high_value_at_risk") is not None: count += 1
    elif rule_name == "poor_repeat_city":
        if raw.get("repeat_rate_pct") is not None: count += 1
        if raw.get("active_customers") is not None: count += 1
        if raw.get("repeaters") is not None: count += 1
    elif rule_name == "weak_product":
        if raw.get("units") is not None: count += 1
        if raw.get("revenue") is not None: count += 1
        if raw.get("reasons") is not None: count += 1
    elif rule_name == "excessive_discounting":
        if raw.get("discount_spend") is not None: count += 1
        if raw.get("total_revenue") is not None: count += 1
        if raw.get("discount_share_pct") is not None: count += 1
    elif rule_name == "campaign_poor_performance":
        if raw.get("roi_pct") is not None: count += 1
        if raw.get("spend") is not None: count += 1
    elif rule_name == "strong_opportunity_city":
        if raw.get("opportunity_score") is not None: count += 1
        if raw.get("rank") is not None: count += 1
        if raw.get("data_confidence") is not None: count += 1
    elif rule_name == "insufficient_market_research":
        if raw.get("existing_customers") is not None: count += 1
    elif rule_name == "expansion_validation_needed":
        if raw.get("opportunity_score") is not None: count += 1
        if raw.get("data_confidence") is not None: count += 1
    elif rule_name == "expansion_operational_risk":
        if raw.get("opportunity_score") is not None: count += 1
        if raw.get("has_quickbite_center") is not None: count += 1
    else:
        count = 3
    return count


def _metrics_total_count(rule_name: str, raw: Dict) -> int:
    """Expected number of metrics for this rule."""
    totals = {
        "revenue_declining_city": 5,
        "high_potential_category": 4,
        "declining_month": 4,
        "at_risk_customers": 4,
        "poor_repeat_city": 3,
        "weak_product": 3,
        "excessive_discounting": 3,
        "campaign_poor_performance": 2,
        "strong_opportunity_city": 3,
        "insufficient_market_research": 2,
        "expansion_validation_needed": 2,
        "expansion_operational_risk": 2,
    }
    return totals.get(rule_name, 4)


def _build_explanation(
    rule_name: str, raw: Dict, effective: Filters
) -> RuleExplanation:
    """Build the 'Why am I seeing this?' explanation."""
    metric_label = _explanation_metric_label(rule_name)
    current_value = _explanation_current_value(rule_name, raw)
    benchmark_value = _explanation_benchmark_value(rule_name, raw)
    threshold = _explanation_threshold(rule_name, raw)
    data_period = {"start": effective.start_date.isoformat(), "end": effective.end_date.isoformat()}
    calculation = _explanation_calculation(rule_name)
    limitations = _explanation_limitations(rule_name, raw)
    suggested_next_action = _explanation_suggested_action(rule_name, raw)
    return _rule_explanation(
        rule_name=rule_name,
        metric_label=metric_label,
        current_value=current_value,
        benchmark_value=benchmark_value,
        threshold=threshold,
        data_period=data_period,
        calculation=calculation,
        limitations=limitations,
        suggested_next_action=suggested_next_action,
    )


def _explanation_metric_label(rule_name: str) -> str:
    labels = {
        "revenue_declining_city": "City revenue change vs previous period",
        "high_potential_category": "Category revenue and margin",
        "declining_month": "Month-over-month revenue change",
        "increasing_demand_product": "Product monthly revenue trend",
        "low_aov_city": "City average order value vs company average",
        "revenue_concentration": "City revenue share of total",
        "at_risk_customers": "At Risk segment customer count and repeat rate",
        "poor_repeat_city": "City repeat purchase rate",
        "declining_segment": "Segment repeat rate vs company average",
        "declining_hv_customer": "High-value customer days since last order",
        "high_margin_product": "Product gross margin and units",
        "weak_product": "Product units and revenue",
        "category_opportunity": "Category margin and revenue share",
        "campaign_positive_roi": "Campaign ROI",
        "campaign_poor_performance": "Campaign ROI and spend",
        "excessive_discounting": "Discount spend as % of revenue",
        "discount_vs_no_discount": "Discounted vs non-discounted AOV",
        "target_segment_opportunity": "Segment revenue per customer and activity",
        "expense_increase": "Expense category monthly trend",
        "low_margin_city": "City gross margin",
        "weak_city_profitability": "City contribution profit",
        "high_delivery_cost_city": "City delivery cost vs company average",
        "break_even_challenge": "City per-order contribution",
        "cost_control_opportunity": "Expense category share of total",
        "strong_opportunity_city": "City opportunity score",
        "insufficient_market_research": "Market research availability",
        "high_competitive_intensity": "City competitor count",
        "expansion_validation_needed": "City data confidence level",
        "expansion_operational_risk": "City operational readiness",
    }
    return labels.get(rule_name, "Business metric")


def _explanation_current_value(rule_name: str, raw: Dict) -> Any:
    if rule_name == "revenue_declining_city":
        return f"₹{raw['revenue']:,.0f} ({raw['change_pct']:.1f}%)"
    elif rule_name == "high_potential_category":
        return f"₹{raw['revenue']:,.0f}, {raw['gross_margin_pct']:.1f}% margin"
    elif rule_name == "declining_month":
        return f"₹{raw['revenue']:,.0f} ({raw['change_pct']:.1f}%)"
    elif rule_name == "increasing_demand_product":
        return f"Units: {raw['units']}, Trend slope: {raw['monthly_trend_slope']:.2f}"
    elif rule_name == "low_aov_city":
        return f"₹{raw['aov']:,.0f}"
    elif rule_name == "revenue_concentration":
        return f"{raw['share_of_revenue_pct']:.1f}%"
    elif rule_name == "at_risk_customers":
        repeat_pct = raw.get("repeat_rate_pct")
        repeat_text = f"{repeat_pct:.1f}%" if repeat_pct is not None else "N/A"
        return f"{raw['customers']} customers, {repeat_text} repeat rate"
    elif rule_name == "poor_repeat_city":
        return f"{raw['repeat_rate_pct']:.1f}%"
    elif rule_name == "declining_segment":
        return f"{raw['repeat_rate_pct']:.1f}%"
    elif rule_name == "declining_hv_customer":
        return f"{raw['days_since_order']} days"
    elif rule_name == "high_margin_product":
        return f"{raw['gross_margin_pct']:.1f}% margin, {raw['units']} units"
    elif rule_name == "weak_product":
        return f"{raw['units']} units, ₹{raw['revenue']:,.0f} revenue"
    elif rule_name == "category_opportunity":
        return f"{raw['gross_margin_pct']:.1f}% margin, {raw['share_of_revenue_pct']:.1f}% share"
    elif rule_name == "campaign_positive_roi":
        return f"{raw['roi_pct']:.1f}% ROI"
    elif rule_name == "campaign_poor_performance":
        return f"{raw['roi_pct']:.1f}% ROI"
    elif rule_name == "excessive_discounting":
        return f"{raw['discount_share_pct']:.1f}% of revenue"
    elif rule_name == "discount_vs_no_discount":
        return f"₹{raw['discounted_aov']:,.0f} vs ₹{raw['non_discounted_aov']:,.0f}"
    elif rule_name == "target_segment_opportunity":
        return f"₹{raw['revenue_per_customer']:,.0f}/customer, {raw['activity_rate_pct']:.1f}% active"
    elif rule_name == "expense_increase":
        return f"₹{raw['total_amount']:,.0f} total, ₹{raw['avg_monthly_change']:,.0f}/month"
    elif rule_name == "low_margin_city":
        return f"{raw['gross_margin_pct']:.1f}%"
    elif rule_name == "weak_city_profitability":
        return f"₹{raw['contribution_profit']:,.0f}"
    elif rule_name == "high_delivery_cost_city":
        return f"₹{raw['delivery_cost']:,.0f}/order"
    elif rule_name == "break_even_challenge":
        return f"₹{raw['per_order_contribution']:,.0f}/order"
    elif rule_name == "cost_control_opportunity":
        return f"₹{raw['amount']:,.0f} ({raw['share_of_expenses_pct']:.1f}%)"
    elif rule_name == "strong_opportunity_city":
        return f"{raw['opportunity_score']:.1f}/100 (rank #{raw['rank']})"
    elif rule_name == "insufficient_market_research":
        return "No imported market research"
    elif rule_name == "high_competitive_intensity":
        return f"{raw['total_competitors']} competitors"
    elif rule_name == "expansion_validation_needed":
        return f"{raw['data_confidence']}"
    elif rule_name == "expansion_operational_risk":
        return f"No QuickBite center, {(raw.get('gross_margin_pct') or 0):.1f}% margin"
    return "See details"


def _explanation_benchmark_value(rule_name: str, raw: Dict) -> Any:
    if rule_name == "revenue_declining_city":
        return f"Previous period: ₹{raw['prev_revenue']:,.0f}"
    elif rule_name == "high_potential_category":
        return f"Company avg margin: {raw['company_avg_margin']:.1f}%" if raw.get('company_avg_margin') else "Category average"
    elif rule_name == "declining_month":
        return f"Previous month: ₹{raw['prev_revenue']:,.0f}" if raw.get('prev_revenue') else "Monthly average"
    elif rule_name == "increasing_demand_product":
        return f"Median units: {raw['median_units']}"
    elif rule_name == "low_aov_city":
        return f"Company avg: ₹{raw['company_avg_aov']:,.0f}"
    elif rule_name == "revenue_concentration":
        return "25% concentration threshold"
    elif rule_name == "at_risk_customers":
        return f"Company avg repeat rate: {_customer_repeat_rate.__wrapped__ if hasattr(_customer_repeat_rate, '__wrapped__') else 'N/A'}"
    elif rule_name == "poor_repeat_city":
        return "15% repeat rate threshold"
    elif rule_name == "declining_segment":
        return f"Company avg: {raw['company_avg_repeat_rate']:.1f}%"
    elif rule_name == "declining_hv_customer":
        return "30 days recency threshold"
    elif rule_name == "high_margin_product":
        return f"Company avg margin: {raw['company_avg_margin']:.1f}%" if raw.get('company_avg_margin') else "Product average"
    elif rule_name == "weak_product":
        return f"Median revenue: ₹{raw['median_revenue']:,.0f}"
    elif rule_name == "category_opportunity":
        return f"Company avg margin: {raw['company_avg_margin']:.1f}%" if raw.get('company_avg_margin') else "Category average"
    elif rule_name == "campaign_positive_roi":
        return "0% ROI threshold"
    elif rule_name == "campaign_poor_performance":
        return "0% ROI threshold"
    elif rule_name == "excessive_discounting":
        return "5% discount share threshold"
    elif rule_name == "discount_vs_no_discount":
        return "Equal AOV benchmark"
    elif rule_name == "target_segment_opportunity":
        return "₹500 revenue per customer benchmark"
    elif rule_name == "expense_increase":
        return "Zero monthly change benchmark"
    elif rule_name == "low_margin_city":
        return "25% margin threshold"
    elif rule_name == "weak_city_profitability":
        return "Zero contribution profit benchmark"
    elif rule_name == "high_delivery_cost_city":
        return f"Company avg: ₹{raw['company_avg_delivery']:,.0f}"
    elif rule_name == "break_even_challenge":
        return "Zero per-order contribution benchmark"
    elif rule_name == "cost_control_opportunity":
        return "10% expense share threshold"
    elif rule_name == "strong_opportunity_city":
        return "5/100 opportunity score threshold"
    elif rule_name == "insufficient_market_research":
        return "Imported research available benchmark"
    elif rule_name == "high_competitive_intensity":
        return "3 competitor threshold"
    elif rule_name == "expansion_validation_needed":
        return "Imported research confidence benchmark"
    elif rule_name == "expansion_operational_risk":
        return "QuickBite center benchmark"
    return "Benchmark value"


def _explanation_threshold(rule_name: str, raw: Dict) -> str:
    thresholds = {
        "revenue_declining_city": "Revenue decline > 5% vs previous period",
        "high_potential_category": "Top-half revenue AND margin >= company average",
        "declining_month": "Revenue drop > 0.75 std dev of monthly changes",
        "increasing_demand_product": "Positive monthly trend AND below-median units",
        "low_aov_city": "AOV < company average",
        "revenue_concentration": "City contributes >= 25% of revenue",
        "at_risk_customers": "At Risk segment with declining activity",
        "poor_repeat_city": "Repeat rate < 15%",
        "declining_segment": "Segment repeat rate < company average",
        "declining_hv_customer": "High-value customer > 30 days since order",
        "high_margin_product": "Margin >= company average AND units >= 50",
        "weak_product": "Zero units OR revenue < 25% of median OR margin < 20%",
        "category_opportunity": "Share < 50% of avg AND margin >= company average",
        "campaign_positive_roi": "ROI > 0%",
        "campaign_poor_performance": "ROI < 0% with spend > 0",
        "excessive_discounting": "Discount share >= 5% of revenue",
        "discount_vs_no_discount": "Discounted AOV < non-discounted AOV",
        "target_segment_opportunity": "Revenue per customer > ₹500 AND activity < 50%",
        "expense_increase": "Positive average monthly change",
        "low_margin_city": "Gross margin < 25%",
        "weak_city_profitability": "Contribution profit < 0",
        "high_delivery_cost_city": "Delivery cost > company average",
        "break_even_challenge": "Per-order contribution < 0",
        "cost_control_opportunity": "Expense share >= 10% of total",
        "strong_opportunity_city": "Opportunity score >= 5/100",
        "insufficient_market_research": "No imported market research",
        "high_competitive_intensity": "Total competitors >= 3",
        "expansion_validation_needed": "Score >= 4 AND data confidence != imported research",
        "expansion_operational_risk": "No QuickBite center AND margin <= 40%",
    }
    return thresholds.get(rule_name, "Rule threshold")


def _explanation_calculation(rule_name: str) -> str:
    calcs = {
        "revenue_declining_city": "Percent change = (current - previous) / previous * 100",
        "high_potential_category": "Category revenue / total revenue * 100 for share; margin = (revenue - cogs) / revenue * 100",
        "declining_month": "Month-over-month percent change; anomaly threshold = 0.75 * std_dev of negative changes",
        "increasing_demand_product": "Least-squares slope of monthly revenue; below-median units filter",
        "low_aov_city": "City AOV = revenue / orders; gap = company_avg - city_aov",
        "revenue_concentration": "City revenue / total revenue * 100",
        "at_risk_customers": "At Risk segment from customer.churn_risk; repeat rate = repeaters / active * 100",
        "poor_repeat_city": "Repeat rate = customers with 2+ orders / active customers * 100",
        "declining_segment": "Segment repeat rate vs company-wide repeat rate",
        "declining_hv_customer": "Days since last order = end_date - last_order_date",
        "high_margin_product": "Gross margin = (line_value - line_cost) / line_value * 100",
        "weak_product": "Units = 0 OR revenue < 25% of median product revenue OR margin < 20%",
        "category_opportunity": "Category share vs average share; margin vs company average",
        "campaign_positive_roi": "ROI = (attributed_revenue - spend) / spend * 100",
        "campaign_poor_performance": "ROI = (attributed_revenue - spend) / spend * 100; negative ROI triggers",
        "excessive_discounting": "Discount share = discount_spend / total_revenue * 100",
        "discount_vs_no_discount": "AOV = revenue / orders for discounted vs non-discounted orders",
        "target_segment_opportunity": "Revenue per customer = segment_revenue / customers; activity = active / customers * 100",
        "expense_increase": "Average monthly change = mean of month-over-month differences",
        "low_margin_city": "Gross margin = (revenue - cogs) / revenue * 100",
        "weak_city_profitability": "Contribution profit = gross_profit - delivery_cost",
        "high_delivery_cost_city": "Delivery cost per order = total delivery cost / order count",
        "break_even_challenge": "Per-order contribution = (gross_profit - delivery_cost) / orders",
        "cost_control_opportunity": "Expense share = category_amount / total_expenses * 100",
        "strong_opportunity_city": "From Part 9 market_service.compute_scores()",
        "insufficient_market_research": "Check market_research table for city records",
        "high_competitive_intensity": "Count of demo + imported competitor records per city",
        "expansion_validation_needed": "Score from Part 9; data_confidence from market_service",
        "expansion_operational_risk": "City.has_quickbite_center flag and margin check",
    }
    return calcs.get(rule_name, "Calculated from actual database records")


def _explanation_limitations(rule_name: str, raw: Dict) -> List[str]:
    limitations = {
        "revenue_declining_city": [
            "Revenue change is vs the previous equal-length window, which may not be a full business cycle.",
            "Does not identify the cause of the decline.",
        ],
        "high_potential_category": [
            "Category margin uses item-level COGS; product cost data must be present.",
            "Growth potential is inferred, not measured.",
        ],
        "declining_month": [
            "Statistical threshold is data-relative; small datasets may flag normal variation.",
            "Does not identify the cause of the drop.",
        ],
        "increasing_demand_product": [
            "Trend is based on monthly revenue only; unit costs are not considered.",
            "Growth does not guarantee future performance.",
        ],
        "low_aov_city": [
            "AOV improvement is an estimate; actual results depend on customer behavior.",
            "Does not account for margin impact of larger orders.",
        ],
        "revenue_concentration": [
            "Concentration is a structural observation, not a forecast.",
            "Diversification takes time and investment.",
        ],
        "at_risk_customers": [
            "At Risk segment is from the stored customer.segment RFM snapshot (Part 2 seed); scores are recomputed from current order data.",
            "Reactivation success is not guaranteed.",
        ],
        "poor_repeat_city": [
            "Repeat rate depends on the window length; short windows understate it.",
            "Does not identify why customers do not return.",
        ],
        "declining_segment": [
            "Segment data is from the stored customer.segment RFM snapshot (Part 2 seed); scores are recomputed from current order data.",
            "Segment-level intervention may not reach all customers.",
        ],
        "declining_hv_customer": [
            "Based on lifetime_value threshold; value may have changed.",
            "Single customer outreach may not be scalable.",
        ],
        "high_margin_product": [
            "Margin uses product cost; products without cost are excluded.",
            "High margin does not guarantee high volume.",
        ],
        "weak_product": [
            "Low performance may be seasonal or recent launch.",
            "Does not consider strategic importance.",
        ],
        "category_opportunity": [
            "Category margin depends on product cost data.",
            "Growth potential is inferred.",
        ],
        "campaign_positive_roi": [
            "Attribution is based on campaign Usage records, which may not capture all conversions.",
            "ROI does not include all campaign costs.",
        ],
        "campaign_poor_performance": [
            "Negative ROI may be due to timing; campaigns may need optimization, not cancellation.",
            "Attribution limitations apply.",
        ],
        "excessive_discounting": [
            "Discount share is a snapshot; some discounting may be strategic.",
            "Does not identify which discounts are excessive.",
        ],
        "discount_vs_no_discount": [
            "AOV comparison does not control for customer mix or order composition.",
            "Correlation, not causation.",
        ],
        "target_segment_opportunity": [
            "Segment data is from the stored customer.segment RFM snapshot (Part 2 seed); scores are recomputed from current order data.",
            "Revenue per customer is an average; individual results vary.",
        ],
        "expense_increase": [
            "Expense data coverage may be partial (see financial analysis for coverage status).",
            "Increase does not identify root cause.",
        ],
        "low_margin_city": [
            "Margin uses COGS from order items; delivery cost is separate.",
            "Low margin may be seasonal.",
        ],
        "weak_city_profitability": [
            "Operating expenses are excluded when not available in the window.",
            "Does not account for fixed cost allocation.",
        ],
        "high_delivery_cost_city": [
            "Delivery cost is from Delivery table records; some orders may lack delivery records.",
            "Negotiation outcomes are not guaranteed.",
        ],
        "break_even_challenge": [
            "Per-order contribution excludes operating expenses.",
            "Break-even depends on total fixed costs, which may not be in this window.",
        ],
        "cost_control_opportunity": [
            "High expense share does not mean the expense is wasteful.",
            "Fixed costs may be necessary investments.",
        ],
        "strong_opportunity_city": [
            "Opportunity score is provisional (Part 9); external market data is included only when imported.",
            "Score does not guarantee expansion success.",
        ],
        "insufficient_market_research": [
            "No external market data has been imported for this city.",
            "Existing customers is from Part 2 seed data.",
        ],
        "high_competitive_intensity": [
            "Demo competitor records are synthetic estimates, not verified intelligence.",
            "Imported competitors are from user uploads only.",
        ],
        "expansion_validation_needed": [
            "Data confidence is 'internal performance data only' — no external market research imported.",
            "Score is provisional.",
        ],
        "expansion_operational_risk": [
            "No QuickBite center means hub investment is required before serving the city.",
            "Margin data may be limited.",
        ],
    }
    return limitations.get(rule_name, ["Based on available data; see data confidence notes."])


def _explanation_suggested_action(rule_name: str, raw: Dict) -> str:
    actions = {
        "revenue_declining_city": f"Investigate {raw.get('city') or 'city'} revenue decline: analyze orders, AOV, customer retention, and external factors.",
        "high_potential_category": f"Promote {raw.get('category') or 'category'} products and analyze customer demand drivers.",
        "declining_month": f"Analyze {raw.get('month') or 'month'} revenue drop: check orders, customer activity, and external factors.",
        "increasing_demand_product": f"Feature {raw.get('name') or 'product'} in promotions and analyze demand drivers.",
        "low_aov_city": f"Test bundles and minimum-order incentives in {raw.get('city') or 'city'} to raise AOV.",
        "revenue_concentration": "Develop additional cities to reduce revenue concentration risk.",
        "at_risk_customers": "Launch targeted reactivation campaign for At Risk customers within 7 days.",
        "poor_repeat_city": f"Improve {raw.get('city') or 'city'} customer retention with repeat purchase incentives.",
        "declining_segment": f"Test targeted retention campaigns for {raw.get('segment') or 'segment'} segment.",
        "declining_hv_customer": f"Reach out to high-value customer {raw.get('customer_id') or 'customer'} with personalized offer.",
        "high_margin_product": f"Feature {raw.get('name') or 'product'} in high-margin promotions and app banners.",
        "weak_product": f"Review {raw.get('name') or 'product'} pricing, placement, and quality; consider discontinuation.",
        "category_opportunity": f"Invest in {raw.get('category') or 'category'} product development and promotion.",
        "campaign_positive_roi": f"Continue and scale {raw.get('name') or 'campaign'} while monitoring ROI.",
        "campaign_poor_performance": f"Review or pause {raw.get('name') or 'campaign'} and reallocate budget to better-performing campaigns.",
        "excessive_discounting": "Review discount strategy: optimize discount depth and target high-value customers.",
        "discount_vs_no_discount": "Review discount structure to minimize AOV impact; consider threshold-based discounts.",
        "target_segment_opportunity": f"Target {raw.get('segment') or 'segment'} segment with reactivation campaigns.",
        "expense_increase": f"Review {raw.get('category') or 'category'} expense drivers and identify cost control opportunities.",
        "low_margin_city": f"Analyze {raw.get('city') or 'city'} cost structure, pricing, and delivery economics.",
        "weak_city_profitability": f"Improve {raw.get('city') or 'city'} economics or reconsider city presence.",
        "high_delivery_cost_city": f"Negotiate better delivery rates for {raw.get('city') or 'city'} with delivery partners.",
        "break_even_challenge": f"Improve {raw.get('city') or 'city'} order economics: increase AOV, reduce delivery cost, or improve margin.",
        "cost_control_opportunity": f"Review {raw.get('category') or 'category'} for optimization opportunities without compromising service quality.",
        "strong_opportunity_city": f"Evaluate {raw.get('city') or 'city'} for expansion with proper due diligence and market research.",
        "insufficient_market_research": f"Import market research for {raw.get('city') or 'city'} before making expansion decisions.",
        "high_competitive_intensity": f"Analyze {raw.get('city') or 'city'} competitive landscape before expansion.",
        "expansion_validation_needed": f"Validate {raw.get('city') or 'city'} opportunity with additional market research before expansion.",
        "expansion_operational_risk": f"Plan {raw.get('city') or 'city'} hub setup and validate economics before expansion.",
    }
    return actions.get(rule_name, "Review and take appropriate action.")


def _upsert_recommendations(db: Session, recommendations: List[Dict]) -> None:
    """Insert or update recommendations by (rule_name, city_or_segment)."""
    valid_columns = {
        "id", "title", "category", "description", "supporting_observation",
        "supporting_metrics", "business_impact", "priority", "confidence",
        "suggested_action", "expected_outcome", "required_resources",
        "city_or_segment", "status", "created_at", "rule_name",
        "explanation",
        "impact_score", "urgency_score", "confidence_score", "effort_score",
        "overall_score", "target_completion_date", "owner", "notes",
    }
    # Assign monotonic IDs to new (non-existing) recommendations.
    existing_keys = set()
    for rec in recommendations:
        key = (rec["rule_name"], rec.get("city_or_segment") or "")
        existing_keys.add(key)

    # Find the next available id number.
    rows = db.execute(
        select(Recommendation.id)
    ).scalars().all()
    nums = []
    for rid in rows:
        if rid and rid.startswith("rec-"):
            try:
                nums.append(int(rid[4:]))
            except ValueError:
                pass
    next_num = (max(nums) if nums else 0) + 1

    for rec in recommendations:
        key = (rec["rule_name"], rec.get("city_or_segment") or "")
        existing = db.execute(
            select(Recommendation).where(
                Recommendation.rule_name == rec["rule_name"],
                Recommendation.city_or_segment == rec["city_or_segment"],
            )
        ).scalars().first()
        if existing:
            rec["id"] = existing.id
            for k, v in rec.items():
                # Keep what the user set: status, owner, target date and notes.
                if k in USER_MANAGED_FIELDS or k in ("id", "created_at"):
                    continue
                if k not in valid_columns:
                    continue
                if k == "explanation" and v is not None:
                    setattr(existing, k, v.json() if hasattr(v, "json") else str(v))
                else:
                    setattr(existing, k, v)
            # Return the stored values so the response matches the database.
            for k in USER_MANAGED_FIELDS:
                if k in rec and k in valid_columns:
                    rec[k] = getattr(existing, k)
        else:
            rec_id = f"rec-{next_num:04d}"
            next_num += 1
            filtered = {k: v for k, v in rec.items() if k in valid_columns}
            filtered["id"] = rec_id
            if "explanation" in filtered and filtered["explanation"] is not None:
                filtered["explanation"] = filtered["explanation"].json() if hasattr(filtered["explanation"], "json") else str(filtered["explanation"])
            db.add(Recommendation(**filtered))
            rec["id"] = rec_id
    db.commit()


def _estimate_revenue_improvement(recommendations: List[Dict]) -> Optional[float]:
    """Estimate potential revenue improvement from recommendations.

    This is a scenario estimate based on explicit assumptions, not guaranteed
    savings. Only recommendations with computable impact are included.
    """
    total = 0.0
    for rec in recommendations:
        rule = rec.get("rule_name")
        if rule == "low_aov_city":
            # Assume 10% of the AOV gap can be captured on 20% of orders
            gap = rec.get("impact_score", 0) * 1000  # proxy
            total += gap * 0.1 * 0.2
        elif rule == "revenue_declining_city":
            # Assume stabilizing half the decline
            total += rec.get("impact_score", 0) * 5000 * 0.5
        elif rule == "at_risk_customers":
            # Assume 15% reactivation of at-risk revenue
            total += rec.get("impact_score", 0) * 10000 * 0.15
        elif rule == "high_potential_category":
            # Assume 5% category growth
            total += rec.get("impact_score", 0) * 20000 * 0.05
    return round(total, 2) if total else None


def _estimate_cost_reduction(recommendations: List[Dict]) -> Optional[float]:
    """Estimate potential cost reduction from recommendations.

    This is a scenario estimate based on explicit assumptions, not guaranteed
    savings.
    """
    total = 0.0
    for rec in recommendations:
        rule = rec.get("rule_name")
        if rule == "excessive_discounting":
            # Assume 20% reduction in discount spend
            total += rec.get("impact_score", 0) * 50000 * 0.2
        elif rule == "high_delivery_cost_city":
            # Assume 10% delivery cost reduction
            total += rec.get("impact_score", 0) * 10000 * 0.1
        elif rule == "cost_control_opportunity":
            # Assume 10% expense reduction
            total += rec.get("impact_score", 0) * 30000 * 0.1
        elif rule == "campaign_poor_performance":
            # Assume stopping the campaign saves spend
            total += rec.get("impact_score", 0) * 20000
    return round(total, 2) if total else None


def get_recommendation(db: Session, recommendation_id: str) -> RecommendationDetail:
    """Get a single recommendation with full details."""
    rec = db.execute(
        select(Recommendation).where(Recommendation.id == recommendation_id)
    ).scalars().first()
    if not rec:
        raise NotFoundError(f"Recommendation {recommendation_id} not found.")

    notes = db.execute(
        select(RecommendationNote)
        .where(RecommendationNote.recommendation_id == recommendation_id)
        .order_by(RecommendationNote.created_at.desc())
    ).scalars().all()

    return RecommendationDetail(
        id=rec.id,
        title=rec.title,
        category=rec.category,
        description=rec.description,
        supporting_observation=rec.supporting_observation,
        supporting_metrics=rec.supporting_metrics,
        business_impact=rec.business_impact,
        priority=rec.priority,
        confidence=rec.confidence,
        suggested_action=rec.suggested_action,
        expected_outcome=rec.expected_outcome,
        required_resources=rec.required_resources,
        city_or_segment=rec.city_or_segment,
        status=rec.status,
        created_at=rec.created_at,
        rule_name=rec.rule_name,
        impact_score=rec.impact_score,
        urgency_score=rec.urgency_score,
        confidence_score=rec.confidence_score,
        effort_score=rec.effort_score,
        overall_score=rec.overall_score,
        target_completion_date=rec.target_completion_date,
        owner=rec.owner,
        notes=[RecommendationNoteRow(
            id=n.id,
            author=n.author,
            note=n.note,
            created_at=n.created_at,
        ) for n in notes],
        explanation=RuleExplanation(**json.loads(rec.explanation)) if rec.explanation else RuleExplanation(rule_name=rec.rule_name, metric_label='', current_value=None, benchmark_value=None, threshold='', data_period={}, calculation='', limitations=[], suggested_next_action=''),
    )


def update_recommendation_status(
    db: Session, recommendation_id: str, status: str
) -> RecommendationRow:
    """Update recommendation status."""
    rec = db.execute(
        select(Recommendation).where(Recommendation.id == recommendation_id)
    ).scalars().first()
    if not rec:
        raise NotFoundError(f"Recommendation {recommendation_id} not found.")

    valid_statuses = ["Not Started", "Pending", "Accepted", "Rejected", "In Progress", "Completed"]
    status = (status or "").strip()
    if status not in valid_statuses:
        from app.core.errors import InvalidParameterError
        raise InvalidParameterError(
            f"Invalid status '{status}'. Valid: {valid_statuses}",
            code="invalid_parameter",
            details={"field": "status", "allowed": valid_statuses},
        )

    rec.status = status
    db.commit()

    return {
        "id": rec.id,
        "title": rec.title,
        "category": rec.category,
        "priority": rec.priority,
        "confidence": rec.confidence,
        "status": rec.status,
        "owner": rec.owner,
        "target_completion_date": rec.target_completion_date,
        "created_at": rec.created_at,
    }


def assign_recommendation(
    db: Session, recommendation_id: str, owner: str, target_date: Optional[str] = None
) -> RecommendationRow:
    """Assign a recommendation to an owner."""
    rec = db.execute(
        select(Recommendation).where(Recommendation.id == recommendation_id)
    ).scalars().first()
    if not rec:
        raise NotFoundError(f"Recommendation {recommendation_id} not found.")

    from app.core.errors import InvalidParameterError

    clean_owner = (owner or "").strip()
    clean_date = (target_date or "").strip() or None
    if not clean_owner and not clean_date:
        raise InvalidParameterError(
            "Provide an owner or a target date.",
            code="invalid_parameter",
        )
    if clean_date:
        try:
            from datetime import date as _date
            _date.fromisoformat(clean_date)
        except ValueError:
            raise InvalidParameterError(
                f"Invalid target_date '{clean_date}'. Expected YYYY-MM-DD.",
                code="invalid_parameter",
            )
    rec.owner = clean_owner or None
    if clean_date is not None:
        rec.target_completion_date = clean_date
    db.commit()

    return {
        "id": rec.id,
        "title": rec.title,
        "category": rec.category,
        "priority": rec.priority,
        "confidence": rec.confidence,
        "status": rec.status,
        "owner": rec.owner,
        "target_completion_date": rec.target_completion_date,
        "created_at": rec.created_at,
    }


def add_note(db: Session, recommendation_id: str, author: str, note: str) -> RecommendationNoteRow:
    """Add a note to a recommendation."""
    from app.core.errors import InvalidParameterError

    rec = db.execute(
        select(Recommendation).where(Recommendation.id == recommendation_id)
    ).scalars().first()
    if not rec:
        raise NotFoundError(f"Recommendation {recommendation_id} not found.")

    clean_author = (author or "").strip()
    clean_note = (note or "").strip()
    if not clean_note:
        raise InvalidParameterError("Note text is required.", code="invalid_parameter")
    author = clean_author or "Analyst"
    note = clean_note

    note_row = RecommendationNote(
        recommendation_id=recommendation_id,
        author=author,
        note=note,
        created_at=TODAY,
    )
    db.add(note_row)
    db.commit()

    return RecommendationNoteRow(
        id=note_row.id,
        author=note_row.author,
        note=note_row.note,
        created_at=note_row.created_at,
    )


def get_summary(db: Session, filters: Filters) -> RecommendationsSummary:
    """Get recommendation summary KPIs."""
    effective = filters.with_dates(*data_range(db, filters))
    city_perf = _city_perf(db, effective)
    data = generate_recommendations(db, filters)

    return data.summary


def get_insights(db: Session, filters: Filters) -> List[InsightRow]:
    """Get insights from the recommendation engine."""
    effective = filters.with_dates(*data_range(db, filters))
    city_perf = _city_perf(db, effective)

    insights = []

    # Revenue insights
    try:
        declining = _rule_revenue_declining_city(db, effective, city_perf)
        for d in declining:
            insights.append(InsightRow(
                id=f"insight-revenue-{d['city_id']}",
                title=f"{d['city']} revenue declined {d['change_pct']:.1f}%",
                observation=f"Revenue fell from ₹{d['prev_revenue']:,.0f} to ₹{d['revenue']:,.0f}.",
                metric={"label": "Revenue change", "value": d["change_pct"], "unit": "percent"},
                implication="Revenue decline requires investigation.",
                action=f"Investigate {d['city']} revenue drivers.",
                priority="high",
                tone="negative",
            ))
    except Exception:
        pass

    # Margin insights
    try:
        low_margin = _rule_low_margin_city(db, effective, city_perf)
        for m in low_margin:
            insights.append(InsightRow(
                id=f"insight-margin-{m['city_id']}",
                title=f"{m['city']} margin below target",
                observation=f"Gross margin is {m['gross_margin_pct']:.1f}%.",
                metric={"label": "Gross margin", "value": m["gross_margin_pct"], "unit": "percent"},
                implication="Low margin affects profitability.",
                action=f"Analyze {m['city']} cost structure.",
                priority="medium",
                tone="warning",
            ))
    except Exception:
        pass

    # Customer insights
    try:
        at_risk = _rule_at_risk_customers(db, effective, city_perf)
        for a in at_risk:
            insights.append(InsightRow(
                id="insight-at-risk",
                title="At Risk customers need attention",
                observation=f"At Risk segment: {a['customers']} customers, {a['repeat_rate_pct']:.1f}% repeat rate.",
                metric={"label": "At Risk customers", "value": a["customers"], "unit": "count"},
                implication="Churn risk in At Risk segment.",
                action="Launch reactivation campaign.",
                priority="high",
                tone="negative",
            ))
    except Exception:
        pass

    return insights


def get_priority_analysis(db: Session, filters: Filters) -> List[PriorityAnalysisRow]:
    """Get priority analysis for all recommendations."""
    data = generate_recommendations(db, filters)
    total = len(data.recommendations)
    counts: Dict[str, int] = {}
    for r in data.recommendations:
        counts[r.priority] = counts.get(r.priority, 0) + 1
    rows = [
        PriorityAnalysisRow(
            priority=p,
            count=counts.get(p, 0),
            percentage=round(counts.get(p, 0) / total * 100, 1) if total else 0.0,
        )
        for p in ["Critical", "High", "Medium", "Low"]
        if counts.get(p, 0) > 0
    ]
    return rows


def get_impact_analysis(db: Session, filters: Filters) -> List[ImpactAnalysisRow]:
    """Get impact analysis for all recommendations."""
    data = generate_recommendations(db, filters)
    # Group by category and aggregate
    by_category: Dict[str, Dict] = {}
    for r in data.recommendations:
        cat = r.category
        if cat not in by_category:
            by_category[cat] = {"count": 0, "revenue": 0.0, "cost": 0.0}
        by_category[cat]["count"] += 1
        by_category[cat]["revenue"] += _estimate_single_revenue_impact(r) or 0
        by_category[cat]["cost"] += _estimate_single_cost_impact(r) or 0

    descriptions = {
        "Revenue Growth": "Recommendations to grow and stabilize revenue across cities, categories and products.",
        "Customer Retention": "Recommendations to reduce churn risk and improve repeat purchase rates.",
        "Product Performance": "Recommendations to optimize product margins, discontinue weak performers and capture category opportunities.",
        "Marketing Optimization": "Recommendations to improve campaign ROI, reduce excessive discounting and target high-potential segments.",
        "Financial Improvement": "Recommendations to improve city margins, control delivery and operating expenses, and reach break-even.",
        "Market Expansion": "Recommendations to prioritize high-opportunity cities, close market-research gaps and manage competitive intensity.",
    }
    rows = [
        ImpactAnalysisRow(
            impact_category=cat,
            count=by_category[cat]["count"],
            description=descriptions.get(cat, cat),
            estimated_revenue_impact=round(by_category[cat]["revenue"], 2),
            estimated_cost_impact=round(by_category[cat]["cost"], 2),
        )
        for cat in sorted(by_category.keys())
    ]
    return rows


def _estimate_single_revenue_impact(rec: Dict) -> Optional[float]:
    """Estimate revenue impact for a single recommendation."""
    rule = rec.get("rule_name") if isinstance(rec, dict) else rec.rule_name
    impact = rec.get("impact_score", 0) if isinstance(rec, dict) else (rec.impact_score or 0)
    if rule == "low_aov_city":
        return impact * 1000 * 0.1 * 0.2
    elif rule == "revenue_declining_city":
        return impact * 5000 * 0.5
    elif rule == "at_risk_customers":
        return impact * 10000 * 0.15
    elif rule == "high_potential_category":
        return impact * 20000 * 0.05
    return None


def _estimate_single_cost_impact(rec: Dict) -> Optional[float]:
    """Estimate cost impact for a single recommendation."""
    rule = rec.get("rule_name") if isinstance(rec, dict) else rec.rule_name
    impact = rec.get("impact_score", 0) if isinstance(rec, dict) else (rec.impact_score or 0)
    if rule == "excessive_discounting":
        return impact * 50000 * 0.2
    elif rule == "high_delivery_cost_city":
        return impact * 10000 * 0.1
    elif rule == "cost_control_opportunity":
        return impact * 30000 * 0.1
    elif rule == "campaign_poor_performance":
        return impact * 20000
    return None
