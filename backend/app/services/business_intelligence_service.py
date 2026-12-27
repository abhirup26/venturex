"""Phase 3 advanced business intelligence helpers.

All figures are derived from existing analytics services and the order scope.
No values are invented; unavailable data is reported as null with an explanation.
"""

from __future__ import annotations

import hashlib
import math
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.analytics.metrics import percent_change, safe_pct
from app.services import (
    customer_intel_service,
    customer_service,
    finance_service,
    marketing_service,
    product_service,
)
from app.services.filters import Filters
from app.services.scope import (
    comparison_filters,
    data_range,
    previous_period_filters,
    scope_subquery,
    totals_from_scope,
)


def _period(start: date, end: date) -> Dict[str, str]:
    return {"start": start.isoformat(), "end": end.isoformat()}


def _resolved_filters(db: Session, filters: Filters) -> Filters:
    start, end = data_range(db, filters)
    return filters.with_dates(start, end)


def _city_totals(db: Session, filters: Filters) -> List[Dict[str, Any]]:
    from app.analytics.queries import category_totals, city_totals

    effective = _resolved_filters(db, filters)
    cities = city_totals(db, effective)
    cogs_map: Dict[int, float] = {}
    from app.analytics.queries import cogs_by_city

    cogs_map = cogs_by_city(db, effective)
    for city in cities:
        revenue = float(city.get("revenue") or 0.0)
        cogs = float(cogs_map.get(int(city["city_id"]), 0.0) or 0.0)
        city["cogs"] = round(cogs, 2)
        city["gross_profit"] = round(revenue - cogs, 2)
        city["gross_margin_pct"] = (
            round(safe_pct(revenue - cogs, revenue), 2) if revenue else None
        )
    return cities


def _category_totals(db: Session, filters: Filters) -> List[Dict[str, Any]]:
    from app.analytics.queries import category_totals

    effective = _resolved_filters(db, filters)
    return category_totals(db, effective)


def _totals(db: Session, filters: Filters) -> Any:
    effective = _resolved_filters(db, filters)
    return totals_from_scope(db, scope_subquery(effective))


def insights(db: Session, filters: Filters) -> Dict[str, Any]:
    effective = _resolved_filters(db, filters)
    measured, baseline, basis = comparison_filters(db, effective)
    measured_filters = measured
    baseline_filters = baseline

    current_totals = totals_from_scope(db, scope_subquery(measured_filters))
    baseline_totals = totals_from_scope(db, scope_subquery(baseline_filters))

    current_start = measured_filters.start_date or effective.start_date
    current_end = measured_filters.end_date or effective.end_date
    baseline_start = baseline_filters.start_date
    baseline_end = baseline_filters.end_date

    period_block = {
        "current": _period(current_start, current_end),
        "baseline": _period(baseline_start, baseline_end) if baseline_start and baseline_end else None,
        "comparison_basis": basis,
    }

    current_finance = finance_service.summary(db, measured_filters)
    baseline_finance = finance_service.summary(db, baseline_filters)

    current_margin = current_finance.get("gross_margin_pct")
    baseline_margin = baseline_finance.get("gross_margin_pct")

    current_cities = {c["city"]: c for c in _city_totals(db, measured_filters)}
    baseline_cities = {c["city"]: c for c in _city_totals(db, baseline_filters)}
    current_categories = {c["category"]: c for c in _category_totals(db, measured_filters)}
    baseline_categories = {c["category"]: c for c in _category_totals(db, baseline_filters)}

    # Product revenue per period for decline detection.
    from app.services.product_service import _products as _product_rows

    _, current_products = _product_rows(db, measured_filters)
    _, baseline_products = _product_rows(db, baseline_filters)
    baseline_product_map = {p["product_id"]: p for p in baseline_products}

    declining_products: List[Dict[str, Any]] = []
    for product in current_products:
        previous = baseline_product_map.get(product["product_id"])
        if not previous:
            continue
        previous_revenue = float(previous.get("revenue") or 0.0)
        current_revenue = float(product.get("revenue") or 0.0)
        if previous_revenue <= 0:
            continue
        change_pct = percent_change(current_revenue, previous_revenue)
        if change_pct is not None and change_pct <= -20.0:
            declining_products.append(
                {
                    "product_id": product["product_id"],
                    "name": product.get("name"),
                    "current_revenue": round(current_revenue, 2),
                    "previous_revenue": round(previous_revenue, 2),
                    "change_pct": round(change_pct, 2),
                }
            )
    declining_products.sort(key=lambda item: item["change_pct"])

    result_insights: List[Dict[str, Any]] = []

    def add_insight(
        insight_id: str,
        category: str,
        title: str,
        what_happened: str,
        metric: str,
        current_value: Any,
        previous_value: Any,
        change: Optional[float],
        change_pct: Optional[float],
        likely_reason: Optional[str],
        suggested_action: str,
        severity: str,
        affected_items: Optional[List[Any]] = None,
    ) -> None:
        result_insights.append(
            {
                "id": insight_id,
                "category": category,
                "title": title,
                "what_happened": what_happened,
                "metric": metric,
                "current_value": current_value,
                "previous_value": previous_value,
                "change": change,
                "change_pct": change_pct,
                "period": period_block,
                "likely_reason": likely_reason,
                "suggested_action": suggested_action,
                "severity": severity,
                "affected_items": affected_items,
            }
        )

    # Revenue
    revenue_change = current_totals.revenue - baseline_totals.revenue
    revenue_change_pct = percent_change(current_totals.revenue, baseline_totals.revenue)
    if revenue_change_pct is not None and abs(revenue_change_pct) >= 5.0:
        # Build a data-supported likely reason from city/category movement.
        city_declines = []
        for name, current_city in current_cities.items():
            previous_city = baseline_cities.get(name)
            if not previous_city:
                continue
            prev_rev = float(previous_city.get("revenue") or 0.0)
            curr_rev = float(current_city.get("revenue") or 0.0)
            if prev_rev > 0:
                pct = percent_change(curr_rev, prev_rev)
                if pct is not None:
                    city_declines.append((name, pct, curr_rev - prev_rev))
        category_declines = []
        for name, current_cat in current_categories.items():
            previous_cat = baseline_categories.get(name)
            if not previous_cat:
                continue
            prev_rev = float(previous_cat.get("revenue") or 0.0)
            curr_rev = float(current_cat.get("revenue") or 0.0)
            if prev_rev > 0:
                pct = percent_change(curr_rev, prev_rev)
                if pct is not None:
                    category_declines.append((name, pct, curr_rev - prev_rev))

        if revenue_change_pct < 0:
            top_city = min(city_declines, key=lambda item: item[1]) if city_declines else None
            top_category = min(category_declines, key=lambda item: item[1]) if category_declines else None
            reasons = []
            if top_city:
                reasons.append(f"largest city decline was {top_city[0]} ({top_city[1]:.1f}%)")
            if top_category:
                reasons.append(f"largest category decline was {top_category[0]} ({top_category[1]:.1f}%)")
            likely_reason = "Revenue decline is associated with " + " and ".join(reasons) + "." if reasons else None
            severity = "negative"
            action = "Review the declining cities and categories, check pricing, stock and campaign coverage, then re-test the next period."
        else:
            top_city = max(city_declines, key=lambda item: item[1]) if city_declines else None
            top_category = max(category_declines, key=lambda item: item[1]) if category_declines else None
            reasons = []
            if top_city:
                reasons.append(f"strongest city growth was {top_city[0]} ({top_city[1]:.1f}%)")
            if top_category:
                reasons.append(f"strongest category growth was {top_category[0]} ({top_category[1]:.1f}%)")
            likely_reason = "Revenue growth is associated with " + " and ".join(reasons) + "." if reasons else None
            severity = "positive"
            action = "Protect the winning cities and categories with stock and marketing support while monitoring margin."
        add_insight(
            "revenue_change",
            "revenue",
            "Revenue " + ("grew" if revenue_change_pct > 0 else "declined"),
            f"Revenue moved from {baseline_totals.revenue:,.2f} to {current_totals.revenue:,.2f}.",
            "revenue",
            round(current_totals.revenue, 2),
            round(baseline_totals.revenue, 2),
            round(revenue_change, 2),
            round(revenue_change_pct, 2),
            likely_reason,
            action,
            severity,
        )

    # Orders
    orders_change_pct = percent_change(current_totals.orders, baseline_totals.orders)
    if orders_change_pct is not None and abs(orders_change_pct) >= 5.0:
        add_insight(
            "order_volume_change",
            "orders",
            "Order volume " + ("grew" if orders_change_pct > 0 else "declined"),
            f"Completed orders moved from {baseline_totals.orders} to {current_totals.orders}.",
            "orders",
            current_totals.orders,
            baseline_totals.orders,
            current_totals.orders - baseline_totals.orders,
            round(orders_change_pct, 2),
            "Order volume change may be associated with the same city and category movements as revenue.",
            "Adjust staffing, inventory and campaign spend to match the order trend.",
            "positive" if orders_change_pct > 0 else "negative",
        )

    # Customers
    customers_change_pct = percent_change(current_totals.customers, baseline_totals.customers)
    if customers_change_pct is not None and abs(customers_change_pct) >= 5.0:
        add_insight(
            "active_customers_change",
            "customers",
            "Active customers " + ("grew" if customers_change_pct > 0 else "declined"),
            f"Active customers moved from {baseline_totals.customers} to {current_totals.customers}.",
            "active_customers",
            current_totals.customers,
            baseline_totals.customers,
            current_totals.customers - baseline_totals.customers,
            round(customers_change_pct, 2),
            "Customer activity change may reflect acquisition, retention or campaign reach changes.",
            "Review acquisition channels and at-risk customers, then target win-back campaigns.",
            "positive" if customers_change_pct > 0 else "negative",
        )

    # Gross margin
    if current_margin is not None and baseline_margin is not None:
        margin_change = current_margin - baseline_margin
        if abs(margin_change) >= 2.0:
            add_insight(
                "gross_margin_change",
                "profitability",
                "Gross margin " + ("improved" if margin_change > 0 else "declined"),
                f"Gross margin moved from {baseline_margin:.2f}% to {current_margin:.2f}%.",
                "gross_margin_pct",
                current_margin,
                baseline_margin,
                round(margin_change, 2),
                None,
                "Margin movement may be associated with product mix, discounting or cost changes.",
                "Review discount usage, product mix and supplier costs for the affected period.",
                "positive" if margin_change > 0 else "negative",
            )

    # Customer behaviour (AOV and repeat rate)
    current_summary = customer_service.summary(db, measured_filters)
    baseline_summary = customer_service.summary(db, baseline_filters)
    current_aov = current_summary.get("avg_spend_per_active_customer")
    baseline_aov = baseline_summary.get("avg_spend_per_active_customer")
    aov_change_pct = percent_change(current_aov, baseline_aov) if current_aov is not None and baseline_aov is not None else None
    if aov_change_pct is not None and abs(aov_change_pct) >= 5.0:
        add_insight(
            "average_order_value_change",
            "customer_behaviour",
            "Average spend per active customer " + ("increased" if aov_change_pct > 0 else "decreased"),
            f"Average spend moved from {baseline_aov:,.2f} to {current_aov:,.2f}.",
            "avg_spend_per_active_customer",
            current_aov,
            baseline_aov,
            round(current_aov - baseline_aov, 2) if current_aov is not None and baseline_aov is not None else None,
            round(aov_change_pct, 2),
            "Spend-per-customer movement may be associated with basket size, pricing or product mix.",
            "Test bundles, upsell rules and pricing on the most affected customer segments.",
            "positive" if aov_change_pct > 0 else "negative",
        )

    repeat_change = None
    if current_summary.get("repeat_purchase_rate_pct") is not None and baseline_summary.get("repeat_purchase_rate_pct") is not None:
        repeat_change = current_summary["repeat_purchase_rate_pct"] - baseline_summary["repeat_purchase_rate_pct"]
        if abs(repeat_change) >= 5.0:
            add_insight(
                "repeat_purchase_rate_change",
                "customer_behaviour",
                "Repeat purchase rate " + ("improved" if repeat_change > 0 else "declined"),
                f"Repeat purchase rate moved from {baseline_summary['repeat_purchase_rate_pct']:.2f}% to {current_summary['repeat_purchase_rate_pct']:.2f}%.",
                "repeat_purchase_rate_pct",
                current_summary["repeat_purchase_rate_pct"],
                baseline_summary["repeat_purchase_rate_pct"],
                round(repeat_change, 2),
                None,
                "Repeat-rate movement may be associated with retention, service quality or campaign follow-up.",
                "Review churn-risk customers and post-purchase engagement flows.",
                "positive" if repeat_change > 0 else "negative",
            )

    # Declining products
    if declining_products:
        add_insight(
            "declining_products",
            "product_performance",
            f"{len(declining_products)} product(s) declined by 20% or more",
            "Product revenue declined for the listed products versus the baseline period.",
            "product_revenue",
            sum(item["current_revenue"] for item in declining_products),
            sum(item["previous_revenue"] for item in declining_products),
            round(sum(item["current_revenue"] - item["previous_revenue"] for item in declining_products), 2),
            None,
            "The decline is associated with lower unit sales or lower realised prices for those products.",
            "Investigate stock, pricing, placement and competitor activity for the listed products.",
            "negative",
            affected_items=declining_products[:10],
        )

    # High-performing cities
    total_current_revenue = current_totals.revenue or 0.0
    high_city_items = []
    for name, city in current_cities.items():
        revenue = float(city.get("revenue") or 0.0)
        share = (revenue / total_current_revenue * 100.0) if total_current_revenue else 0.0
        previous_city = baseline_cities.get(name)
        city_change = None
        if previous_city:
            city_change = percent_change(revenue, float(previous_city.get("revenue") or 0.0))
        if share >= 35.0:
            high_city_items.append({"city": name, "revenue": round(revenue, 2), "share_pct": round(share, 2), "change_pct": round(city_change, 2) if city_change is not None else None})
    if high_city_items:
        item = max(high_city_items, key=lambda value: value["revenue"])
        add_insight(
            "high_performing_city",
            "city_performance",
            f"{item['city']} is a high-performing city",
            f"{item['city']} contributed {item['share_pct']}% of revenue.",
            "city_revenue",
            item["revenue"],
            None,
            None,
            item["change_pct"],
            "Concentration may be associated with population, store presence or local demand.",
            "Protect service levels and stock in this city; consider expansion into similar cities.",
            "positive",
            affected_items=high_city_items,
        )

    # Marketing campaign performance
    current_marketing = marketing_service.summary(db, measured_filters)
    baseline_marketing = marketing_service.summary(db, baseline_filters)
    current_campaign_revenue = current_marketing.get("kpis", {}).get("campaign_revenue")
    baseline_campaign_revenue = baseline_marketing.get("kpis", {}).get("campaign_revenue")
    campaign_change_pct = percent_change(current_campaign_revenue, baseline_campaign_revenue) if current_campaign_revenue is not None and baseline_campaign_revenue is not None else None
    if campaign_change_pct is not None and abs(campaign_change_pct) >= 10.0:
        add_insight(
            "marketing_campaign_performance",
            "marketing",
            "Campaign-attributed revenue " + ("grew" if campaign_change_pct > 0 else "declined"),
            f"Campaign-attributed revenue moved from {baseline_campaign_revenue:,.2f} to {current_campaign_revenue:,.2f}.",
            "campaign_revenue",
            current_campaign_revenue,
            baseline_campaign_revenue,
            round(current_campaign_revenue - baseline_campaign_revenue, 2),
            round(campaign_change_pct, 2),
            "Campaign movement may be associated with spend, targeting or offer changes; attribution is recorded, not incremental lift.",
            "Compare per-campaign ROI and pause or scale campaigns accordingly.",
            "positive" if campaign_change_pct > 0 else "negative",
        )

    # Unusual trend: outlier month in current window
    try:
        finance_profitability = finance_service.profitability(db, measured_filters)
        months = finance_profitability.get("months", [])
        revenues = [float(m.get("revenue") or 0.0) for m in months]
        if len(revenues) >= 3:
            mean_rev = sum(revenues) / len(revenues)
            variance = sum((value - mean_rev) ** 2 for value in revenues) / len(revenues)
            std_rev = math.sqrt(variance)
            outliers = []
            for month in months:
                value = float(month.get("revenue") or 0.0)
                if std_rev > 0 and abs(value - mean_rev) >= 2 * std_rev:
                    outliers.append((month.get("month"), value, (value - mean_rev) / std_rev))
            if outliers:
                month, value, zscore = outliers[0]
                add_insight(
                    "unusual_revenue_trend",
                    "anomaly",
                    f"Unusual revenue in {month}",
                    f"Revenue of {value:,.2f} was {abs(zscore):.1f} standard deviations from the window average.",
                    "monthly_revenue",
                    round(value, 2),
                    round(mean_rev, 2),
                    round(value - mean_rev, 2),
                    None,
                    "The outlier may be associated with seasonality, a campaign or a data entry change; correlation is not causation.",
                    "Verify the underlying orders and campaigns for that month before acting.",
                    "warning",
                    affected_items=[{"month": month, "revenue": round(value, 2), "z_score": round(zscore, 2)}],
                )
    except Exception:
        pass

    return {
        "period": period_block,
        "insights": result_insights,
        "count": len(result_insights),
        "definitions": {
            "comparison_basis": "previous equal-length window, or window halves when no earlier data exists",
            "causation": "Likely reasons are associations supported by the same dataset, not proven causation.",
        },
    }


def profitability_intelligence(db: Session, filters: Filters) -> Dict[str, Any]:
    effective = _resolved_filters(db, filters)
    finance_summary = finance_service.summary(db, effective)
    product_profit = product_service.profitability(db, effective, limit=100, sort="margin")
    city_profit = finance_service.city_profitability(db, effective)
    categories = _category_totals(db, effective)

    # Category gross profit is already in category_totals.
    category_profitability = []
    for category in categories:
        revenue = float(category.get("revenue") or 0.0)
        gross_profit_value = float(category.get("gross_profit") or 0.0)
        category_profitability.append(
            {
                "category": category.get("category"),
                "revenue": round(revenue, 2),
                "units": category.get("units"),
                "orders": category.get("orders"),
                "cogs": round(revenue - gross_profit_value, 2),
                "gross_profit": round(gross_profit_value, 2),
                "gross_margin_pct": category.get("gross_margin_pct"),
                "share_of_revenue_pct": category.get("share_of_revenue_pct"),
            }
        )

    products = product_profit.get("products", [])
    low_margin = [
        product
        for product in products
        if product.get("cost_available", True)
        and product.get("gross_margin_pct") is not None
        and float(product["gross_margin_pct"]) < 20.0
    ]
    loss_making = [
        product for product in products if float(product.get("gross_profit") or 0.0) < 0
    ]

    cost_availability = {
        "product_cost": {
            "available_products": sum(1 for p in products if p.get("cost_available", True)),
            "unavailable_products": len(product_profit.get("unavailable_products", [])),
            "note": "Products without cost keep unit figures null; they are never reported as zero margin.",
        },
        "operating_expenses": {
            "status": finance_summary.get("expense_data_status"),
            "coverage_pct": finance_summary.get("expense_coverage_pct"),
            "net_profit_available": finance_summary.get("net_profit_available", False),
            "note": "Net profit is null when no expense record overlaps the window; it is not assumed zero.",
        },
    }

    return {
        "period": {"start": effective.start_date.isoformat(), "end": effective.end_date.isoformat()},
        "company": {
            "revenue": finance_summary.get("revenue"),
            "cogs": finance_summary.get("cogs"),
            "gross_profit": finance_summary.get("gross_profit"),
            "gross_margin_pct": finance_summary.get("gross_margin_pct"),
            "contribution_profit": finance_summary.get("contribution_profit"),
            "contribution_margin_pct": finance_summary.get("contribution_margin_pct"),
            "operating_expenses": finance_summary.get("operating_expenses"),
            "net_profit": finance_summary.get("net_profit"),
            "net_margin_pct": finance_summary.get("net_margin_pct"),
            "expense_data_status": finance_summary.get("expense_data_status"),
        },
        "products": products,
        "product_totals": product_profit.get("totals"),
        "categories": category_profitability,
        "cities": city_profit.get("cities", []),
        "city_totals": city_profit.get("totals"),
        "low_margin_products": low_margin,
        "loss_making_products": loss_making,
        "cost_availability": cost_availability,
        "definitions": {
            "gross_profit": "revenue - COGS",
            "contribution_profit": "gross profit - delivery cost",
            "net_profit": "gross profit - operating expenses, only where expense data exists",
        },
    }


def clv_analytics(db: Session, filters: Filters) -> Dict[str, Any]:
    effective = _resolved_filters(db, filters)
    data = customer_intel_service.clv(db, effective, limit=20)
    methodology = {
        "historical_clv": "Sum of completed, non-returned order value for each customer across all recorded orders (date filters removed, city/category/segment filters retained).",
        "average_historical_clv": "Total historical revenue / customers with orders.",
        "median_historical_clv": "Median of per-customer historical revenue.",
        "predictive_12_month_estimate": "avg_order_value x purchases_per_month x 12 x repeat_customer_share, where purchases_per_month uses the filtered window and repeat share is the share of customers with 2+ orders.",
        "limitations": [
            "Historical CLV is observed revenue, not profit; costs are not allocated per customer.",
            "The predictive estimate is a transparent heuristic, not a validated model.",
            "Short windows or sparse data make the estimate unreliable; results are labelled as estimates.",
        ],
    }
    return {
        "period": data.get("period"),
        "basis": data.get("basis"),
        "methodology": methodology,
        **{key: value for key, value in data.items() if key not in ("period", "basis")},
    }


def marketing_roi(db: Session, filters: Filters) -> Dict[str, Any]:
    effective = _resolved_filters(db, filters)
    roi_data = marketing_service.roi(db, effective)
    summary_data = marketing_service.summary(db, effective)
    return {
        "period": roi_data.get("period"),
        "roi": roi_data,
        "summary": summary_data,
        "customer_acquisition_cost": {
            "available": False,
            "value": None,
            "reason": "No campaign acquisition or new-customer attribution data exists in the dataset, so CAC is not calculated.",
        },
    }


def _period_comparison(db: Session, filters: Filters, kind: str) -> Dict[str, Any]:
    end_date = filters.end_date
    if end_date is None:
        _, end_date = data_range(db, filters)
    if kind == "month":
        current_start = end_date.replace(day=1)
        current_end = end_date
        previous_end = current_start - timedelta(days=1)
        previous_start = previous_end.replace(day=1)
    elif kind == "quarter":
        quarter_month = ((end_date.month - 1) // 3) * 3 + 1
        current_start = date(end_date.year, quarter_month, 1)
        # quarter end
        last_month = quarter_month + 2
        last_day = [31, 29 if (end_date.year % 4 == 0 and (end_date.year % 100 != 0 or end_date.year % 400 == 0)) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][last_month - 1]
        current_end = date(end_date.year, last_month, last_day)
        # previous quarter
        if quarter_month == 1:
            prev_year = end_date.year - 1
            prev_q_month = 10
        else:
            prev_year = end_date.year
            prev_q_month = quarter_month - 3
        prev_last_month = prev_q_month + 2
        prev_last_day = [31, 29 if (prev_year % 4 == 0 and (prev_year % 100 != 0 or prev_year % 400 == 0)) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][prev_last_month - 1]
        previous_start = date(prev_year, prev_q_month, 1)
        previous_end = date(prev_year, prev_last_month, prev_last_day)
    else:  # year
        current_start = date(end_date.year, 1, 1)
        current_end = date(end_date.year, 12, 31)
        previous_start = date(end_date.year - 1, 1, 1)
        previous_end = date(end_date.year - 1, 12, 31)

    current_filters = filters.with_dates(current_start, current_end)
    previous_filters = filters.with_dates(previous_start, previous_end)

    current_totals = totals_from_scope(db, scope_subquery(current_filters))
    previous_totals = totals_from_scope(db, scope_subquery(previous_filters))
    current_finance = finance_service.summary(db, current_filters)
    previous_finance = finance_service.summary(db, previous_filters)

    def metric_block(current: Optional[float], previous: Optional[float]) -> Dict[str, Any]:
        change = None
        if current is not None and previous is not None:
            change = current - previous
        pct = percent_change(current, previous) if isinstance(current, (int, float)) and isinstance(previous, (int, float)) else None
        trend = "flat"
        if pct is not None:
            trend = "growth" if pct > 0 else "decline" if pct < 0 else "flat"
        elif change is not None:
            trend = "growth" if change > 0 else "decline" if change < 0 else "flat"
        return {
            "current": current,
            "previous": previous,
            "absolute_change": change,
            "percentage_change": round(pct, 2) if pct is not None else None,
            "trend": trend,
        }

    return {
        "label": kind,
        "current_period": _period(current_start, current_end),
        "previous_period": _period(previous_start, previous_end),
        "metrics": {
            "revenue": metric_block(current_totals.revenue, previous_totals.revenue),
            "orders": metric_block(current_totals.orders, previous_totals.orders),
            "customers": metric_block(current_totals.customers, previous_totals.customers),
            "gross_margin_pct": metric_block(current_finance.get("gross_margin_pct"), previous_finance.get("gross_margin_pct")),
            "net_profit": metric_block(current_finance.get("net_profit"), previous_finance.get("net_profit")),
        },
    }


def comparisons(
    db: Session,
    filters: Filters,
    period: Optional[str] = None,
    left_city_id: Optional[int] = None,
    right_city_id: Optional[int] = None,
    left_category: Optional[str] = None,
    right_category: Optional[str] = None,
) -> Dict[str, Any]:
    effective = _resolved_filters(db, filters)
    result: Dict[str, Any] = {"period_filters": effective.applied()}

    if period in ("month", "quarter", "year"):
        result["period_comparison"] = _period_comparison(db, effective, period)
    else:
        result["month_comparison"] = _period_comparison(db, effective, "month")
        result["quarter_comparison"] = _period_comparison(db, effective, "quarter")
        result["year_comparison"] = _period_comparison(db, effective, "year")

    # City comparison
    if left_city_id is not None or right_city_id is not None:
        cities = _city_totals(db, effective)
        city_map = {int(c["city_id"]): c for c in cities}
        left = city_map.get(int(left_city_id)) if left_city_id is not None else None
        right = city_map.get(int(right_city_id)) if right_city_id is not None else None
        if left and right:
            result["city_comparison"] = _entity_comparison(left, right, "city", "city")
    else:
        # Provide top two cities for drill-down context.
        cities = _city_totals(db, effective)
        if len(cities) >= 2:
            result["top_city_comparison"] = _entity_comparison(cities[0], cities[1], "city", "city")

    # Category comparison
    categories = _category_totals(db, effective)
    cat_map = {str(c["category"]): c for c in categories}
    if left_category is not None or right_category is not None:
        left = cat_map.get(str(left_category)) if left_category is not None else None
        right = cat_map.get(str(right_category)) if right_category is not None else None
        if left and right:
            result["category_comparison"] = _entity_comparison(left, right, "category", "category")
    else:
        if len(categories) >= 2:
            result["top_category_comparison"] = _entity_comparison(categories[0], categories[1], "category", "category")

    return result


def _entity_comparison(left: Dict[str, Any], right: Dict[str, Any], entity_type: str, name_key: str) -> Dict[str, Any]:
    left_name = left.get(name_key) or left.get("city") or left.get("category")
    right_name = right.get(name_key) or right.get("city") or right.get("category")
    left_rev = float(left.get("revenue") or 0.0)
    right_rev = float(right.get("revenue") or 0.0)
    left_profit = float(left.get("gross_profit") if left.get("gross_profit") is not None else left.get("contribution_profit") or 0.0)
    right_profit = float(right.get("gross_profit") if right.get("gross_profit") is not None else right.get("contribution_profit") or 0.0)
    left_margin = left.get("gross_margin_pct")
    if left_margin is None:
        left_margin = left.get("contribution_margin_pct")
    right_margin = right.get("gross_margin_pct")
    if right_margin is None:
        right_margin = right.get("contribution_margin_pct")

    def block(current: Optional[float], previous: Optional[float]) -> Dict[str, Any]:
        change = None
        if current is not None and previous is not None:
            change = current - previous
        pct = percent_change(current, previous) if isinstance(current, (int, float)) and isinstance(previous, (int, float)) else None
        trend = "flat"
        if pct is not None:
            trend = "growth" if pct > 0 else "decline" if pct < 0 else "flat"
        return {"left": current, "right": previous, "absolute_change": change, "percentage_change": round(pct, 2) if pct is not None else None, "trend": trend}

    return {
        "entity_type": entity_type,
        "left": {"name": left_name, "revenue": round(left_rev, 2), "profit": round(left_profit, 2), "margin_pct": left_margin},
        "right": {"name": right_name, "revenue": round(right_rev, 2), "profit": round(right_profit, 2), "margin_pct": right_margin},
        "metrics": {
            "revenue": block(left_rev, right_rev),
            "profit": block(left_profit, right_profit),
            "margin_pct": block(left_margin, right_margin),
        },
    }


def alerts(
    db: Session,
    filters: Filters,
    revenue_drop_pct: float = 10.0,
    margin_drop_pp: float = 5.0,
    product_drop_pct: float = 25.0,
    customer_drop_pct: float = 10.0,
    marketing_roi_target: float = 100.0,
    revenue_min: Optional[float] = None,
) -> Dict[str, Any]:
    effective = _resolved_filters(db, filters)
    measured, baseline, basis = comparison_filters(db, effective)
    measured_filters = measured
    baseline_filters = baseline

    current_totals = totals_from_scope(db, scope_subquery(measured_filters))
    baseline_totals = totals_from_scope(db, scope_subquery(baseline_filters))
    current_finance = finance_service.summary(db, measured_filters)
    baseline_finance = finance_service.summary(db, baseline_filters)

    current_start = measured_filters.start_date or effective.start_date
    current_end = measured_filters.end_date or effective.end_date
    baseline_start = baseline_filters.start_date
    baseline_end = baseline_filters.end_date
    period_block = {
        "current": _period(current_start, current_end),
        "baseline": _period(baseline_start, baseline_end) if baseline_start and baseline_end else None,
        "comparison_basis": basis,
    }

    alert_keys: set = set()
    alerts_list: List[Dict[str, Any]] = []

    def add_alert(alert_type: str, severity: str, metric: str, entity: str, current_value: Any, baseline_value: Any, threshold: Any, change_pct: Optional[float], suggested_action: str) -> None:
        key = (alert_type, metric, entity, period_block["current"]["start"], period_block["current"]["end"])
        if key in alert_keys:
            return
        alert_keys.add(key)
        alerts_list.append(
            {
                "id": hashlib.sha256(str(key).encode()).hexdigest()[:12],
                "severity": severity,
                "type": alert_type,
                "metric": metric,
                "affected_entity": entity,
                "current_value": current_value,
                "baseline_value": baseline_value,
                "threshold": threshold,
                "change_pct": change_pct,
                "date": current_end.isoformat(),
                "period": period_block,
                "suggested_action": suggested_action,
            }
        )

    # Revenue drop
    revenue_change_pct = percent_change(current_totals.revenue, baseline_totals.revenue)
    if revenue_change_pct is not None and revenue_change_pct <= -abs(revenue_drop_pct):
        add_alert(
            "revenue_drop",
            "critical" if revenue_change_pct <= -25 else "warning",
            "revenue",
            "Company",
            round(current_totals.revenue, 2),
            round(baseline_totals.revenue, 2),
            f"-{revenue_drop_pct}%",
            round(revenue_change_pct, 2),
            "Investigate declining cities, categories and campaigns; protect margin while recovering volume.",
        )
    if revenue_min is not None and current_totals.revenue < revenue_min:
        add_alert(
            "revenue_below_threshold",
            "critical",
            "revenue",
            "Company",
            round(current_totals.revenue, 2),
            round(baseline_totals.revenue, 2),
            revenue_min,
            revenue_change_pct,
            "Revenue is below the configured threshold; review pipeline, pricing and promotions.",
        )

    # Profit margin drop
    current_margin = current_finance.get("gross_margin_pct")
    baseline_margin = baseline_finance.get("gross_margin_pct")
    if current_margin is not None and baseline_margin is not None:
        margin_change = current_margin - baseline_margin
        if margin_change <= -abs(margin_drop_pp):
            add_alert(
                "margin_decline",
                "warning",
                "gross_margin_pct",
                "Company",
                current_margin,
                baseline_margin,
                f"-{margin_drop_pp} pp",
                round(margin_change, 2),
                "Review discounting, product mix and supplier costs.",
            )

    # Product sales drop
    from app.services.product_service import _products as _product_rows

    _, current_products = _product_rows(db, measured_filters)
    _, baseline_products = _product_rows(db, baseline_filters)
    baseline_product_map = {p["product_id"]: p for p in baseline_products}
    for product in current_products:
        previous = baseline_product_map.get(product["product_id"])
        if not previous:
            continue
        prev_rev = float(previous.get("revenue") or 0.0)
        curr_rev = float(product.get("revenue") or 0.0)
        if prev_rev <= 0:
            continue
        pct = percent_change(curr_rev, prev_rev)
        if pct is not None and pct <= -abs(product_drop_pct):
            add_alert(
                "product_sales_drop",
                "warning",
                "product_revenue",
                str(product.get("name") or product["product_id"]),
                round(curr_rev, 2),
                round(prev_rev, 2),
                f"-{product_drop_pct}%",
                round(pct, 2),
                "Check stock, pricing, placement and competitor activity for this product.",
            )

    # Customer activity decrease
    customers_change_pct = percent_change(current_totals.customers, baseline_totals.customers)
    if customers_change_pct is not None and customers_change_pct <= -abs(customer_drop_pct):
        add_alert(
            "customer_activity_drop",
            "warning",
            "active_customers",
            "Company",
            current_totals.customers,
            baseline_totals.customers,
            f"-{customer_drop_pct}%",
            round(customers_change_pct, 2),
            "Review acquisition channels and launch win-back campaigns for at-risk customers.",
        )

    # Marketing ROI below target
    roi_data = marketing_service.roi(db, measured_filters)
    programme_roi = roi_data.get("programme", {}).get("roi_pct")
    if programme_roi is not None and programme_roi < marketing_roi_target:
        add_alert(
            "marketing_roi_below_target",
            "info",
            "campaign_roi_pct",
            "Marketing programme",
            programme_roi,
            None,
            marketing_roi_target,
            None,
            "Reallocate spend toward higher-ROI campaigns and review targeting.",
        )

    return {
        "period": period_block,
        "alerts": alerts_list,
        "count": len(alerts_list),
        "thresholds": {
            "revenue_drop_pct": revenue_drop_pct,
            "margin_drop_pp": margin_drop_pp,
            "product_drop_pct": product_drop_pct,
            "customer_drop_pct": customer_drop_pct,
            "marketing_roi_target": marketing_roi_target,
            "revenue_min": revenue_min,
        },
    }


def executive_summary(db: Session, filters: Filters) -> Dict[str, Any]:
    effective = _resolved_filters(db, filters)
    measured, baseline, basis = comparison_filters(db, effective)
    current_totals = totals_from_scope(db, scope_subquery(effective))
    baseline_totals = totals_from_scope(db, scope_subquery(baseline))
    revenue_change_pct = percent_change(current_totals.revenue, baseline_totals.revenue)

    finance_summary = finance_service.summary(db, effective)
    customer_summary = customer_service.summary(db, effective)
    customer_extras = customer_intel_service.summary_extras(db, effective)
    product_summary = product_service.summary(db, effective)
    marketing_summary = marketing_service.summary(db, effective)
    marketing_roi_data = marketing_service.roi(db, effective)

    insight_data = insights(db, effective)
    alert_data = alerts(db, effective)

    risks = []
    seen_risks = set()
    for insight in insight_data.get("insights", []):
        if insight.get("severity") in ("negative", "warning"):
            title = insight.get("title")
            if title and title not in seen_risks:
                seen_risks.add(title)
                risks.append(title)
    for alert in alert_data.get("alerts", []):
        alert_type = alert.get("type")
        if alert_type and alert_type not in seen_risks:
            seen_risks.add(alert_type)
            risks.append(alert_type)

    actions = []
    for insight in insight_data.get("insights", []):
        if insight.get("suggested_action"):
            actions.append(insight["suggested_action"])
    # Deduplicate while preserving order.
    seen = set()
    unique_actions = []
    for action in actions:
        if action not in seen:
            seen.add(action)
            unique_actions.append(action)

    return {
        "period": {"start": effective.start_date.isoformat(), "end": effective.end_date.isoformat()},
        "comparison_basis": basis,
        "overall_performance": {
            "revenue": round(current_totals.revenue, 2),
            "revenue_change_pct": round(revenue_change_pct, 2) if revenue_change_pct is not None else None,
            "orders": current_totals.orders,
            "customers": current_totals.customers,
            "avg_order_value": round(current_totals.revenue / current_totals.orders, 2) if current_totals.orders else None,
        },
        "revenue_profit_highlights": {
            "revenue": finance_summary.get("revenue"),
            "gross_profit": finance_summary.get("gross_profit"),
            "gross_margin_pct": finance_summary.get("gross_margin_pct"),
            "contribution_profit": finance_summary.get("contribution_profit"),
            "net_profit": finance_summary.get("net_profit"),
            "net_margin_pct": finance_summary.get("net_margin_pct"),
            "expense_data_status": finance_summary.get("expense_data_status"),
        },
        "customer_performance": {
            "total_customers": customer_summary.get("total_customers"),
            "active_customers": customer_summary.get("active_customers"),
            "new_customers": customer_summary.get("new_customers"),
            "repeat_purchase_rate_pct": customer_summary.get("repeat_purchase_rate_pct"),
            "retention_rate_pct": customer_summary.get("retention_rate_pct"),
            "at_risk_customers": customer_extras.get("at_risk_customers"),
            "average_clv_estimate": customer_extras.get("average_clv_estimate"),
        },
        "product_performance": {
            "total_products": product_summary.get("kpis", {}).get("total_products"),
            "total_units_sold": product_summary.get("kpis", {}).get("total_units_sold"),
            "total_product_revenue": product_summary.get("kpis", {}).get("total_product_revenue"),
            "best_selling_product": product_summary.get("kpis", {}).get("best_selling_product"),
            "highest_margin_product": product_summary.get("kpis", {}).get("highest_margin_product"),
            "low_performing_products_count": product_summary.get("kpis", {}).get("low_performing_products_count"),
        },
        "marketing_performance": {
            "total_campaigns": marketing_summary.get("kpis", {}).get("total_campaigns"),
            "campaign_revenue": marketing_summary.get("kpis", {}).get("campaign_revenue"),
            "campaign_roi_pct": marketing_summary.get("kpis", {}).get("campaign_roi_pct"),
            "programme_roi_pct": marketing_roi_data.get("programme", {}).get("roi_pct"),
            "total_discount_expenditure": marketing_summary.get("kpis", {}).get("total_discount_expenditure"),
        },
        "risks": risks,
        "recommended_actions": unique_actions[:10],
        "alerts_count": alert_data.get("count", 0),
        "insights_count": insight_data.get("count", 0),
    }
