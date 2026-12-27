"""
Revenue analytics (Part 3 summary and Part 5 advanced endpoints).

Definitions are shared with the rest of the API (``app.services.scope``):

* Revenue = ``SUM(orders.order_value)`` for completed, non-returned orders.
  ``order_value`` is the post-discount amount charged, so joining items,
  payments or deliveries can never duplicate revenue.
* Gross sales = net revenue + discounts recorded for the same scoped orders.
* Returned orders are excluded from net revenue; their count and value are
  reported separately for transparency.
* Category figures are item-level (``order_item.line_value``) and are labelled
  accordingly; they are never added to order-level revenue.
"""

import csv
import io
from datetime import date
from typing import Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics import revenue_advanced
from app.analytics.financials import snapshot
from app.analytics.metrics import percent_change, safe_pct
from app.analytics.queries import category_totals, city_totals, revenue_series
from app.database.sa_models import Order
from app.services.filters import Filters
from app.services.scope import (
    category_order_ids,
    data_range,
    discount_spend_from_scope,
    comparison_filters,
    previous_period_filters,
    scope_subquery,
    totals_from_scope,
)
from app.utils.sql_compat import sql_date


def summary(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    scope = scope_subquery(effective)
    totals = totals_from_scope(db, scope)
    financials = snapshot(db, effective)

    discounted_row = db.execute(
        select(
            func.count(scope.c.order_id),
            func.coalesce(func.sum(scope.c.order_value), 0.0),
        )
        .select_from(scope)
        .where(scope.c.discount_id.isnot(None))
    ).one()
    discounted_orders = int(discounted_row[0] or 0)
    discounted_revenue = float(discounted_row[1] or 0.0)
    discounts = discount_spend_from_scope(db, scope)

    measured_filters, previous_filters, comparison_basis = comparison_filters(db, effective)
    previous_start = previous_filters.start_date or start
    previous_end = previous_filters.end_date or end
    previous_totals = totals_from_scope(db, scope_subquery(previous_filters))
    previous_cities = _active_cities(db, previous_filters)
    active_cities = _active_cities(db, effective)

    month_points = revenue_series(db, effective, "month")
    best_month = (
        max(month_points, key=lambda point: point["revenue"])
        if month_points and any(point["revenue"] > 0 for point in month_points)
        else None
    )

    category_rows = category_totals(db, effective)
    best_category = category_rows[0] if category_rows else None

    growth = percent_change(
        totals_from_scope(db, scope_subquery(measured_filters)).revenue,
        previous_totals.revenue,
    )

    halves = comparison_basis == "window_halves"
    growth_definition = (
        "(second-half revenue - first-half revenue) / first-half revenue * 100 — the dataset "
        "has no window before this one, so the two halves of the period are compared"
        if halves
        else "(current window revenue - equal-length window before it) / that window's "
        "revenue * 100"
    )

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "total_revenue": round(totals.revenue, 2),
        "total_orders": totals.orders,
        "total_completed_orders": totals.orders,
        "avg_order_value": round(totals.avg_order_value, 2)
        if totals.avg_order_value is not None
        else None,
        "unique_customers": totals.customers,
        "active_cities": active_cities,
        "revenue_per_customer": _ratio(totals.revenue, totals.customers),
        "revenue_per_city": _ratio(totals.revenue, active_cities),
        "highest_revenue_month": {
            "month": best_month["period"],
            "revenue": best_month["revenue"],
        }
        if best_month
        else None,
        "highest_revenue_category": {
            "category": best_category["category"],
            "revenue": best_category["revenue"],
            "basis": "item-level",
        }
        if best_category
        else None,
        "revenue_growth_pct": round(growth, 2) if growth is not None else None,
        "comparison_basis": comparison_basis,
        "comparison_note": (
            "The dataset has no window before this one, so growth compares the second half "
            "of the period with the first half."
            if comparison_basis == "window_halves"
            else "Growth compares the selected window with the equal-length window before it."
        ),
        "previous_period": {
            "label": (
                "First half of the selected period"
                if halves
                else "Equal-length window before the selected period"
            ),
            "basis": comparison_basis,
            "start": previous_start.isoformat(),
            "end": previous_end.isoformat(),
            "revenue": round(previous_totals.revenue, 2),
            "orders": previous_totals.orders,
            "avg_order_value": round(previous_totals.avg_order_value, 2)
            if previous_totals.avg_order_value is not None
            else None,
            "unique_customers": previous_totals.customers,
            "active_cities": previous_cities,
            "revenue_per_customer": _ratio(
                previous_totals.revenue, previous_totals.customers
            ),
                        "revenue_per_city": _ratio(
                previous_totals.revenue, previous_cities
            ),
            "low_base": previous_totals.orders < 10,
        },
        "discounted_orders": discounted_orders,
        "discounted_order_share_pct": round(
            safe_pct(discounted_orders, totals.orders) or 0.0, 2
        )
        if totals.orders
        else None,
        "discounted_revenue": round(discounted_revenue, 2),
        "discount_spend": round(discounts, 2),
        "revenue_basis": {
            "gross_sales": round(totals.revenue + discounts, 2),
            "discounts": round(discounts, 2),
            "net_revenue": round(totals.revenue, 2),
            "excluded_returns": _returned_orders(db, effective),
            "definition": "Gross sales = net revenue + recorded discount amounts. Net revenue "
            "excludes returned orders entirely; their value is shown as excluded, not netted.",
        },
        "gross_profit": financials["gross_profit"],
        "gross_margin_pct": financials["gross_margin_pct"],
        "order_basis": (
            "completed, non-returned orders; order_value is post-discount"
            if filters.order_status == "completed"
            else f"{filters.order_status} orders, non-returned; order_value is post-discount"
        ),
        "definitions": {
            "total_revenue": "SUM(orders.order_value) for completed, non-returned orders",
            "avg_order_value": "total revenue / completed orders",
            "revenue_growth_pct": growth_definition,
            "revenue_per_customer": "total revenue / distinct customers with a completed order",
            "revenue_per_city": "total revenue / distinct cities with a completed order",
        },
    }


def weekly(db: Session, filters: Filters) -> Dict:
    return revenue_advanced.weekly(db, filters)


def monthly(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    series = revenue_advanced_fill(revenue_series(db, effective, "month"), start, end)
    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "months": series,
        "totals": _totals(series),
    }


def daily(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    from app.analytics.queries import fill_periods

    series = fill_periods(revenue_series(db, effective, "day"), start, end, "day")
    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "days": series,
        "totals": _totals(series),
    }


def growth(db: Session, filters: Filters) -> Dict:
    return revenue_advanced.growth(db, filters)


def by_weekday(db: Session, filters: Filters) -> Dict:
    return revenue_advanced.by_weekday(db, filters)


def by_hour(db: Session, filters: Filters) -> Dict:
    return revenue_advanced.by_hour(db, filters)


def by_city(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    rows = city_totals(db, effective)

    previous_filters, previous_start, previous_end = previous_period_filters(db, effective)
    previous_rows = {
        row["city_id"]: row for row in city_totals(db, previous_filters)
    }

    for index, row in enumerate(rows, start=1):
        previous = previous_rows.get(row["city_id"])
        previous_revenue = float(previous["revenue"]) if previous else None
        change = (
            percent_change(row["revenue"], previous_revenue)
            if previous_revenue is not None and previous_revenue > 0
            else None
        )
        row["rank"] = index
        row["previous_revenue"] = (
            round(previous_revenue, 2) if previous_revenue is not None else None
        )
        row["revenue_growth_pct"] = round(change, 2) if change is not None else None

    highest = rows[0] if rows else None
    lowest = rows[-1] if rows else None
    growing = [row for row in rows if row["revenue_growth_pct"] is not None]
    fastest = (
        max(growing, key=lambda row: row["revenue_growth_pct"]) if growing else None
    )

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "cities": rows,
        "previous_period": {
            "start": previous_start.isoformat(),
            "end": previous_end.isoformat(),
        },
        "highlights": {
            "highest_revenue_city": _city_brief(highest),
            "lowest_revenue_city": _city_brief(lowest),
            "fastest_growing_city": _city_growth_brief(fastest),
        },
        "note": "Revenue is order-level (orders.order_value); shares sum to 100% of the filtered "
        "total. Growth compares the equal-length previous window and is null when that window "
        "has no revenue for the city.",
    }


def by_category(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    rows = category_totals(db, effective)

    previous_filters, previous_start, previous_end = previous_period_filters(db, effective)
    previous_rows = {
        row["category"]: row for row in category_totals(db, previous_filters)
    }
    previous_total = sum(row["revenue"] for row in previous_rows.values())

    for row in rows:
        previous = previous_rows.get(row["category"])
        previous_revenue = float(previous["revenue"]) if previous else None
        previous_share = (
            round(safe_pct(previous_revenue, previous_total), 2)
            if previous_revenue is not None and previous_total
            else None
        )
        current_share = row["share_of_revenue_pct"]
        row["avg_selling_value"] = (
            round(row["revenue"] / row["units"], 2) if row["units"] else None
        )
        row["previous_revenue"] = (
            round(previous_revenue, 2) if previous_revenue is not None else None
        )
        row["previous_share_of_revenue_pct"] = previous_share
        row["share_change_pct_points"] = (
            round(current_share - previous_share, 2)
            if current_share is not None and previous_share is not None
            else None
        )

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "categories": rows,
        "previous_period": {
            "start": previous_start.isoformat(),
            "end": previous_end.isoformat(),
        },
        "totals": {
            "revenue": round(sum(row["revenue"] for row in rows), 2),
            "units": sum(row["units"] for row in rows),
            "orders": sum(row["orders"] for row in rows),
        },
        "note": "Category revenue is item-level (order_item.line_value) and may differ from "
        "order-level revenue because order_value is the post-discount amount actually charged.",
    }


def category_trend(db: Session, filters: Filters) -> Dict:
    return revenue_advanced.category_trend(db, filters)


def insights(db: Session, filters: Filters) -> Dict:
    summary_data = summary(db, filters)
    city_data = by_city(db, filters)
    category_data = by_category(db, filters)
    weekday_data = by_weekday(db, filters)
    growth_data = growth(db, filters)

    insights: List[Dict] = []
    previous = summary_data["previous_period"]
    revenue_growth = summary_data["revenue_growth_pct"]
    halves = summary_data["comparison_basis"] == "window_halves"
    baseline_label = (
        "the first half of the period (the dataset has no earlier window)"
        if halves
        else "the previous equal-length window"
    )
    # With a halves comparison the order count on the card is the whole period,
    # so a volume delta against the first half would not be like for like.
    orders_growth = (
        None if halves else percent_change(summary_data["total_orders"], previous["orders"])
    )

    if revenue_growth is not None:
        stable_volume = orders_growth is not None and abs(orders_growth) < 2
        direction = "grew" if revenue_growth >= 0 else "declined"
        if stable_volume:
            title = "Revenue moved while order volume stayed broadly stable"
        elif orders_growth is not None and orders_growth > 2:
            title = "Revenue growth is backed by higher order volume"
        elif orders_growth is not None and orders_growth < -2:
            title = "Revenue held up despite fewer orders"
        elif halves:
            title = "Revenue changed between the two halves of the period"
        else:
            title = "Revenue changed versus the previous period"

        observation = "Revenue {} {:.2f}% versus {}.".format(
            direction, abs(revenue_growth), baseline_label
        )
        if orders_growth is not None:
            observation += " Completed orders changed {:+.2f}%.".format(orders_growth)
        elif not halves:
            observation += " The previous window had no orders to compare."

        insights.append(
            {
                "id": "revenue_vs_orders",
                "title": title,
                "observation": observation,
                "metric": {
                    "label": (
                        "Revenue growth vs first half"
                        if halves
                        else "Revenue growth vs previous period"
                    ),
                    "value": revenue_growth,
                    "unit": "percent",
                    "secondary_label": "Order growth",
                    "secondary_value": round(orders_growth, 2)
                    if orders_growth is not None
                    else None,
                },
                "interpretation": (
                    "Revenue changed faster than order volume, so average order value and "
                    "product mix are contributing to the result."
                    if orders_growth is not None
                    and abs(revenue_growth - orders_growth) > 1
                    else "Revenue and order volume moved together, so volume is the main driver."
                ),
                "action": (
                    "Protect the current AOV and focus on repeat orders if volume is flat."
                    if stable_volume
                    else "Review the mix of high-value categories before scaling acquisition spend."
                ),
                "tone": "positive" if revenue_growth >= 0 else "negative",
                "priority": "high",
            }
        )

    previous_aov = previous["avg_order_value"]
    if summary_data["avg_order_value"] is not None and previous_aov:
        aov_change = percent_change(summary_data["avg_order_value"], previous_aov)
        if aov_change is not None and abs(aov_change) >= 1:
            insights.append(
                {
                    "id": "aov_change",
                    "title": "Average order value is {}".format(
                        "declining" if aov_change < 0 else "improving"
                    ),
                    "observation": "AOV moved {:+.2f}% versus the previous period.".format(
                        aov_change
                    ),
                    "metric": {
                        "label": "Average order value",
                        "value": summary_data["avg_order_value"],
                        "unit": "currency",
                        "secondary_label": "Previous period AOV",
                        "secondary_value": previous_aov,
                    },
                    "interpretation": (
                        "Customers are spending less per order, which can offset order growth."
                        if aov_change < 0
                        else "Customers are spending more per order, supporting revenue without extra volume."
                    ),
                    "action": (
                        "Review discount depth and bundle low-value items."
                        if aov_change < 0
                        else "Promote the bundles and categories driving the higher basket."
                    ),
                    "tone": "negative" if aov_change < 0 else "positive",
                    "priority": "high" if aov_change < -3 else "medium",
                }
            )

    top_city = city_data["cities"][0] if city_data["cities"] else None
    if top_city and top_city["share_of_revenue_pct"] is not None:
        concentrated = top_city["share_of_revenue_pct"] >= 20
        insights.append(
            {
                "id": "city_concentration",
                "title": (
                    "{} contributes a large share of revenue".format(top_city["city"])
                    if concentrated
                    else "{} leads a relatively even city mix".format(top_city["city"])
                ),
                "observation": "{} accounts for {:.2f}% of revenue across {} cities in this window.".format(
                    top_city["city"],
                    top_city["share_of_revenue_pct"],
                    len(city_data["cities"]),
                ),
                "metric": {
                    "label": "City revenue share",
                    "value": top_city["share_of_revenue_pct"],
                    "unit": "percent",
                    "secondary_label": "City revenue",
                    "secondary_value": top_city["revenue"],
                },
                "interpretation": (
                    "Revenue is concentrated, so a local disruption would have an outsized impact."
                    if concentrated
                    else "No single city dominates revenue, so performance is not dependent on one market."
                ),
                "action": (
                    "Protect service levels in {} and develop a second city to reduce concentration risk.".format(
                        top_city["city"]
                    )
                    if concentrated
                    else "Compare lower-ranked cities for growth potential before shifting budget."
                ),
                "tone": "warning" if concentrated else "neutral",
                "priority": "high" if concentrated else "medium",
            }
        )

    fastest = city_data["highlights"]["fastest_growing_city"]
    if fastest and fastest.get("revenue_growth_pct") is not None:
        insights.append(
            {
                "id": "fastest_city",
                "title": "{} is the fastest-growing city".format(fastest["city"]),
                "observation": "{} grew {:.2f}% versus the previous period.".format(
                    fastest["city"], fastest["revenue_growth_pct"]
                ),
                "metric": {
                    "label": "Fastest city growth",
                    "value": fastest["revenue_growth_pct"],
                    "unit": "percent",
                    "secondary_label": "City revenue",
                    "secondary_value": fastest["revenue"],
                },
                "interpretation": "Growth is not uniform across cities, which changes where expansion and marketing spend have the best return.",
                "action": "Compare {}'s category mix and delivery costs before shifting budget toward it.".format(
                    fastest["city"]
                ),
                "tone": "positive" if fastest["revenue_growth_pct"] >= 0 else "warning",
                "priority": "medium",
            }
        )

    share_movers = [
        row
        for row in category_data["categories"]
        if row["share_change_pct_points"] is not None
    ]
    if share_movers:
        loser = min(share_movers, key=lambda row: row["share_change_pct_points"])
        if loser["share_change_pct_points"] <= -0.2:
            insights.append(
                {
                    "id": "category_share_loss",
                    "title": "{} is losing revenue share".format(loser["category"]),
                    "observation": "{}'s share of item revenue fell {:.2f} percentage points versus the previous period.".format(
                        loser["category"], abs(loser["share_change_pct_points"])
                    ),
                    "metric": {
                        "label": "Category share change",
                        "value": loser["share_change_pct_points"],
                        "unit": "percentage_points",
                        "secondary_label": "Category revenue",
                        "secondary_value": loser["revenue"],
                    },
                    "interpretation": "The category is underperforming relative to the rest of the catalogue.",
                    "action": "Review pricing, availability and placement for {} before cutting support.".format(
                        loser["category"]
                    ),
                    "tone": "warning",
                    "priority": "medium",
                }
            )

    top_category = category_data["categories"][0] if category_data["categories"] else None
    if top_category:
        insights.append(
            {
                "id": "top_category",
                "title": "{} leads category revenue".format(top_category["category"]),
                "observation": "{} generates {:.2f}% of item revenue across {} units, with a {:.2f}% gross margin.".format(
                    top_category["category"],
                    top_category["share_of_revenue_pct"] or 0.0,
                    top_category["units"],
                    top_category["gross_margin_pct"] or 0.0,
                ),
                "metric": {
                    "label": "Category revenue share",
                    "value": top_category["share_of_revenue_pct"],
                    "unit": "percent",
                    "secondary_label": "Category item revenue",
                    "secondary_value": top_category["revenue"],
                },
                "interpretation": "The leading category drives a meaningful part of the menu's revenue and margin.",
                "action": "Protect availability and placement for {} while testing adjacent categories.".format(
                    top_category["category"]
                ),
                "tone": "positive",
                "priority": "medium",
            }
        )

    highest_month = summary_data["highest_revenue_month"]
    if highest_month:
        monthly_average = summary_data["total_revenue"] / max(
            len(growth_data["months"]), 1
        )
        insights.append(
            {
                "id": "peak_month",
                "title": "Peak month: {}".format(highest_month["month"]),
                "observation": "{} produced the highest monthly revenue in the window.".format(
                    highest_month["month"]
                ),
                "metric": {
                    "label": "Peak month revenue",
                    "value": highest_month["revenue"],
                    "unit": "currency",
                    "secondary_label": "Average month revenue",
                    "secondary_value": round(monthly_average, 2),
                },
                "interpretation": "The peak month shows what demand looks like when seasonality and campaigns align.",
                "action": "Check which categories and cities over-performed in {} and repeat those conditions.".format(
                    highest_month["month"]
                ),
                "tone": "neutral",
                "priority": "low",
            }
        )

    complete_months = [
        month for month in growth_data["months"] if not month["partial_month"]
    ]
    if len(complete_months) >= 4:
        latest = complete_months[-1]
        prior = complete_months[-4:-1]
        prior_aov = (
            sum(month["avg_order_value"] or 0.0 for month in prior) / len(prior)
            if prior
            else None
        )
        if latest["avg_order_value"] is not None and prior_aov:
            aov_change = percent_change(latest["avg_order_value"], prior_aov)
            if aov_change is not None:
                insights.append(
                    {
                        "id": "aov_trend",
                        "title": "Average order value {} in {}".format(
                            "improved" if aov_change >= 0 else "softened",
                            latest["month"],
                        ),
                        "observation": "AOV was {:.2f} in {}, {:+.2f}% against the prior three-month average.".format(
                            latest["avg_order_value"], latest["month"], aov_change
                        ),
                        "metric": {
                            "label": "Latest month AOV",
                            "value": latest["avg_order_value"],
                            "unit": "currency",
                            "secondary_label": "Prior 3-month average AOV",
                            "secondary_value": round(prior_aov, 2),
                        },
                        "interpretation": "AOV isolates basket value from order volume and shows whether customers are trading up or down.",
                        "action": (
                            "Promote the bundles behind the improvement."
                            if aov_change >= 0
                            else "Review discount depth and low-value basket composition."
                        ),
                        "tone": "positive" if aov_change >= 0 else "negative",
                        "priority": "medium",
                    }
                )

    weekend = weekday_data["weekend_vs_weekday"]
    weekend_difference = weekend["difference_pct"]
    if weekend_difference is not None:
        weekend_better = weekend_difference > 0
        if abs(weekend_difference) < 5:
            weekend_title = "Weekend and weekday sales are broadly in line"
        else:
            weekend_title = "Weekend sales {}".format(
                "outperform weekdays" if weekend_better else "trail weekdays"
            )
        insights.append(
            {
                "id": "weekend_effect",
                "title": weekend_title,
                "observation": "Weekend revenue per day is {:.2f}% {} the weekday average.".format(
                    abs(weekend_difference), "above" if weekend_better else "below"
                ),
                "metric": {
                    "label": "Weekend vs weekday revenue per day",
                    "value": weekend_difference,
                    "unit": "percent",
                    "secondary_label": "Weekend revenue per day",
                    "secondary_value": weekend["weekend"]["avg_revenue_per_day"],
                },
                "interpretation": "Demand is time-sensitive; staffing, promotions and delivery capacity should follow the weekly pattern.",
                "action": (
                    "Concentrate campaigns and rider capacity on weekends."
                    if weekend_better
                    else "Use weekday-specific offers to lift demand outside the weekend peak."
                ),
                "tone": "neutral",
                "priority": "low",
            }
        )

    return {
        "period": summary_data["period"],
        "insights": insights[:8],
        "note": "Every insight is generated from the current response values. Rules that cannot be "
        "evaluated (for example, no prior period to compare) are skipped rather than estimated.",
    }


def export_csv(db: Session, filters: Filters):
    summary_data = summary(db, filters)
    monthly_data = monthly(db, filters)
    city_data = by_city(db, filters)
    category_data = by_category(db, filters)
    weekday_data = by_weekday(db, filters)

    period = summary_data["period"]
    buffer = io.StringIO()
    writer = csv.writer(buffer)

    writer.writerow(["VentureX Revenue Analytics Report"])
    writer.writerow(["Period", period["start"], period["end"]])
    writer.writerow(["Revenue basis", "Completed, non-returned orders; order_value is post-discount"])
    writer.writerow([])

    writer.writerow(["KPI", "Value"])
    writer.writerow(["Total revenue (net)", summary_data["total_revenue"]])
    writer.writerow(["Total completed orders", summary_data["total_orders"]])
    writer.writerow(["Average order value", summary_data["avg_order_value"]])
    writer.writerow(["Revenue growth vs previous period (%)", summary_data["revenue_growth_pct"]])
    writer.writerow(["Revenue per customer", summary_data["revenue_per_customer"]])
    writer.writerow(["Revenue per city", summary_data["revenue_per_city"]])
    highest_month = summary_data["highest_revenue_month"]
    writer.writerow(
        [
            "Highest revenue month",
            highest_month["month"] if highest_month else "",
            highest_month["revenue"] if highest_month else "",
        ]
    )
    highest_category = summary_data["highest_revenue_category"]
    writer.writerow(
        [
            "Highest revenue category",
            highest_category["category"] if highest_category else "",
            highest_category["revenue"] if highest_category else "",
        ]
    )
    writer.writerow([])

    writer.writerow(["Month", "Revenue", "Orders", "Average order value"])
    for point in monthly_data["months"]:
        writer.writerow(
            [
                point["period"],
                point["revenue"],
                point["orders"],
                point["avg_order_value"],
            ]
        )
    writer.writerow([])

    writer.writerow(
        ["City", "Revenue", "Orders", "Average order value", "Revenue share (%)", "Growth (%)"]
    )
    for row in city_data["cities"]:
        writer.writerow(
            [
                row["city"],
                row["revenue"],
                row["orders"],
                row["avg_order_value"],
                row["share_of_revenue_pct"],
                row["revenue_growth_pct"],
            ]
        )
    writer.writerow([])

    writer.writerow(
        ["Category", "Item revenue", "Units", "Orders", "Revenue share (%)", "Average selling value"]
    )
    for row in category_data["categories"]:
        writer.writerow(
            [
                row["category"],
                row["revenue"],
                row["units"],
                row["orders"],
                row["share_of_revenue_pct"],
                row["avg_selling_value"],
            ]
        )
    writer.writerow([])

    writer.writerow(["Weekday", "Revenue", "Orders", "Revenue share (%)"])
    for row in weekday_data["weekdays"]:
        writer.writerow(
            [row["weekday"], row["revenue"], row["orders"], row["share_of_revenue_pct"]]
        )

    filename = "venturex-revenue-{}-to-{}.csv".format(period["start"], period["end"])
    return buffer.getvalue(), filename


def _totals(series: List[Dict]) -> Dict[str, float]:
    return {
        "revenue": round(sum(point["revenue"] for point in series), 2),
        "orders": sum(point["orders"] for point in series),
    }


def revenue_advanced_fill(series: List[Dict], start: date, end: date) -> List[Dict]:
    from app.analytics.queries import fill_periods

    return fill_periods(series, start, end, "month")


def _ratio(value: float, count: Optional[int]) -> Optional[float]:
    if not count:
        return None
    return round(value / count, 2)


def _active_cities(db: Session, filters: Filters) -> int:
    scope = scope_subquery(filters)
    return int(
        db.execute(
            select(func.count(func.distinct(scope.c.city_id))).select_from(scope)
        ).scalar()
        or 0
    )


def _returned_orders(db: Session, filters: Filters) -> Dict:
    stmt = select(
        func.count(Order.id), func.coalesce(func.sum(Order.order_value), 0.0)
    ).where(Order.is_return == 1)
    if filters.start_date:
        stmt = stmt.where(sql_date(Order.order_date) >= filters.start_date.isoformat())
    if filters.end_date:
        stmt = stmt.where(sql_date(Order.order_date) <= filters.end_date.isoformat())
    if filters.city_id is not None:
        stmt = stmt.where(Order.city_id == filters.city_id)
    if filters.category is not None:
        stmt = stmt.where(Order.order_id.in_(category_order_ids(filters.category)))
    row = db.execute(stmt).one()
    return {
        "orders": int(row[0] or 0),
        "order_value": round(float(row[1] or 0.0), 2),
        "note": "Returned orders are excluded from net revenue; this value is reported for transparency.",
    }


def _city_brief(row: Optional[Dict]) -> Optional[Dict]:
    if row is None:
        return None
    return {
        "city_id": row["city_id"],
        "city": row["city"],
        "revenue": row["revenue"],
        "share_of_revenue_pct": row["share_of_revenue_pct"],
    }


def _city_growth_brief(row: Optional[Dict]) -> Optional[Dict]:
    if row is None:
        return None
    return {
        "city_id": row["city_id"],
        "city": row["city"],
        "revenue": row["revenue"],
        "revenue_growth_pct": row["revenue_growth_pct"],
    }
