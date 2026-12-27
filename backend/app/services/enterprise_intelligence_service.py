"""Phase 11 enterprise intelligence: command center, decisions, forecasts,
alerts, comparisons and simulation support.

All values are derived from existing database records and analytics services.
Missing data is returned as null/unavailable, never invented.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.metrics import percent_change, safe_pct
from app.analytics.queries import city_totals, cogs_by_city, monthly_cogs, revenue_series
from app.database.sa_models import AppSetting, City, Expense, MarketingCampaign, Product
from app.ml import service as ml_service
from app.ml.classification import predict_churn
from app.ml.demand import predict_demand
from app.ml.forecasting import best_model, forecast, evaluate_models, mae, mape, rmse
from app.ml.sales_forecast import predict_sales
from app.services import (
    business_intelligence_service as bi,
    customer_service,
    decision_intelligence_service as di,
    finance_service,
    marketing_service,
    product_service,
    revenue_service,
)
from app.services.filters import Filters
from app.services.scope import data_range, previous_period_filters

ALERT_CONFIG_KEY = "enterprise_alert_config"


def _effective(db: Session, filters: Filters) -> Filters:
    start, end = data_range(db, filters)
    return filters.with_dates(start, end)


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def _pct_change(current: Optional[float], previous: Optional[float]) -> Optional[float]:
    if current is None or previous is None:
        return None
    value = percent_change(current, previous)
    return round(value, 2) if value is not None else None


def _growth_score(value: Optional[float], spread: float = 50.0) -> Optional[float]:
    if value is None:
        return None
    return round(_clamp(50.0 + (value / spread) * 50.0), 2)


# ---------------------------------------------------------------------------
# 1. Executive Intelligence Command Center
# ---------------------------------------------------------------------------

def command_center(db: Session, filters: Filters) -> Dict[str, Any]:
    effective = _effective(db, filters)
    revenue = revenue_service.summary(db, effective)
    finance = finance_service.summary(db, effective)
    customers = customer_service.summary(db, effective)
    products = product_service.summary(db, effective)
    marketing = marketing_service.summary(db, effective)
    executive = bi.executive_summary(db, effective)
    alerts_data = enterprise_alerts(db, effective, get_alert_config(db))
    opportunities = di.opportunities(db, effective, limit=10)

    previous = revenue.get("previous_period") or {}
    orders_growth = _pct_change(
        revenue.get("total_orders"), previous.get("orders")
    )
    aov_growth = _pct_change(
        revenue.get("avg_order_value"), previous.get("avg_order_value")
    )

    components: List[Dict[str, Any]] = []

    def add_component(key: str, label: str, score: Optional[float], metric: Any, note: str = "") -> None:
        components.append(
            {
                "key": key,
                "label": label,
                "score": round(score, 2) if score is not None else None,
                "status": "available" if score is not None else "unavailable",
                "metric_value": metric,
                "note": note,
            }
        )

    add_component(
        "revenue_growth",
        "Revenue growth",
        _growth_score(revenue.get("revenue_growth_pct")),
        revenue.get("revenue_growth_pct"),
        "50 = flat growth; higher is better.",
    )
    add_component(
        "profitability",
        "Profitability",
        _clamp(float(finance["gross_margin_pct"])) if finance.get("gross_margin_pct") is not None else None,
        finance.get("gross_margin_pct"),
        "Gross margin percentage.",
    )
    customer_parts = [
        value
        for value in (
            customers.get("repeat_purchase_rate_pct"),
            customers.get("retention_rate_pct"),
        )
        if value is not None
    ]
    add_component(
        "customers",
        "Customer acquisition and retention",
        (sum(float(v) for v in customer_parts) / len(customer_parts)) if customer_parts else None,
        {
            "new_customers": customers.get("new_customers"),
            "repeat_purchase_rate_pct": customers.get("repeat_purchase_rate_pct"),
            "retention_rate_pct": customers.get("retention_rate_pct"),
        },
        "Average of repeat purchase and retention rates.",
    )
    sales_parts = [s for s in (_growth_score(orders_growth), _growth_score(aov_growth)) if s is not None]
    add_component(
        "sales",
        "Sales performance",
        (sum(sales_parts) / len(sales_parts)) if sales_parts else None,
        {
            "orders": revenue.get("total_orders"),
            "orders_growth_pct": orders_growth,
            "avg_order_value": revenue.get("avg_order_value"),
            "aov_growth_pct": aov_growth,
        },
        "Average score of order growth and average order value growth.",
    )
    add_component(
        "operational_efficiency",
        "Operational efficiency",
        _clamp(float(finance["contribution_margin_pct"]))
        if finance.get("contribution_margin_pct") is not None
        else None,
        finance.get("contribution_margin_pct"),
        "Contribution margin percentage.",
    )

    available = [c for c in components if c["score"] is not None]
    health_value = round(sum(c["score"] for c in available) / len(available), 2) if available else None
    if health_value is None:
        health_label = "Unavailable"
    elif health_value >= 75:
        health_label = "Strong"
    elif health_value >= 55:
        health_label = "Moderate"
    else:
        health_label = "Needs attention"

    # Financial risk indicators from actual data only.
    risk_indicators: List[Dict[str, Any]] = []
    margin = finance.get("gross_margin_pct")
    if margin is not None:
        risk_indicators.append(
            {
                "indicator": "Gross margin",
                "value": margin,
                "unit": "%",
                "status": "healthy" if margin >= 30 else "warning" if margin >= 15 else "risk",
                "basis": "Gross profit divided by net revenue for the selected window.",
            }
        )
    if finance.get("expense_data_status") == "unavailable":
        risk_indicators.append(
            {
                "indicator": "Operating expense coverage",
                "value": None,
                "unit": "%",
                "status": "unavailable",
                "basis": "Operating expense records do not overlap the selected period; net profit cannot be computed reliably.",
            }
        )
    else:
        risk_indicators.append(
            {
                "indicator": "Operating expense coverage",
                "value": finance.get("expense_coverage_pct"),
                "unit": "%",
                "status": "healthy" if (finance.get("expense_coverage_pct") or 0) >= 95 else "warning",
                "basis": "Share of the selected window covered by operating expense records.",
            }
        )
    campaign_roi = marketing.get("kpis", {}).get("campaign_roi_pct")
    if campaign_roi is not None:
        risk_indicators.append(
            {
                "indicator": "Campaign ROI",
                "value": campaign_roi,
                "unit": "%",
                "status": "healthy" if campaign_roi >= 0 else "risk",
                "basis": "Attributed campaign revenue compared with campaign spend.",
            }
        )
    at_risk_share = customers.get("at_risk_share_pct")
    if at_risk_share is not None:
        risk_indicators.append(
            {
                "indicator": "At-risk customer share",
                "value": at_risk_share,
                "unit": "%",
                "status": "healthy" if at_risk_share < 20 else "warning" if at_risk_share < 35 else "risk",
                "basis": "Share of customers marked with elevated churn risk.",
            }
        )

    discount_share = revenue.get("discounted_order_share_pct")
    operational = {
        "contribution_margin_pct": finance.get("contribution_margin_pct"),
        "contribution_profit": finance.get("contribution_profit"),
        "delivery_cost": finance.get("delivery_cost"),
        "delivery_cost_share_of_revenue_pct": round(
            safe_pct(finance.get("delivery_cost") or 0.0, revenue.get("total_revenue") or 0.0) or 0.0, 2
        )
        if revenue.get("total_revenue")
        else None,
        "discounted_order_share_pct": discount_share,
        "orders_per_active_city": round(
            (revenue.get("total_orders") or 0) / revenue["active_cities"], 2
        )
        if revenue.get("active_cities")
        else None,
        "expense_data_status": finance.get("expense_data_status"),
    }

    severity_counts: Dict[str, int] = {}
    for alert in alerts_data.get("alerts", []):
        severity = str(alert.get("severity") or "info")
        severity_counts[severity] = severity_counts.get(severity, 0) + 1

    return {
        "period": {"start": effective.start_date.isoformat(), "end": effective.end_date.isoformat()},
        "health_score": {
            "value": health_value,
            "scale": "0-100",
            "label": health_label,
            "status": "available" if health_value is not None else "unavailable",
            "method": "Equal average of available component scores.",
            "components": components,
        },
        "revenue_growth_profitability": {
            "revenue": revenue.get("total_revenue"),
            "revenue_growth_pct": revenue.get("revenue_growth_pct"),
            "gross_profit": finance.get("gross_profit"),
            "gross_margin_pct": finance.get("gross_margin_pct"),
            "contribution_profit": finance.get("contribution_profit"),
            "net_profit": finance.get("net_profit"),
            "net_margin_pct": finance.get("net_margin_pct"),
            "expense_data_status": finance.get("expense_data_status"),
            "comparison_basis": revenue.get("comparison_basis"),
        },
        "customer_acquisition_retention": {
            "total_customers": customers.get("total_customers"),
            "active_customers": customers.get("active_customers"),
            "new_customers": customers.get("new_customers"),
            "repeat_purchase_rate_pct": customers.get("repeat_purchase_rate_pct"),
            "retention_rate_pct": customers.get("retention_rate_pct"),
            "at_risk_customers": customers.get("at_risk_customers"),
            "average_clv_estimate": customers.get("average_clv_estimate"),
        },
        "sales_performance": {
            "orders": revenue.get("total_orders"),
            "orders_growth_pct": orders_growth,
            "avg_order_value": revenue.get("avg_order_value"),
            "aov_growth_pct": aov_growth,
            "active_cities": revenue.get("active_cities"),
            "highest_revenue_product": products.get("kpis", {}).get("highest_revenue_product"),
            "best_selling_product": products.get("kpis", {}).get("best_selling_product"),
        },
        "financial_risk_indicators": risk_indicators,
        "operational_efficiency": operational,
        "business_growth_opportunities": opportunities.get("opportunities", [])[:10],
        "alerts_summary": {
            "count": alerts_data.get("count", 0),
            "severity_counts": severity_counts,
            "unavailable": alerts_data.get("unavailable", []),
        },
        "executive_summary": {
            "risks": executive.get("risks", [])[:10],
            "recommended_actions": executive.get("recommended_actions", [])[:10],
        },
    }


# ---------------------------------------------------------------------------
# 2. AI Business Decision Engine
# ---------------------------------------------------------------------------

def decisions(db: Session, filters: Filters) -> Dict[str, Any]:
    effective = _effective(db, filters)
    smart = di.smart_recommendations(db, effective, limit=50)
    insights_data = bi.insights(db, effective)
    alerts_data = enterprise_alerts(db, effective, get_alert_config(db))
    _, product_rows = product_service._products(db, effective)
    products_sorted = sorted(
        [p for p in product_rows if (p.get("revenue") or 0) > 0],
        key=lambda p: p.get("gross_profit") or 0,
        reverse=True,
    )
    profitable_products = [
        {
            "product_id": p["product_id"],
            "name": p["name"],
            "category": p.get("category"),
            "revenue": p.get("revenue"),
            "gross_profit": p.get("gross_profit"),
            "gross_margin_pct": p.get("gross_margin_pct"),
            "units": p.get("units"),
        }
        for p in sorted(products_sorted, key=lambda p: p.get("gross_profit") or 0, reverse=True)[:10]
    ]

    recommendations: List[Dict[str, Any]] = []
    seen = set()

    def add_rec(
        key: str,
        title: str,
        category: str,
        problem: str,
        evidence: Any,
        action: str,
        impact: str,
        priority: str,
        confidence: str = "Medium",
        source: str = "computed",
    ) -> None:
        if key in seen:
            return
        seen.add(key)
        recommendations.append(
            {
                "id": key,
                "title": title,
                "category": category,
                "identified_problem": problem,
                "supporting_data": evidence,
                "recommended_action": action,
                "expected_business_impact": impact,
                "priority": priority,
                "confidence": confidence,
                "source": source,
            }
        )

    for rec in smart.get("recommendations", []):
        title = rec.get("title") or "Business recommendation"
        add_rec(
            f"smart-{rec.get('id') or title}",
            title,
            rec.get("category") or "General",
            rec.get("what_is_happening") or rec.get("title") or "Issue identified from app data.",
            rec.get("supporting_metric") or "See linked metric in Decision Intelligence.",
            rec.get("recommended_action") or "Review the linked metrics.",
            rec.get("expected_impact") or "Impact not quantified from available data.",
            rec.get("priority") or "Medium",
            rec.get("confidence") or "Medium",
            "decision_intelligence",
        )

    priority_map = {"critical": "Critical", "high": "High", "warning": "High", "medium": "Medium", "info": "Low", "low": "Low"}
    for insight in insights_data.get("insights", []):
        if insight.get("category") in ("positive", "opportunity") and not insight.get("severity"):
            continue
        title = insight.get("title") or "Business insight"
        evidence = {
            "metric": insight.get("metric"),
            "current_value": insight.get("current_value"),
            "previous_value": insight.get("previous_value"),
            "change_pct": insight.get("change_pct"),
            "what_happened": insight.get("what_happened"),
        }
        add_rec(
            f"insight-{insight.get('id') or title}",
            title,
            insight.get("category") or "Performance",
            insight.get("what_happened") or title,
            evidence,
            insight.get("suggested_action") or "Review the affected metric and underlying records.",
            "Impact not quantified from available data.",
            priority_map.get(str(insight.get("severity") or "").lower(), "Medium"),
            "Medium",
            "business_intelligence",
        )

    # Declining revenue direct check
    revenue = revenue_service.summary(db, effective)
    revenue_growth = revenue.get("revenue_growth_pct")
    if revenue_growth is not None and revenue_growth < 0:
        add_rec(
            "declining-revenue",
            "Revenue is declining",
            "Revenue",
            f"Net revenue changed by {revenue_growth:.2f}% versus the comparison period.",
            {
                "revenue": revenue.get("total_revenue"),
                "revenue_growth_pct": revenue_growth,
                "comparison_basis": revenue.get("comparison_basis"),
                "previous_period": revenue.get("previous_period"),
            },
            "Find the cities, categories and products losing revenue first; protect margin while recovering volume.",
            "May improve revenue if the decline drivers are addressed; not guaranteed.",
            "High",
            "High",
            "revenue_summary",
        )

    # Underperforming locations
    cities = city_totals(db, effective)
    cogs_map = cogs_by_city(db, effective)
    city_rows: List[Dict[str, Any]] = []
    for city in cities:
        rev = float(city.get("revenue") or 0.0)
        cogs = float(cogs_map.get(int(city["city_id"]), 0.0) or 0.0)
        profit = rev - cogs
        city_rows.append(
            {
                "city_id": city.get("city_id"),
                "city": city.get("city"),
                "state": city.get("state"),
                "revenue": round(rev, 2),
                "orders": city.get("orders"),
                "gross_profit": round(profit, 2),
                "gross_margin_pct": round(safe_pct(profit, rev), 2) if rev else None,
            }
        )
    city_rows.sort(key=lambda c: c["revenue"])
    underperforming_locations = city_rows[:5]
    if len(city_rows) >= 2:
        average_revenue = sum(c["revenue"] for c in city_rows) / len(city_rows)
        weakest = city_rows[0]
        if average_revenue > 0 and weakest["revenue"] < average_revenue * 0.75:
            add_rec(
                "underperforming-location",
                f"Weak location performance: {weakest['city']}",
                "Locations",
                f"{weakest['city']} has the lowest revenue in the selected window.",
                {
                    "city": weakest["city"],
                    "city_revenue": weakest["revenue"],
                    "average_city_revenue": round(average_revenue, 2),
                    "orders": weakest["orders"],
                    "gross_margin_pct": weakest["gross_margin_pct"],
                },
                "Review local demand, delivery coverage, pricing and campaign spend for this city.",
                "May recover city revenue; not guaranteed.",
                "Medium",
                "Medium",
                "city_analytics",
            )

    # Marketing improvement
    marketing = marketing_service.summary(db, effective)
    campaign_roi = marketing.get("kpis", {}).get("campaign_roi_pct")
    if campaign_roi is not None and campaign_roi < 0:
        add_rec(
            "marketing-improvement",
            "Campaign spend is not returning positive attributed revenue",
            "Marketing",
            f"Programme campaign ROI is {campaign_roi:.2f}% in the selected window.",
            {"campaign_roi_pct": campaign_roi, "kpis": marketing.get("kpis")},
            "Pause or re-target campaigns with negative attributed return and shift budget to higher-return channels.",
            "May reduce marketing waste; not guaranteed.",
            "High",
            "Medium",
            "marketing_summary",
        )

    # Cost optimization
    low_margin = [
        p for p in product_rows
        if (p.get("revenue") or 0) > 0 and p.get("gross_margin_pct") is not None and p["gross_margin_pct"] < 25
    ]
    if low_margin:
        add_rec(
            "cost-optimization",
            "Low-margin products need cost review",
            "Cost optimization",
            f"{len(low_margin)} products have gross margin below 25%.",
            [
                {
                    "product_id": p["product_id"],
                    "name": p["name"],
                    "gross_margin_pct": p.get("gross_margin_pct"),
                    "gross_profit": p.get("gross_profit"),
                }
                for p in low_margin[:10]
            ],
            "Review supplier costs, ingredient portions, wastage and pricing for the lowest-margin products.",
            "May improve gross margin; not guaranteed.",
            "Medium",
            "Medium",
            "product_analytics",
        )

    # Expense increase alert recommendation
    for alert in alerts_data.get("alerts", []):
        if alert.get("type") == "expense_increase":
            add_rec(
                "expense-increase",
                "Operating expenses increased sharply",
                "Cost optimization",
                f"Operating expenses increased by {alert.get('change_pct')}% versus the comparison period.",
                {
                    "current_value": alert.get("current_value"),
                    "baseline_value": alert.get("baseline_value"),
                    "threshold": alert.get("threshold"),
                },
                "Review the largest expense categories and confirm which increases are recurring.",
                "May reduce avoidable cost growth; not guaranteed.",
                alert.get("severity", "warning").title(),
                "High",
                "enterprise_alerts",
            )

    priority_order = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    recommendations.sort(key=lambda r: priority_order.get(r["priority"], 9))

    declining_revenue = [
        a for a in alerts_data.get("alerts", []) if a.get("type") in ("revenue_drop", "revenue_below_threshold")
    ]
    return {
        "period": {"start": effective.start_date.isoformat(), "end": effective.end_date.isoformat()},
        "recommendations": recommendations,
        "count": len(recommendations),
        "declining_revenue": declining_revenue,
        "profitable_products": profitable_products,
        "underperforming_locations": underperforming_locations,
        "data_limitations": [
            "Recommendations are based only on data available in the VentureX database.",
            "Financial impact is not guaranteed where the data cannot quantify it.",
        ],
    }


# ---------------------------------------------------------------------------
# 3. Predictive Business Intelligence
# ---------------------------------------------------------------------------

def _forecast_monthly_series(series: pd.Series, periods: int) -> Dict[str, Any]:
    if len(series) < 3:
        return {"status": "not_ready", "reason": "At least 3 monthly points are required."}
    name = best_model(series)
    metrics = evaluate_models(series)
    prediction, bounds = forecast(series, periods, name)
    lower, upper = bounds if isinstance(bounds, tuple) else (bounds, bounds)
    return {
        "status": "ready",
        "model": name,
        "metrics": {
            "mae": round(metrics[name]["mae"], 4),
            "rmse": round(metrics[name]["rmse"], 4),
            "mape": round(metrics[name]["mape"], 4) if metrics[name]["mape"] == metrics[name]["mape"] else None,
        },
        "predictions": [
            {
                "value": round(float(prediction[i]), 2),
                "lower_bound": round(max(0.0, float(lower[i])), 2),
                "upper_bound": round(float(upper[i]), 2),
            }
            for i in range(len(prediction))
        ],
    }


def forecasts(db: Session, horizon_days: int = 30) -> Dict[str, Any]:
    ml_service.ensure_models(db)
    periods = max(1, round(horizon_days / 30))

    sales = predict_sales(db, horizon=horizon_days)
    try:
        churn = predict_churn(db, horizon_days=min(horizon_days, 365))
    except Exception as exc:
        churn = {"status": "unavailable", "reason": f"Churn prediction unavailable: {exc.__class__.__name__}"}
    try:
        demand = predict_demand(db, horizon=min(horizon_days, 30))
    except Exception as exc:
        demand = {"status": "unavailable", "reason": f"Demand forecast unavailable: {exc.__class__.__name__}"}

    # Profitability forecast: monthly gross profit (revenue - COGS) from actual data.
    profitability: Dict[str, Any]
    try:
        rev_points = revenue_series(db, Filters(), "month")
        cogs_by_month = monthly_cogs(db, Filters())
        months = [p["period"] for p in rev_points]
        profit_values = [
            float(p["revenue"] or 0.0) - float(cogs_by_month.get(str(p["period"]), 0.0) or 0.0)
            for p in rev_points
        ]
        if len(profit_values) >= 3:
            history = [
                {"month": month, "gross_profit": round(value, 2)}
                for month, value in zip(months, profit_values)
            ]
            series = pd.Series(profit_values, dtype=float)
            fc = _forecast_monthly_series(series, periods)
            if fc["status"] == "ready":
                last_month = pd.Period(months[-1], freq="M")
                forecast_rows = []
                for i, point in enumerate(fc["predictions"], start=1):
                    forecast_rows.append(
                        {"month": str(last_month + i), **point}
                    )
                fc["forecast"] = forecast_rows
                fc["note"] = (
                    "Gross profit forecast uses monthly revenue minus COGS from actual records. "
                    "Net profit is not forecast because operating expense records do not cover the order period."
                    if (finance_service.summary(db, _effective(db, Filters())).get("expense_data_status") == "unavailable")
                    else "Gross profit forecast uses monthly revenue minus COGS."
                )
            profitability = {"status": fc["status"], "history": history, **fc}
        else:
            profitability = {"status": "not_ready", "reason": "Insufficient monthly profit history for a forecast.", "history": []}
    except Exception as exc:
        profitability = {"status": "unavailable", "reason": f"Profitability forecast unavailable: {exc.__class__.__name__}"}

    # Expense trend forecast from all recorded expenses.
    expense_trend: Dict[str, Any]
    try:
        rows = db.execute(select(Expense).order_by(Expense.expense_date)).scalars().all()
        by_month: Dict[str, float] = {}
        for row in rows:
            key = str(row.expense_date)[:7]
            by_month[key] = by_month.get(key, 0.0) + float(row.amount or 0.0)
        months = sorted(by_month)
        if len(months) >= 3:
            values = [by_month[m] for m in months]
            series = pd.Series(values, dtype=float)
            fc = _forecast_monthly_series(series, periods)
            if fc["status"] == "ready":
                last_month = pd.Period(months[-1], freq="M")
                fc["forecast"] = [
                    {"month": str(last_month + i), **point}
                    for i, point in enumerate(fc["predictions"], start=1)
                ]
                fc["note"] = (
                    "Expense trend uses all recorded operating expense months. "
                    "These records may not overlap the selected order period."
                )
            expense_trend = {
                "status": fc["status"],
                "available_from": months[0],
                "available_to": months[-1],
                "history": [{"month": m, "expenses": round(by_month[m], 2)} for m in months],
                **fc,
            }
        else:
            expense_trend = {
                "status": "unavailable",
                "reason": "At least 3 months of expense records are required.",
                "history": [],
            }
    except Exception as exc:
        expense_trend = {"status": "unavailable", "reason": f"Expense trend unavailable: {exc.__class__.__name__}", "history": []}

    forecast_total = sum(float(f.get("predicted_revenue") or 0.0) for f in sales.get("forecasts", []))
    history = sales.get("historical") or []
    historical_total = sum(float(h.get("revenue") or 0.0) for h in history)
    historical_days = len(history)
    expected_history_total = (
        historical_total / historical_days * len(sales.get("forecasts", []))
        if historical_days and sales.get("forecasts")
        else None
    )

    return {
        "horizon_days": horizon_days,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "revenue_forecast": sales,
        "sales_forecast": {
            "status": sales.get("status"),
            "horizon_days": sales.get("horizon_days"),
            "model": sales.get("model"),
            "model_version": sales.get("model_version"),
            "forecast_total": round(forecast_total, 2) if sales.get("forecasts") else None,
            "historical_total": round(historical_total, 2) if history else None,
            "historical_days": historical_days,
            "expected_for_horizon_from_history": round(expected_history_total, 2) if expected_history_total is not None else None,
            "forecasts": sales.get("forecasts", []),
            "actual_vs_predicted": sales.get("actual_vs_predicted", []),
            "metrics": sales.get("metrics"),
            "output_type": sales.get("output_type"),
            "data_limitations": sales.get("data_limitations", []),
        },
        "churn_prediction": churn,
        "demand_forecast": demand,
        "profitability_forecast": profitability,
        "expense_trend_prediction": expense_trend,
        "comparison_note": "Predicted values are model estimates. Actual history and prediction accuracy are shown so they are not confused with actual performance.",
    }


# ---------------------------------------------------------------------------
# 4. Automated Business Alerts and configuration
# ---------------------------------------------------------------------------

DEFAULT_ALERT_CONFIG: Dict[str, Any] = {
    "thresholds": {
        "revenue_drop_pct": 10.0,
        "expense_increase_pct": 20.0,
        "retention_decline_pct": 10.0,
        "sales_drop_pct": 10.0,
        "product_sales_drop_pct": 25.0,
        "margin_drop_pp": 5.0,
        "customer_activity_drop_pct": 10.0,
        "marketing_roi_target": 100.0,
        "inventory_shortage_days": 7.0,
    },
    "notifications": {
        "in_app": True,
        "email": False,
        "email_recipients": "",
        "minimum_severity": "info",
    },
}


def _copy_alert_config(config: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "thresholds": dict(config.get("thresholds", DEFAULT_ALERT_CONFIG["thresholds"])),
        "notifications": dict(config.get("notifications", DEFAULT_ALERT_CONFIG["notifications"])),
    }


def get_alert_config(db: Session) -> Dict[str, Any]:
    row = db.get(AppSetting, ALERT_CONFIG_KEY)
    if row is None:
        return _copy_alert_config(DEFAULT_ALERT_CONFIG)
    try:
        import json
        stored = json.loads(row.value)
        if not isinstance(stored, dict):
            return _copy_alert_config(DEFAULT_ALERT_CONFIG)
        merged = _copy_alert_config(DEFAULT_ALERT_CONFIG)
        for key in ("thresholds", "notifications"):
            if isinstance(stored.get(key), dict):
                merged[key].update(stored[key])
        return merged
    except Exception:
        return _copy_alert_config(DEFAULT_ALERT_CONFIG)


def save_alert_config(db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    threshold_ranges = {
        "revenue_drop_pct": (0, 100),
        "expense_increase_pct": (0, 1000),
        "retention_decline_pct": (0, 100),
        "sales_drop_pct": (0, 100),
        "product_sales_drop_pct": (0, 100),
        "margin_drop_pp": (0, 100),
        "customer_activity_drop_pct": (0, 100),
        "marketing_roi_target": (-100, 10000),
        "inventory_shortage_days": (1, 365),
    }
    current = get_alert_config(db)
    incoming_thresholds = payload.get("thresholds") or {}
    incoming_notifications = payload.get("notifications") or {}
    if not isinstance(incoming_thresholds, dict) or not isinstance(incoming_notifications, dict):
        raise ValueError("thresholds and notifications must be objects.")
    for key, value in incoming_thresholds.items():
        if key not in threshold_ranges:
            raise ValueError(f"Unknown alert threshold: {key}")
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"Threshold '{key}' must be a number.")
        low, high = threshold_ranges[key]
        if number < low or number > high:
            raise ValueError(f"Threshold '{key}' must be between {low} and {high}.")
        current["thresholds"][key] = number
    if "in_app" in incoming_notifications:
        current["notifications"]["in_app"] = bool(incoming_notifications["in_app"])
    if "email" in incoming_notifications:
        current["notifications"]["email"] = bool(incoming_notifications["email"])
    if "email_recipients" in incoming_notifications:
        current["notifications"]["email_recipients"] = str(incoming_notifications["email_recipients"] or "")[:500]
    if "minimum_severity" in incoming_notifications:
        severity = str(incoming_notifications["minimum_severity"]).lower()
        if severity not in ("info", "warning", "critical"):
            raise ValueError("minimum_severity must be info, warning or critical.")
        current["notifications"]["minimum_severity"] = severity
    import json
    now = datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
    row = db.get(AppSetting, ALERT_CONFIG_KEY)
    if row is None:
        db.add(AppSetting(key=ALERT_CONFIG_KEY, value=json.dumps(current), updated_at=now))
    else:
        row.value = json.dumps(current)
        row.updated_at = now
    db.commit()
    return current


def enterprise_alerts(db: Session, filters: Filters, config: Dict[str, Any]) -> Dict[str, Any]:
    effective = _effective(db, filters)
    thresholds = config.get("thresholds", DEFAULT_ALERT_CONFIG["thresholds"])
    base = bi.alerts(
        db,
        effective,
        revenue_drop_pct=float(thresholds.get("revenue_drop_pct", 10)),
        margin_drop_pp=float(thresholds.get("margin_drop_pp", 5)),
        product_drop_pct=float(thresholds.get("product_sales_drop_pct", 25)),
        customer_drop_pct=float(thresholds.get("customer_activity_drop_pct", 10)),
        marketing_roi_target=float(thresholds.get("marketing_roi_target", 100)),
    )
    alerts_list = list(base.get("alerts", []))
    unavailable: List[Dict[str, Any]] = []

    measured, baseline, _basis = bi.comparison_filters(db, effective)
    current_fin = finance_service.summary(db, measured)
    baseline_fin = finance_service.summary(db, baseline)
    current_exp = current_fin.get("operating_expenses")
    baseline_exp = baseline_fin.get("operating_expenses")
    if current_exp is not None and baseline_exp is not None and baseline_exp > 0:
        change_pct = _pct_change(current_exp, baseline_exp)
        if change_pct is not None and change_pct >= float(thresholds.get("expense_increase_pct", 20)):
            alerts_list.append(
                {
                    "id": "expense-increase",
                    "severity": "warning",
                    "type": "expense_increase",
                    "metric": "operating_expenses",
                    "affected_entity": "Company",
                    "current_value": round(float(current_exp), 2),
                    "baseline_value": round(float(baseline_exp), 2),
                    "threshold": f"+{thresholds.get('expense_increase_pct', 20)}%",
                    "change_pct": change_pct,
                    "date": (measured.end_date or effective.end_date).isoformat(),
                    "suggested_action": "Review the largest expense categories and confirm which increases are recurring.",
                }
            )
    else:
        unavailable.append(
            {
                "type": "expense_increase",
                "label": "Unusual expense increase",
                "status": "unavailable",
                "reason": "Operating expense records do not cover enough of the selected and comparison periods.",
            }
        )

    current_customers = customer_service.summary(db, measured)
    baseline_customers = customer_service.summary(db, baseline)
    current_retention = current_customers.get("retention_rate_pct")
    baseline_retention = baseline_customers.get("retention_rate_pct")
    if current_retention is not None and baseline_retention is not None and baseline_retention > 0:
        retention_change = _pct_change(current_retention, baseline_retention)
        if retention_change is not None and retention_change <= -abs(float(thresholds.get("retention_decline_pct", 10))):
            alerts_list.append(
                {
                    "id": "retention-decline",
                    "severity": "warning",
                    "type": "retention_decline",
                    "metric": "retention_rate_pct",
                    "affected_entity": "Company",
                    "current_value": current_retention,
                    "baseline_value": baseline_retention,
                    "threshold": f"-{thresholds.get('retention_decline_pct', 10)}%",
                    "change_pct": retention_change,
                    "date": (measured.end_date or effective.end_date).isoformat(),
                    "suggested_action": "Review churn drivers and launch targeted retention campaigns for at-risk customers.",
                }
            )

    # Sales performance deterioration: orders and AOV versus the comparison period.
    current_rev = revenue_service.summary(db, measured)
    baseline_prev = current_rev.get("previous_period") or {}
    order_change = _pct_change(current_rev.get("total_orders"), baseline_prev.get("orders"))
    aov_change = _pct_change(current_rev.get("avg_order_value"), baseline_prev.get("avg_order_value"))
    sales_threshold = -abs(float(thresholds.get("sales_drop_pct", 10)))
    if (order_change is not None and order_change <= sales_threshold) or (
        aov_change is not None and aov_change <= sales_threshold
    ):
        alerts_list.append(
            {
                "id": "sales-deterioration",
                "severity": "warning",
                "type": "sales_performance_deterioration",
                "metric": "sales_performance",
                "affected_entity": "Company",
                "current_value": {"orders": current_rev.get("total_orders"), "average_order_value": current_rev.get("avg_order_value")},
                "baseline_value": {"orders": baseline_prev.get("orders"), "average_order_value": baseline_prev.get("avg_order_value")},
                "threshold": f"-{thresholds.get('sales_drop_pct', 10)}%",
                "change_pct": order_change if order_change is not None and order_change <= sales_threshold else aov_change,
                "date": (measured.end_date or effective.end_date).isoformat(),
                "suggested_action": "Review conversion, pricing and product mix in the weakest cities and categories.",
            }
        )

    unavailable.append(
        {
            "type": "inventory_shortage",
            "label": "Inventory shortages",
            "status": "unavailable",
            "reason": "Inventory stock levels are not tracked in the VentureX database.",
        }
    )

    # Apply minimum severity filter only when severity ordering is available.
    order = {"info": 0, "warning": 1, "critical": 2}
    minimum = str(config.get("notifications", {}).get("minimum_severity", "info")).lower()
    if minimum in order:
        alerts_list = [
            a for a in alerts_list
            if order.get(str(a.get("severity", "info")).lower(), 0) >= order[minimum]
        ]

    return {
        "period": base.get("period"),
        "alerts": alerts_list,
        "count": len(alerts_list),
        "unavailable": unavailable,
        "config": config,
        "thresholds": thresholds,
    }


# ---------------------------------------------------------------------------
# 5. Simulation support is in decision_intelligence_service.simulate.
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# 6. Advanced Business Comparison
# ---------------------------------------------------------------------------

def comparisons(
    db: Session,
    filters: Filters,
    kind: str = "period",
    left: Optional[str] = None,
    right: Optional[str] = None,
    horizon_days: int = 30,
) -> Dict[str, Any]:
    effective = _effective(db, filters)
    result: Dict[str, Any] = {
        "kind": kind,
        "period": {"start": effective.start_date.isoformat(), "end": effective.end_date.isoformat()},
        "options": {},
    }
    if kind == "period":
        result["comparison"] = bi.comparisons(db, effective)
    elif kind == "city":
        cities = bi._city_totals(db, effective)
        city_options = [
            {"id": c["city_id"], "name": c["city"], "revenue": c.get("revenue")}
            for c in cities
        ]
        result["options"]["cities"] = city_options
        by_id = {str(c["id"]): c for c in city_options}
        left_city = str(left) if left is not None and str(left) in by_id else (
            str(city_options[0]["id"]) if city_options else None
        )
        right_options = [c for c in city_options if str(c["id"]) != left_city]
        right_city = (
            str(right)
            if right is not None and str(right) in by_id and str(right) != left_city
            else (str(right_options[0]["id"]) if right_options else None)
        )
        if left_city and right_city:
            city_comparison = bi.comparisons(
                db,
                effective,
                left_city_id=int(left_city),
                right_city_id=int(right_city),
            ).get("city_comparison")
        else:
            city_comparison = None
        result["comparison"] = city_comparison or bi.comparisons(db, effective).get("top_city_comparison")
        result["selection"] = {"left": left_city, "right": right_city}
    elif kind == "product":
        _, products = product_service._products(db, effective)
        result["options"]["products"] = [
            {"id": p["product_id"], "name": p["name"], "revenue": p.get("revenue")}
            for p in sorted(products, key=lambda x: x.get("revenue") or 0, reverse=True)
        ]
        by_id = {p["product_id"]: p for p in products}
        left_product = left if left in by_id else (result["options"]["products"][0]["id"] if len(result["options"]["products"]) >= 1 else None)
        right_options = [p for p in result["options"]["products"] if p["id"] != left_product]
        right_product = right if right in by_id and right != left_product else (right_options[0]["id"] if right_options else None)
        left_data = by_id.get(left_product) if left_product else None
        right_data = by_id.get(right_product) if right_product else None
        if left_data and right_data:
            result["comparison"] = _compare_entities(left_data, right_data, "product", "name", ["revenue", "units", "orders", "gross_profit", "gross_margin_pct"])
        result["selection"] = {"left": left_product, "right": right_product}
    elif kind == "campaign":
        campaigns = marketing_service.campaigns(db, effective).get("campaigns", [])
        result["options"]["campaigns"] = [
            {"id": c["campaign_id"], "name": c["name"], "attributed_revenue": c.get("attributed_revenue")}
            for c in sorted(campaigns, key=lambda x: x.get("attributed_revenue") or 0, reverse=True)
        ]
        by_id = {c["campaign_id"]: c for c in campaigns}
        left_campaign = left if left in by_id else (result["options"]["campaigns"][0]["id"] if len(result["options"]["campaigns"]) >= 1 else None)
        right_options = [c for c in result["options"]["campaigns"] if c["id"] != left_campaign]
        right_campaign = right if right in by_id and right != left_campaign else (right_options[0]["id"] if right_options else None)
        left_data = by_id.get(left_campaign) if left_campaign else None
        right_data = by_id.get(right_campaign) if right_campaign else None
        if left_data and right_data:
            result["comparison"] = _compare_entities(left_data, right_data, "campaign", "name", ["spend", "attributed_revenue", "attributed_orders", "roi_pct", "cac", "ctr_pct", "conversion_rate_pct"])
        result["selection"] = {"left": left_campaign, "right": right_campaign}
    elif kind == "actual_vs_predicted":
        ml_service.ensure_models(db)
        forecast_data = predict_sales(db, horizon=horizon_days)
        result["horizon_days"] = horizon_days
        result["comparison"] = {
            "model": forecast_data.get("model"),
            "metrics": forecast_data.get("metrics"),
            "actual_vs_predicted": forecast_data.get("actual_vs_predicted", []),
            "forecast": forecast_data.get("forecasts", []),
            "evaluation": forecast_data.get("evaluation"),
            "data_limitations": forecast_data.get("data_limitations", []),
            "note": "Backtest rows compare actual daily revenue with model predictions. Forward rows are estimates.",
        }
    else:
        raise ValueError("Unsupported comparison type. Use period, product, city, campaign or actual_vs_predicted.")
    return result


def _compare_entities(left: Dict[str, Any], right: Dict[str, Any], entity_type: str, name_key: str, metrics: List[str]) -> Dict[str, Any]:
    metric_blocks = {}
    for metric in metrics:
        left_val = left.get(metric)
        right_val = right.get(metric)
        change = None
        pct = None
        if isinstance(left_val, (int, float)) and isinstance(right_val, (int, float)):
            change = round(float(left_val) - float(right_val), 2)
            pct = _pct_change(float(left_val), float(right_val))
        metric_blocks[metric] = {
            "left": left_val,
            "right": right_val,
            "absolute_change": change,
            "percentage_change": pct,
            "trend": "higher" if change is not None and change > 0 else "lower" if change is not None and change < 0 else "equal" if change == 0 else "unavailable",
        }
    return {
        "entity_type": entity_type,
        "left": {"name": left.get(name_key) or left.get("product_id") or left.get("campaign_id"), "raw": left},
        "right": {"name": right.get(name_key) or right.get("product_id") or right.get("campaign_id"), "raw": right},
        "metrics": metric_blocks,
    }


def comparison_csv(data: Dict[str, Any]) -> str:
    import csv
    import io

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["VentureX Comparison Export"])
    writer.writerow(["Type", data.get("kind")])
    period = data.get("period") or {}
    writer.writerow(["Period", f"{period.get('start')} to {period.get('end')}"])
    writer.writerow([])
    comparison = data.get("comparison") or {}
    if data.get("kind") in ("product", "campaign", "city") and isinstance(comparison.get("metrics"), dict):
        left_name = (comparison.get("left") or {}).get("name")
        right_name = (comparison.get("right") or {}).get("name")
        writer.writerow(["Metric", left_name, right_name, "Absolute change", "Percentage change"])
        for metric, block in comparison["metrics"].items():
            if isinstance(block, dict) and "left" in block:
                writer.writerow([metric, block.get("left"), block.get("right"), block.get("absolute_change"), block.get("percentage_change")])
    else:
        def flatten(prefix: str, value: Any) -> None:
            if isinstance(value, dict):
                for k, v in value.items():
                    flatten(f"{prefix}.{k}" if prefix else str(k), v)
            elif isinstance(value, list):
                writer.writerow([prefix, f"{len(value)} item(s)"])
                for item in value[:100]:
                    writer.writerow([prefix, item])
            else:
                writer.writerow([prefix, value])
        flatten("comparison", comparison)
    return output.getvalue()
