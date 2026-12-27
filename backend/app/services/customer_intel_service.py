"""
Customer intelligence services (Part 6).

This module is additive to ``app.services.customer_service``: the Part 3
directory/summary/segments/retention endpoints keep working unchanged, and the
new endpoints in this module provide RFM segmentation, cohort retention,
lifetime value, churn risk and recommendations.

Analytical segmentation (RFM) is descriptive: it ranks the customers that are
actually in the database. Nothing here is a trained predictive model.
"""

from datetime import date, datetime, timedelta
import re
from typing import Dict, List, Optional, Sequence

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.analytics.customers import activity_totals, retention_summary
from app.analytics.metrics import median, safe_pct
from app.analytics.rfm import (
    SEGMENT_DEFINITIONS,
    SEGMENT_ORDER,
    build_rfm_cohort,
    dormant_customers,
    rfm_code_distribution,
    score_distribution,
    score_matrix,
    segment_summary,
)
from app.api.deps import Pagination
from app.core.errors import InvalidParameterError, NotFoundError
from app.database.sa_models import City, Customer, CustomerNote, CustomerTag, Order
from app.services.filters import Filters
from app.services.scope import data_range, previous_period_filters, scope_subquery
from app.utils.dates import iter_months, month_start

# Churn-risk thresholds. Risk is measured against each customer's own observed
# ordering cadence (window days / orders in window) rather than one global day
# count, so a weekly buyer and a quarterly buyer are judged on their own rhythm.
# These are business rules, not model outputs.
RISK_HIGH_CADENCE_MULTIPLE = 3.0
RISK_MEDIUM_CADENCE_MULTIPLE = 2.0
RISK_HIGH_ABSOLUTE_DAYS = 120
RISK_MEDIUM_ABSOLUTE_DAYS = 60
RISK_MIN_GAP_DAYS = 14.0
RISK_SINGLE_ORDER_DAYS = 30

RISK_BANDS = ("Low", "Medium", "High")


def _resolved(db: Session, filters: Filters) -> Filters:
    start, end = data_range(db, filters)
    return filters.with_dates(start, end)


def _half_split_counts(db: Session, filters: Filters) -> Dict[str, Dict[str, int]]:
    """Orders per customer in the first and second half of the window."""
    start, end = filters.start_date, filters.end_date
    if not start or not end:
        return {}
    midpoint = start + timedelta(days=max((end - start).days // 2, 0))
    scope = scope_subquery(filters)

    rows = db.execute(
        select(
            scope.c.customer_id,
            func.count(scope.c.order_id),
            func.sum(
                case((scope.c.order_day <= midpoint.isoformat(), 1), else_=0)
            ),
        )
        .select_from(scope)
        .group_by(scope.c.customer_id)
    ).all()

    result: Dict[str, Dict[str, int]] = {}
    for customer_id, orders, earlier in rows:
        total = int(orders or 0)
        early = int(earlier or 0)
        result[str(customer_id)] = {
            "orders": total,
            "earlier_orders": early,
            "later_orders": total - early,
        }
    return result


# ------------------------------------------------------------------- RFM report


def rfm(db: Session, filters: Filters) -> Dict:
    effective = _resolved(db, filters)
    start, end = effective.start_date, effective.end_date
    records = build_rfm_cohort(db, effective)
    previous_filters, previous_start, previous_end = previous_period_filters(db, effective)

    total_revenue = sum(record["revenue"] for record in records)
    segments = segment_summary(records, total_revenue)
    for row in segments:
        row["share_of_customers_pct"] = (
            round(row["customers"] / len(records) * 100, 2) if records else None
        )

    # Previous-window segment sizes, so the comparison table can show movement.
    previous_records = build_rfm_cohort(db, previous_filters)
    previous_counts = {row["segment"]: row["customers"] for row in segment_summary(
        previous_records, sum(record["revenue"] for record in previous_records)
    )}
    for row in segments:
        previous_count = previous_counts.get(row["segment"], 0)
        row["previous_customers"] = previous_count
        row["customer_change"] = row["customers"] - previous_count

    dormant = dormant_customers(db, effective)
    without_orders = len(dormant)

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "basis": "rfm_percentile_ranks",
        "scoring_method": (
            "Each dimension is scored 1-5 by rank percentile within the cohort: the value is "
            "ranked, ties share an average rank, and the percentile is split into five equal "
            "bands. Recency is inverted so a shorter gap scores higher. If every value is "
            "identical (or there is a single customer) that dimension scores a neutral 3."
        ),
        "cohort_size": len(records),
        "customers_without_orders": without_orders,
        "total_revenue": round(total_revenue, 2),
        "segments": segments,
        "segment_order": SEGMENT_ORDER,
        "score_distribution": {
            "recency": score_distribution(records, "r_score"),
            "frequency": score_distribution(records, "f_score"),
            "monetary": score_distribution(records, "m_score"),
        },
        "score_matrix": score_matrix(records),
        "rfm_codes": rfm_code_distribution(records),
        "previous_period": {
            "start": previous_start.isoformat(),
            "end": previous_end.isoformat(),
            "cohort_size": len(previous_records),
        },
        "definitions": {
            "recency_days": "days between the customer's last completed order and the window end",
            "frequency": "completed, non-returned orders inside the window",
            "monetary": "net revenue (post-discount order_value) inside the window",
        },
        "segment_definitions": SEGMENT_DEFINITIONS,
        "note": (
            "RFM segmentation is descriptive analysis of observed orders, not a prediction. "
            "Customers with no completed order in the window are excluded from scoring and "
            "reported as customers_without_orders."
        ),
    }


# ---------------------------------------------------------------------- cohorts


def cohorts(db: Session, filters: Filters, max_periods: int = 12) -> Dict:
    """Monthly retention cohorts based on first purchase inside the window."""
    effective = _resolved(db, filters)
    start, end = effective.start_date, effective.end_date
    scope = scope_subquery(effective)

    pairs = db.execute(
        select(scope.c.customer_id, scope.c.month).distinct().select_from(scope)
    ).all()

    months_by_customer: Dict[str, set] = {}
    for customer_id, month in pairs:
        months_by_customer.setdefault(str(customer_id), set()).add(str(month))

    all_months = [month.strftime("%Y-%m") for month in iter_months(start, end)]
    month_index = {key: index for index, key in enumerate(all_months)}

    cohort_members: Dict[str, set] = {}
    for customer_id, months in months_by_customer.items():
        first_month = min(months)
        cohort_members.setdefault(first_month, set()).add(customer_id)

    cohorts_out: List[Dict] = []
    for cohort_month in sorted(cohort_members, key=lambda key: month_index.get(key, 0)):
        members = cohort_members[cohort_month]
        base_index = month_index.get(cohort_month)
        if base_index is None:
            continue
        periods: List[Dict] = []
        for offset in range(max_periods):
            target_index = base_index + offset
            if target_index >= len(all_months):
                break
            target_month = all_months[target_index]
            retained = sum(
                1 for customer_id in members if target_month in months_by_customer[customer_id]
            )
            periods.append(
                {
                    "period_index": offset,
                    "month": target_month,
                    "retained_customers": retained,
                    "retention_rate_pct": round(retained / len(members) * 100, 2)
                    if members
                    else None,
                }
            )
        cohorts_out.append(
            {
                "cohort": cohort_month,
                "customers": len(members),
                "periods": periods,
            }
        )

    # Retention by month offset, weighted across every cohort that reaches it.
    offset_totals: Dict[int, Dict[str, int]] = {}
    for cohort in cohorts_out:
        for period in cohort["periods"]:
            bucket = offset_totals.setdefault(
                period["period_index"], {"retained": 0, "base": 0}
            )
            bucket["retained"] += period["retained_customers"]
            bucket["base"] += cohort["customers"]

    average_curve = [
        {
            "period_index": offset,
            "retained_customers": values["retained"],
            "base_customers": values["base"],
            "retention_rate_pct": round(values["retained"] / values["base"] * 100, 2)
            if values["base"]
            else None,
        }
        for offset, values in sorted(offset_totals.items())
    ]

    month_one = next(
        (row["retention_rate_pct"] for row in average_curve if row["period_index"] == 1),
        None,
    )
    month_three = next(
        (row["retention_rate_pct"] for row in average_curve if row["period_index"] == 3),
        None,
    )

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "months": all_months,
        "cohorts": cohorts_out,
        "average_curve": average_curve,
        "summary": {
            "cohorts": len(cohorts_out),
            "largest_cohort": max(
                (cohort["customers"] for cohort in cohorts_out), default=0
            ),
            "month_1_retention_pct": month_one,
            "month_3_retention_pct": month_three,
        },
        "definition": (
            "A cohort is every customer whose first completed, non-returned order inside the "
            "window falls in that month. Period 0 is the cohort month itself, so it is 100% by "
            "construction. Period n is the share of the cohort with at least one completed "
            "order n months later."
        ),
        "note": (
            "Cohorts are formed inside the selected window, so a narrow window produces small "
            "cohorts. Retention counts any completed order in the month, not a repeat of the "
            "same basket."
        ),
    }


# ------------------------------------------------------------- lifetime value


def clv(db: Session, filters: Filters, limit: int = 10) -> Dict:
    effective = _resolved(db, filters)
    start, end = effective.start_date, effective.end_date

    # Historical value uses every completed order ever recorded for the
    # customer (date filters removed); city/category/segment filters still apply.
    lifetime_filters = effective.without_dates()
    lifetime_scope = scope_subquery(lifetime_filters)
    rows = db.execute(
        select(
            lifetime_scope.c.customer_id,
            func.count(lifetime_scope.c.order_id),
            func.coalesce(func.sum(lifetime_scope.c.order_value), 0.0),
            func.min(lifetime_scope.c.order_day),
            func.max(lifetime_scope.c.order_day),
        )
        .select_from(lifetime_scope)
        .group_by(lifetime_scope.c.customer_id)
    ).all()

    window_records = {
        record["customer_id"]: record for record in build_rfm_cohort(db, effective)
    }

    total_revenue = sum(float(row[2] or 0.0) for row in rows)
    total_orders = sum(int(row[1] or 0) for row in rows)
    lifetimes = [float(row[2] or 0.0) for row in rows]

    repeat_customers = sum(1 for row in rows if int(row[1] or 0) >= 2)
    repeat_share = (repeat_customers / len(rows)) if rows else 0.0
    overall_aov = (total_revenue / total_orders) if total_orders else None

    # Transparent predictive estimate. Not a validated model.
    #   12-month value = AOV x purchases per month x 12 x repeat-purchase survival
    # where survival is the observed 2+ order share of the customer base (a crude
    # proxy for the probability a customer keeps buying).
    months_span = max(((end - start).days + 1) / 30.0, 1.0)
    purchase_rate = (total_orders / len(rows) / months_span) if rows else None
    predictive_average = None
    if overall_aov is not None and purchase_rate is not None:
        predictive_average = round(
            overall_aov * purchase_rate * 12 * repeat_share, 2
        )

    per_customer: List[Dict] = []
    for customer_id, orders, revenue, first_order, last_order in rows:
        customer_id = str(customer_id)
        orders_value = int(orders or 0)
        revenue_value = float(revenue or 0.0)
        window_record = window_records.get(customer_id)
        per_customer.append(
            {
                "customer_id": customer_id,
                "name": window_record["name"] if window_record else None,
                "city": window_record["city"] if window_record else None,
                "segment": window_record["segment"] if window_record else None,
                "lifetime_orders": orders_value,
                "historical_clv": round(revenue_value, 2),
                "avg_order_value": round(revenue_value / orders_value, 2)
                if orders_value
                else None,
                "first_order_date": str(first_order) if first_order else None,
                "last_order_date": str(last_order) if last_order else None,
                "is_repeat_customer": orders_value >= 2,
            }
        )

    def _group(key: str) -> List[Dict]:
        buckets: Dict[str, Dict] = {}
        for record in per_customer:
            label = record.get(key) or "Unassigned"
            bucket = buckets.setdefault(
                label, {"label": label, "customers": 0, "revenue": 0.0, "orders": 0}
            )
            bucket["customers"] += 1
            bucket["revenue"] += record["historical_clv"]
            bucket["orders"] += record["lifetime_orders"]
        return [
            {
                "label": bucket["label"],
                "customers": bucket["customers"],
                "revenue": round(bucket["revenue"], 2),
                "orders": bucket["orders"],
                "avg_clv": round(bucket["revenue"] / bucket["customers"], 2)
                if bucket["customers"]
                else None,
            }
            for bucket in sorted(
                buckets.values(), key=lambda item: item["revenue"], reverse=True
            )
        ]

    by_segment = [
        row for row in _group("segment") if row["label"] != "Unassigned"
    ]
    by_segment.sort(
        key=lambda row: SEGMENT_ORDER.index(row["label"])
        if row["label"] in SEGMENT_ORDER
        else 99
    )

    top = sorted(
        per_customer, key=lambda record: record["historical_clv"], reverse=True
    )[:limit]

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "basis": "historical_observed_revenue",
        "average_historical_clv": round(total_revenue / len(rows), 2) if rows else None,
        "median_historical_clv": round(median(lifetimes), 2) if lifetimes else None,
        "total_historical_value": round(total_revenue, 2),
        "customers_with_orders": len(rows),
        "repeat_customer_share_pct": round(repeat_share * 100, 2) if rows else None,
        "predictive": {
            "available": predictive_average is not None,
            "average_12_month_estimate": predictive_average,
            "method": "avg_order_value x purchases_per_month x 12 x repeat_customer_share",
            "inputs": {
                "avg_order_value": round(overall_aov, 2) if overall_aov is not None else None,
                "purchases_per_month": round(purchase_rate, 3)
                if purchase_rate is not None
                else None,
                "repeat_customer_share_pct": round(repeat_share * 100, 2) if rows else None,
                "horizon_months": 12,
            },
            "warning": (
                "This is a simple arithmetic projection from observed averages, not a fitted "
                "or validated predictive model. It assumes the observed purchase rate and "
                "retention continue unchanged and should not be reported as forecast accuracy."
            ),
        },
        "by_segment": by_segment,
        "by_city": _group("city"),
        "top_customers": top,
        "limit": limit,
        "note": (
            "Historical CLV is observed net revenue across every completed order on record for "
            "the customer, independent of the selected date window. The predictive estimate is "
            "labelled separately and is not validated."
        ),
    }


# ------------------------------------------------------------------ churn risk


def risk_assessments(db: Session, filters: Filters) -> List[Dict]:
    """Risk band plus the reasons for every scored customer.

    Returned for the whole cohort (not only the high-risk list) so the customer
    table and profile can explain any customer's classification.
    """
    effective = _resolved(db, filters)
    records = build_rfm_cohort(db, effective)
    halves = _half_split_counts(db, effective)

    scored: List[Dict] = []
    for record in records:
        split = halves.get(record["customer_id"], {})
        earlier = int(split.get("earlier_orders", 0))
        later = int(split.get("later_orders", 0))
        recency = record["recency_days"]
        orders = record["orders"]

        # Expected gap between orders for this customer, from their own cadence.
        window_days = max((effective.end_date - effective.start_date).days + 1, 1)
        expected_gap = max(window_days / orders, RISK_MIN_GAP_DAYS) if orders else None
        cadence_multiple = round(recency / expected_gap, 2) if expected_gap else None

        reasons: List[str] = []
        if recency >= RISK_HIGH_ABSOLUTE_DAYS:
            band = "High"
            reasons.append(
                "No completed order for {:,} days, above the {:,}-day review threshold.".format(
                    recency, RISK_HIGH_ABSOLUTE_DAYS
                )
            )
        elif cadence_multiple is not None and cadence_multiple >= RISK_HIGH_CADENCE_MULTIPLE:
            band = "High"
            reasons.append(
                "Quiet for {:,} days against an expected gap of about {:,.0f} days from their "
                "own order history ({:,.1f}x their normal cadence).".format(
                    recency, expected_gap, cadence_multiple
                )
            )
        elif later == 0 and earlier >= 2 and recency >= RISK_MEDIUM_ABSOLUTE_DAYS:
            band = "High"
            reasons.append(
                "Bought {} times in the first half of the window but not once in the second "
                "half, last {:,} days ago.".format(earlier, recency)
            )
        elif recency >= RISK_MEDIUM_ABSOLUTE_DAYS:
            band = "Medium"
            reasons.append(
                "No completed order for {:,} days, above the {:,}-day watch threshold.".format(
                    recency, RISK_MEDIUM_ABSOLUTE_DAYS
                )
            )
        elif cadence_multiple is not None and cadence_multiple >= RISK_MEDIUM_CADENCE_MULTIPLE:
            band = "Medium"
            reasons.append(
                "Quiet for {:,} days against an expected gap of about {:,.0f} days "
                "({:,.1f}x their normal cadence).".format(
                    recency, expected_gap, cadence_multiple
                )
            )
        elif later < earlier and orders >= 3:
            band = "Medium"
            reasons.append(
                "Purchase frequency slowed: {} orders in the first half of the window versus "
                "{} in the second.".format(earlier, later)
            )
        elif orders == 1 and recency > RISK_SINGLE_ORDER_DAYS:
            band = "Medium"
            reasons.append(
                "Single order so far, placed {:,} days ago, so no repeat habit is "
                "established.".format(recency)
            )
        else:
            band = "Low"
            reasons.append(
                "Ordered {:,} days ago with {} order(s) in the window, in line with their "
                "normal cadence.".format(recency, orders)
            )

        if record["was_active_previous_window"]:
            reasons.append("Also had a completed order in the previous equal-length window.")
        else:
            reasons.append("No completed order in the previous equal-length window.")

        scored.append(
            {
                **{
                    key: record[key]
                    for key in (
                        "customer_id",
                        "name",
                        "city",
                        "segment",
                        "orders",
                        "revenue",
                        "recency_days",
                        "last_order_date",
                        "rfm_code",
                    )
                },
                "risk_level": band,
                "reasons": reasons,
                "earlier_orders": earlier,
                "later_orders": later,
                "expected_gap_days": round(expected_gap, 1) if expected_gap else None,
                "cadence_multiple": cadence_multiple,
                "was_active_previous_window": record["was_active_previous_window"],
            }
        )
    return scored


def churn_risk(db: Session, filters: Filters) -> Dict:
    effective = _resolved(db, filters)
    scored = risk_assessments(db, effective)

    bands: List[Dict] = []
    for band in RISK_BANDS:
        members = [record for record in scored if record["risk_level"] == band]
        bands.append(
            {
                "risk_level": band,
                "customers": len(members),
                "share_of_customers_pct": round(len(members) / len(scored) * 100, 2)
                if scored
                else None,
                "revenue": round(sum(record["revenue"] for record in members), 2),
                "avg_revenue_per_customer": round(
                    sum(record["revenue"] for record in members) / len(members), 2
                )
                if members
                else None,
                "avg_recency_days": round(
                    sum(record["recency_days"] for record in members) / len(members), 1
                )
                if members
                else None,
            }
        )

    high_risk = sorted(
        [record for record in scored if record["risk_level"] == "High"],
        key=lambda record: record["revenue"],
        reverse=True,
    )[:10]

    return {
        "period": {
            "start": effective.start_date.isoformat(),
            "end": effective.end_date.isoformat(),
        },
        "method": "rule_based_baseline",
        "rules": {
            "cadence_definition": (
                "expected_gap_days = window days / orders in window (minimum 14 days); "
                "cadence_multiple = days since last order / expected_gap_days"
            ),
            "high": [
                "no completed order for >= {} days".format(RISK_HIGH_ABSOLUTE_DAYS),
                "days since last order >= {}x the customer's own expected gap".format(
                    RISK_HIGH_CADENCE_MULTIPLE
                ),
                "2+ earlier orders and no order in the second half of the window, last order "
                ">= {} days ago".format(RISK_MEDIUM_ABSOLUTE_DAYS),
            ],
            "medium": [
                "no completed order for >= {} days".format(RISK_MEDIUM_ABSOLUTE_DAYS),
                "days since last order >= {}x the customer's own expected gap".format(
                    RISK_MEDIUM_CADENCE_MULTIPLE
                ),
                "fewer orders in the second half of the window than the first (3+ orders)",
                "single order placed more than {} days before the window end".format(
                    RISK_SINGLE_ORDER_DAYS
                ),
            ],
            "low": ["none of the above; activity is in line with the customer's cadence"],
        },
        "bands": bands,
        "high_risk_customers": high_risk,
        "scored_customers": len(scored),
        "note": (
            "This is inactivity-based risk, not confirmed churn and not a machine-learning "
            "model. A high-risk customer may have simply paused; no cancellation event exists "
            "in the data to validate against."
        ),
    }


# ------------------------------------------------------------- recommendations


def recommendations(db: Session, filters: Filters) -> Dict:
    rfm_data = rfm(db, filters)
    clv_data = clv(db, filters, limit=5)
    risk_data = churn_risk(db, filters)
    effective = _resolved(db, filters)
    activity = activity_totals(db, effective)

    segment_rows = {row["segment"]: row for row in rfm_data["segments"]}
    recommendations: List[Dict] = []

    def _segment_count(name: str) -> int:
        row = segment_rows.get(name)
        return int(row["customers"]) if row else 0

    champions = segment_rows.get("Champions")
    if champions and champions["customers"] > 0:
        recommendations.append(
            {
                "id": "reward_champions",
                "target_segment": "Champions",
                "behaviour": "Recent, frequent and high-spending customers.",
                "metric": {
                    "label": "Champions",
                    "value": champions["customers"],
                    "unit": "customers",
                    "secondary_label": "Revenue share",
                    "secondary_value": champions["share_of_revenue_pct"],
                },
                "action": "Reward with early access or loyalty perks rather than deeper discounts.",
                "objective": "Protect the highest-value cohort from competitor offers and sustain repeat orders.",
                "priority": "high",
                "tone": "positive",
            }
        )

    cannot_lose = segment_rows.get("Cannot Lose Them")
    if cannot_lose and cannot_lose["customers"] > 0:
        recommendations.append(
            {
                "id": "win_back_cannot_lose",
                "target_segment": "Cannot Lose Them",
                "behaviour": "Historically frequent, high-value customers who have gone quiet.",
                "metric": {
                    "label": "Customers at risk of loss",
                    "value": cannot_lose["customers"],
                    "unit": "customers",
                    "secondary_label": "Revenue at stake",
                    "secondary_value": cannot_lose["revenue"],
                },
                "action": "Send a personal win-back offer with a short expiry.",
                "objective": "Recover high-value customers before their habits move to a competitor.",
                "priority": "high",
                "tone": "warning",
            }
        )

    at_risk = segment_rows.get("At Risk")
    if at_risk and at_risk["customers"] > 0:
        recommendations.append(
            {
                "id": "reengage_at_risk",
                "target_segment": "At Risk",
                "behaviour": "Repeated buyers whose most recent order is no longer recent.",
                "metric": {
                    "label": "At Risk customers",
                    "value": at_risk["customers"],
                    "unit": "customers",
                    "secondary_label": "Average days since last order",
                    "secondary_value": at_risk["avg_recency_days"],
                },
                "action": "Run a re-engagement campaign on the categories these customers bought most.",
                "objective": "Interrupt the lapse before the customer becomes unreachable.",
                "priority": "high",
                "tone": "warning",
            }
        )

    new_customers = segment_rows.get("New Customers")
    if new_customers and new_customers["customers"] > 0:
        first_order_share = safe_pct(
            new_customers["repeat_customers"], new_customers["customers"]
        )
        recommendations.append(
            {
                "id": "second_purchase",
                "target_segment": "New Customers",
                "behaviour": "One completed order and a recent first purchase.",
                "metric": {
                    "label": "New customers",
                    "value": new_customers["customers"],
                    "unit": "customers",
                    "secondary_label": "Already repeat within window",
                    "secondary_value": round(first_order_share, 2)
                    if first_order_share is not None
                    else None,
                },
                "action": "Trigger a second-order incentive within the first repeat window.",
                "objective": "Convert a first purchase into a repeat habit, which drives repeat revenue.",
                "priority": "medium",
                "tone": "neutral",
            }
        )

    promising = segment_rows.get("Promising Customers")
    potential = segment_rows.get("Potential Loyalists")
    for row, key, label in (
        (promising, "nurture_promising", "Promising Customers"),
        (potential, "develop_potential", "Potential Loyalists"),
    ):
        if row and row["customers"] > 0:
            recommendations.append(
                {
                    "id": key,
                    "target_segment": label,
                    "behaviour": "Recent buyers with only a small number of orders so far.",
                    "metric": {
                        "label": label,
                        "value": row["customers"],
                        "unit": "customers",
                        "secondary_label": "Average orders per customer",
                        "secondary_value": row["avg_orders_per_customer"],
                    },
                    "action": "Offer a relevant category promotion to encourage the next order.",
                    "objective": "Move customers from occasional to habitual purchasing.",
                    "priority": "medium",
                    "tone": "neutral",
                }
            )

    high_risk = next(
        (band for band in risk_data["bands"] if band["risk_level"] == "High"), None
    )
    if high_risk and high_risk["customers"] > 0:
        recommendations.append(
            {
                "id": "address_high_risk",
                "target_segment": "High inactivity risk",
                "behaviour": "No completed order inside the high-risk inactivity threshold.",
                "metric": {
                    "label": "High-risk customers",
                    "value": high_risk["customers"],
                    "unit": "customers",
                    "secondary_label": "Share of scored customers",
                    "secondary_value": high_risk["share_of_customers_pct"],
                },
                "action": "Prioritise a win-back list segmented by past category before discounting.",
                "objective": "Recover lapsed revenue without discounting customers who still order.",
                "priority": "medium",
                "tone": "warning",
            }
        )

    loyalty = segment_rows.get("Loyal Customers")
    if loyalty and loyalty["customers"] > 0:
        recommendations.append(
            {
                "id": "avoid_discount_loyal",
                "target_segment": "Loyal Customers",
                "behaviour": "Frequent buyers who are still active.",
                "metric": {
                    "label": "Loyal Customers",
                    "value": loyalty["customers"],
                    "unit": "customers",
                    "secondary_label": "Revenue share",
                    "secondary_value": loyalty["share_of_revenue_pct"],
                },
                "action": "Avoid blanket discounting; use recognition or bundle upgrades instead.",
                "objective": "Protect margin on customers who already purchase regularly.",
                "priority": "low",
                "tone": "neutral",
            }
        )

    lost = segment_rows.get("Lost Customers")
    if lost and lost["customers"] > 0:
        recommendations.append(
            {
                "id": "low_cost_reactivation",
                "target_segment": "Lost Customers",
                "behaviour": "Low frequency and no recent order.",
                "metric": {
                    "label": "Lost Customers",
                    "value": lost["customers"],
                    "unit": "customers",
                    "secondary_label": "Average days since last order",
                    "secondary_value": lost["avg_recency_days"],
                },
                "action": "Include them only in low-cost reactivation channels, not paid targeting.",
                "objective": "Limit spend on a cohort with weak recent purchase intent.",
                "priority": "low",
                "tone": "neutral",
            }
        )

    return {
        "period": rfm_data["period"],
        "recommendations": recommendations,
        "context": {
            "cohort_size": rfm_data["cohort_size"],
            "segments": len(rfm_data["segments"]),
            "repeat_purchase_rate_pct": activity["repeat_purchase_rate_pct"],
            "average_historical_clv": clv_data["average_historical_clv"],
            "high_risk_customers": high_risk["customers"] if high_risk else 0,
        },
        "note": (
            "Recommendations are generated from the current segment sizes and observed "
            "metrics. No revenue uplift is estimated, because the data contains no experiment "
            "or control group to measure one."
        ),
    }


# ----------------------------------------------------------- summary extension


def summary_extras(db: Session, filters: Filters) -> Dict:
    """The Part 6 KPI block, merged additively into /customers/summary.

    The Part 3 keys on that endpoint are unchanged; this function only supplies
    the additional registered/returning/at-risk/CLV figures.
    """
    from app.analytics.rfm import lifetime_totals, window_totals

    effective = _resolved(db, filters)
    start = effective.start_date

    registered_stmt = select(func.count(Customer.id))
    if filters.city_id is not None:
        registered_stmt = registered_stmt.where(Customer.city_id == filters.city_id)
    if filters.segment is not None:
        registered_stmt = registered_stmt.where(Customer.segment == filters.segment)
    total_registered = int(db.execute(registered_stmt).scalar() or 0)

    window = window_totals(db, effective)
    lifetime = lifetime_totals(db, effective)

    # New vs returning partitions the active cohort, so the two figures always
    # add up to the active count:
    #   New        = exactly one completed order in the window (first-time buyer
    #                who has not come back yet)
    #   Returning  = two or more completed orders in the window
    active = len(window)
    returning = sum(1 for item in window.values() if item["orders"] >= 2)
    one_time = active - returning

    # Also report the stricter cohort split: customers whose first ever order
    # falls inside the window, versus those who had bought before it started.
    first_order_in_window = 0
    ordering_before_window = 0
    for customer_id in window:
        first_order = lifetime.get(customer_id, {}).get("first_order_date_all_time")
        if first_order and first_order < start.isoformat():
            ordering_before_window += 1
        else:
            first_order_in_window += 1

    risk_rows = risk_assessments(db, effective)
    at_risk = sum(1 for row in risk_rows if row["risk_level"] == "High")
    medium_risk = sum(1 for row in risk_rows if row["risk_level"] == "Medium")

    values = [item["lifetime_revenue"] for item in lifetime.values()]
    average_clv = round(sum(values) / len(values), 2) if values else None

    return {
        "total_registered_customers": total_registered,
        "active_customers": active,
        "returning_customers": returning,
        "returning_customer_pct": round(returning / active * 100, 2) if active else None,
        "new_customers_first_order": one_time,
        "new_to_brand_customers": first_order_in_window,
        "ordered_before_window_customers": ordering_before_window,
        "window_covers_full_history": ordering_before_window == 0,
        "customers_without_orders": total_registered - active
        if total_registered >= active
        else 0,
        "at_risk_customers": at_risk,
        "medium_risk_customers": medium_risk,
        "average_clv_estimate": average_clv,
        "at_risk_share_pct": round(at_risk / active * 100, 2) if active else None,
        "kpi_definitions": {
            "total_registered_customers": "every customer row matching the active city filter",
            "active_customers": "at least one completed, non-returned order inside the window",
            "new_customers_first_order": "exactly one completed order in the window (first-time buyer, not yet repeat)",
            "returning_customers": "two or more completed orders in the window; new + returning = active customers",
            "new_to_brand_customers": "first recorded completed order falls inside the window",
            "ordered_before_window_customers": "active in the window and first recorded order predates it",
            "repeat_purchase_rate_pct": "customers with 2+ completed orders in the window / active customers",
            "retention_rate_pct": "customers active in both the current window and its baseline "
            "(the equal-length window before it, or the first half of the period when the "
            "dataset has no earlier window) / customers active in that baseline",
            "average_clv_estimate": "mean observed revenue per customer across all recorded completed orders",
            "at_risk_customers": "customers meeting the High inactivity-risk rule from /customers/churn-risk",
        },
    }


# ------------------------------------------------------------ directory + profile


def list_customers(
    db: Session,
    filters: Filters,
    pagination: Pagination,
    search: Optional[str] = None,
    segment: Optional[str] = None,
    sort: str = "revenue",
) -> Dict:
    """Directory rows enriched with the computed RFM segment and risk band."""
    effective = _resolved(db, filters)
    records = {record["customer_id"]: record for record in build_rfm_cohort(db, effective)}
    risk_records = {
        record["customer_id"]: record for record in risk_assessments(db, effective)
    }

    stmt = (
        select(
            Customer.customer_id,
            Customer.name,
            Customer.email,
            Customer.signup_date,
            Customer.segment.label("stored_segment"),
            Customer.lifetime_value.label("stored_ltv"),
            City.name.label("city"),
            Customer.city_id,
        )
        .join(City, City.id == Customer.city_id)
    )

    if filters.city_id is not None:
        stmt = stmt.where(Customer.city_id == filters.city_id)
    if filters.segment is not None:
        stmt = stmt.where(Customer.segment == filters.segment)
    if search and search.strip():
        needle = "%{}%".format(search.strip().lower())
        stmt = stmt.where(
            func.lower(Customer.name).like(needle)
            | func.lower(Customer.email).like(needle)
            | func.lower(Customer.customer_id).like(needle)
        )

    rows = db.execute(stmt).all()
    customers: List[Dict] = []
    for row in rows:
        customer_id = str(row.customer_id)
        record = records.get(customer_id)
        if segment and (record is None or record["segment"] != segment):
            continue
        entry = {
            "customer_id": customer_id,
            "name": row.name,
            "email": row.email,
            "city": row.city,
            "city_id": int(row.city_id),
            "signup_date": str(row.signup_date)[:10],
            "stored_segment": row.stored_segment,
            "lifetime_value_stored": round(float(row.stored_ltv), 2)
            if row.stored_ltv
            else None,
            "orders": record["orders"] if record else 0,
            "revenue": record["revenue"] if record else 0.0,
            "avg_order_value": record["avg_order_value"] if record else None,
            "last_order_date": record["last_order_date"] if record else None,
            "recency_days": record["recency_days"] if record else None,
            "rfm_segment": record["segment"] if record else None,
            "rfm_code": record["rfm_code"] if record else None,
            "rfm_score": record["rfm_score"] if record else None,
            "is_active": record is not None,
            "risk_level": risk_records[customer_id]["risk_level"]
            if customer_id in risk_records
            else None,
        }
        customers.append(entry)

    sorters = {
        "revenue": lambda item: (-item["revenue"], item["customer_id"]),
        "orders": lambda item: (-item["orders"], item["customer_id"]),
        "recency": lambda item: (
            item["recency_days"] if item["recency_days"] is not None else 10**6,
            item["customer_id"],
        ),
        "name": lambda item: (item["name"] or "", item["customer_id"]),
        "signup": lambda item: (item["signup_date"], item["customer_id"]),
        "rfm_score": lambda item: (-(item["rfm_score"] or 0), item["customer_id"]),
    }
    customers.sort(key=sorters.get(sort, sorters["revenue"]))

    total = len(customers)
    start = pagination.offset
    page_rows = customers[start : start + pagination.limit]

    return {
        "period": {
            "start": effective.start_date.isoformat(),
            "end": effective.end_date.isoformat(),
        },
        "customers": page_rows,
        "pagination": {
            "page": pagination.page,
            "limit": pagination.limit,
            "total": total,
            "pages": (total + pagination.limit - 1) // pagination.limit
            if pagination.limit
            else 0,
        },
        "sort": sort,
        "note": (
            "rfm_segment and risk_level are computed for the selected window. Customers with no "
            "completed order in the window appear with zero orders and no segment."
        ),
    }


def profile(db: Session, customer_id: str, filters: Filters) -> Dict:
    effective = _resolved(db, filters)
    record = next(
        (
            item
            for item in build_rfm_cohort(db, effective)
            if item["customer_id"] == customer_id
        ),
        None,
    )

    row = db.execute(
        select(
            Customer.customer_id,
            Customer.name,
            Customer.email,
            Customer.signup_date,
            Customer.segment.label("stored_segment"),
            Customer.churn_risk.label("stored_churn_risk"),
            Customer.lifetime_value.label("stored_ltv"),
            City.name.label("city"),
            City.city_id.label("city_code"),
            Customer.city_id,
        )
        .join(City, City.id == Customer.city_id)
        .where(Customer.customer_id == customer_id)
    ).first()
    if row is None:
        return {}

    scope = scope_subquery(effective.without_dates())
    history_rows = db.execute(
        select(
            scope.c.order_id,
            scope.c.order_day,
            scope.c.order_value,
            scope.c.month,
        )
        .select_from(scope)
        .where(scope.c.customer_id == customer_id)
        .order_by(scope.c.order_day.desc())
    ).all()

    history = [
        {
            "order_id": str(order_id),
            "order_date": str(order_day),
            "order_value": round(float(order_value or 0.0), 2),
            "month": str(month),
        }
        for order_id, order_day, order_value, month in history_rows
    ]

    lifetime_revenue = sum(item["order_value"] for item in history)
    notes = _list_notes(db, customer_id)
    tags = _list_tags(db, customer_id)
    risk_record = next(
        (
            item
            for item in risk_assessments(db, effective)
            if item["customer_id"] == customer_id
        ),
        None,
    )

    return {
        "customer_id": str(row.customer_id),
        "name": row.name,
        "email": row.email,
        "city": row.city,
        "city_id": int(row.city_id),
        "signup_date": str(row.signup_date)[:10],
        "stored_segment": row.stored_segment,
        "stored_churn_risk": row.stored_churn_risk,
        "lifetime_value_stored": round(float(row.stored_ltv), 2) if row.stored_ltv else None,
        "window": {
            "start": effective.start_date.isoformat(),
            "end": effective.end_date.isoformat(),
            "orders": record["orders"] if record else 0,
            "revenue": record["revenue"] if record else 0.0,
            "recency_days": record["recency_days"] if record else None,
            "rfm_segment": record["segment"] if record else None,
            "rfm_code": record["rfm_code"] if record else None,
            "r_score": record["r_score"] if record else None,
            "f_score": record["f_score"] if record else None,
            "m_score": record["m_score"] if record else None,
        },
        "lifetime": {
            "orders": len(history),
            "revenue": round(lifetime_revenue, 2),
            "avg_order_value": round(lifetime_revenue / len(history), 2)
            if history
            else None,
            "first_order_date": history[-1]["order_date"] if history else None,
            "last_order_date": history[0]["order_date"] if history else None,
        },
        "risk": {
            "level": risk_record["risk_level"] if risk_record else None,
            "reasons": risk_record["reasons"] if risk_record else [],
        },
        "purchase_history": history[:50],
        "purchase_history_truncated": len(history) > 50,
        "notes": notes,
        "tags": tags,
        "note": "All figures are from the synthetic demo dataset. No real customer data is exposed.",
    }


# --------------------------------------------------------------- profile editing

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _serialize_note(row: CustomerNote) -> Dict:
    return {
        "id": int(row.id),
        "author": row.author,
        "note": row.note,
        "created_at": row.created_at,
    }


def _serialize_tag(row: CustomerTag) -> Dict:
    return {
        "id": int(row.id),
        "tag": row.tag,
        "created_at": row.created_at,
    }


def _list_notes(db: Session, customer_id: str) -> List[Dict]:
    rows = db.execute(
        select(CustomerNote)
        .where(CustomerNote.customer_id == customer_id)
        .order_by(CustomerNote.created_at.desc(), CustomerNote.id.desc())
    ).scalars().all()
    return [_serialize_note(row) for row in rows]


def _list_tags(db: Session, customer_id: str) -> List[Dict]:
    rows = db.execute(
        select(CustomerTag)
        .where(CustomerTag.customer_id == customer_id)
        .order_by(CustomerTag.tag.asc())
    ).scalars().all()
    return [_serialize_tag(row) for row in rows]


def _ensure_customer(db: Session, customer_id: str) -> Customer:
    customer = db.execute(
        select(Customer).where(Customer.customer_id == customer_id)
    ).scalars().first()
    if customer is None:
        raise NotFoundError(f"Unknown customer_id '{customer_id}'.", details={"field": "customer_id"})
    return customer


def update_customer_profile(
    db: Session,
    customer_id: str,
    *,
    name: str,
    email: str,
    city_id: int,
) -> Customer:
    """Update only contact/profile fields; RFM and analytics columns are untouched."""
    customer = _ensure_customer(db, customer_id)

    clean_name = (name or "").strip()
    if not clean_name:
        raise InvalidParameterError(
            "Customer name is required.", code="invalid_name", status_code=422, details={"field": "name"}
        )
    if len(clean_name) > 120:
        raise InvalidParameterError(
            "Customer name must be at most 120 characters.",
            code="invalid_name",
            status_code=422,
            details={"field": "name"},
        )

    clean_email = (email or "").strip()
    if not clean_email:
        raise InvalidParameterError(
            "Email is required.", code="invalid_email", status_code=422, details={"field": "email"}
        )
    if len(clean_email) > 200 or not _EMAIL_RE.match(clean_email):
        raise InvalidParameterError(
            "Enter a valid email address.", code="invalid_email", status_code=422, details={"field": "email"}
        )
    duplicate = db.execute(
        select(Customer.customer_id).where(
            func.lower(Customer.email) == clean_email.lower(),
            Customer.customer_id != customer_id,
        )
    ).first()
    if duplicate is not None:
        raise InvalidParameterError(
            "This email is already used by another customer.",
            code="duplicate_email",
            status_code=422,
            details={"field": "email"},
        )

    city = db.get(City, int(city_id)) if city_id is not None else None
    if city is None:
        raise InvalidParameterError(
            "Select a valid city.", code="invalid_city", status_code=422, details={"field": "city_id"}
        )

    customer.name = clean_name
    customer.email = clean_email
    customer.city_id = int(city.id)
    db.commit()
    db.refresh(customer)
    return customer


def add_customer_note(db: Session, customer_id: str, author: Optional[str], note: str) -> Dict:
    _ensure_customer(db, customer_id)
    clean_author = (author or "Analyst").strip() or "Analyst"
    clean_note = (note or "").strip()
    if not clean_note:
        raise InvalidParameterError(
            "Note text is required.", code="invalid_note", status_code=422, details={"field": "note"}
        )
    if len(clean_note) > 1000:
        raise InvalidParameterError(
            "Note must be at most 1000 characters.",
            code="invalid_note",
            status_code=422,
            details={"field": "note"},
        )
    if len(clean_author) > 80:
        raise InvalidParameterError(
            "Author must be at most 80 characters.",
            code="invalid_author",
            status_code=422,
            details={"field": "author"},
        )
    row = CustomerNote(
        customer_id=customer_id,
        author=clean_author,
        note=clean_note,
        created_at=datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"note": _serialize_note(row), "notes": _list_notes(db, customer_id)}


def delete_customer_note(db: Session, customer_id: str, note_id: int) -> Dict:
    _ensure_customer(db, customer_id)
    row = db.execute(
        select(CustomerNote).where(
            CustomerNote.id == note_id, CustomerNote.customer_id == customer_id
        )
    ).scalars().first()
    if row is None:
        raise NotFoundError(
            f"Note {note_id} was not found for customer '{customer_id}'.",
            details={"field": "note_id"},
        )
    db.delete(row)
    db.commit()
    return {"deleted_id": note_id, "notes": _list_notes(db, customer_id)}


def add_customer_tag(db: Session, customer_id: str, tag: str) -> Dict:
    _ensure_customer(db, customer_id)
    clean_tag = (tag or "").strip()
    if not clean_tag:
        raise InvalidParameterError(
            "Tag is required.", code="invalid_tag", status_code=422, details={"field": "tag"}
        )
    if len(clean_tag) > 40:
        raise InvalidParameterError(
            "Tag must be at most 40 characters.",
            code="invalid_tag",
            status_code=422,
            details={"field": "tag"},
        )
    duplicate = db.execute(
        select(CustomerTag.id).where(
            CustomerTag.customer_id == customer_id,
            func.lower(CustomerTag.tag) == clean_tag.lower(),
        )
    ).first()
    if duplicate is not None:
        raise InvalidParameterError(
            "This tag is already on the customer.",
            code="duplicate_tag",
            status_code=422,
            details={"field": "tag"},
        )
    row = CustomerTag(
        customer_id=customer_id,
        tag=clean_tag,
        created_at=datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"tag": _serialize_tag(row), "tags": _list_tags(db, customer_id)}


def delete_customer_tag(db: Session, customer_id: str, tag_id: int) -> Dict:
    _ensure_customer(db, customer_id)
    row = db.execute(
        select(CustomerTag).where(
            CustomerTag.id == tag_id, CustomerTag.customer_id == customer_id
        )
    ).scalars().first()
    if row is None:
        raise NotFoundError(
            f"Tag {tag_id} was not found for customer '{customer_id}'.",
            details={"field": "tag_id"},
        )
    db.delete(row)
    db.commit()
    return {"deleted_id": tag_id, "tags": _list_tags(db, customer_id)}
