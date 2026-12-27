"""Grounded business AI assistant."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.sa_models import City, Customer, Order, OrderItem, Product


def _period() -> Dict[str, str]:
    return {"start": "all available data", "end": date.today().isoformat()}


def answer_question(db: Session, question: str) -> Dict[str, Any]:
    q = question.lower()
    evidence: List[str] = []
    metrics: Dict[str, Any] = {}

    total_revenue = db.execute(
        select(func.coalesce(func.sum(Order.order_value), 0.0)).where(Order.status == "completed", Order.is_return == 0)
    ).scalar_one()
    total_orders = db.execute(
        select(func.count(Order.id)).where(Order.status == "completed", Order.is_return == 0)
    ).scalar_one()
    total_customers = db.execute(select(func.count(Customer.id))).scalar_one()
    metrics["total_revenue"] = round(float(total_revenue or 0), 2)
    metrics["completed_orders"] = int(total_orders or 0)
    metrics["customers"] = int(total_customers or 0)
    evidence.append("Revenue is the sum of completed, non-returned orders.")

    if "product" in q and ("profit" in q or "highest" in q):
        rows = db.execute(
            select(Product.name, func.sum(OrderItem.line_value).label("rev"), func.sum(OrderItem.line_cost).label("cost"))
            .join(OrderItem, OrderItem.product_id == Product.product_id)
            .group_by(Product.product_id)
            .order_by(func.sum(OrderItem.line_value).desc())
            .limit(5)
        ).all()
        top = rows[0] if rows else None
        if top:
            metrics["top_product"] = top[0]
            metrics["top_product_revenue"] = round(float(top[1] or 0), 2)
            metrics["top_product_cost"] = round(float(top[2] or 0), 2)
            evidence.append("Top product selected by revenue.")
        answer = f"Top product by revenue is {metrics.get('top_product')} with revenue {metrics.get('top_product_revenue')}."

    elif "city" in q and ("best" in q or "sales" in q or "performance" in q):
        rows = db.execute(
            select(City.name, func.sum(Order.order_value).label("rev"))
            .join(Order, Order.city_id == City.id)
            .where(Order.status == "completed", Order.is_return == 0)
            .group_by(City.id)
            .order_by(func.sum(Order.order_value).desc())
            .limit(5)
        ).all()
        top = rows[0] if rows else None
        if top:
            metrics["top_city"] = top[0]
            metrics["top_city_revenue"] = round(float(top[1] or 0), 2)
            evidence.append("Top city selected by completed order value.")
        answer = f"Top city by revenue is {metrics.get('top_city')} with revenue {metrics.get('top_city_revenue')}."

    elif "customer" in q and ("risk" in q or "churn" in q or "leave" in q):
        # Simple heuristic: customers with no order in last 90 days.
        from datetime import timedelta
        cutoff = (datetime.now().date() - timedelta(days=90)).isoformat()
        at_risk = db.execute(
            select(func.count(Customer.id)).where(Customer.customer_id.notin_(select(Order.customer_id).where(Order.order_date >= cutoff)))
        ).scalar_one()
        metrics["at_risk_customers"] = int(at_risk or 0)
        evidence.append("Customers with no completed order in the last 90 days are counted as at risk.")
        answer = f"{metrics['at_risk_customers']} customers have had no order in the last 90 days."

    elif "revenue" in q and ("decrease" in q or "drop" in q or "why" in q):
        answer = (
            f"Total revenue is {metrics['total_revenue']} from {metrics['completed_orders']} completed orders. "
            "Revenue changes can be reviewed by city, category and product. Use filters to compare periods."
        )
        evidence.append("No period-over-period comparison is included unless dates are provided.")

    else:
        answer = (
            f"VentureX has {metrics['customers']} customers, {metrics['completed_orders']} completed orders, "
            f"and total revenue of {metrics['total_revenue']}. Ask about products, cities, customers or revenue."
        )

    return {
        "question": question,
        "answer": answer,
        "metrics": metrics,
        "evidence": evidence,
        "period": _period(),
        "note": "AI suggestions are generated from rules over actual database values. No paid AI service is required.",
    }


def detect_anomalies(db: Session) -> Dict[str, Any]:
    rows = db.execute(
        select(Order.order_date, func.sum(Order.order_value))
        .where(Order.status == "completed", Order.is_return == 0)
        .group_by(Order.order_date)
        .order_by(Order.order_date)
    ).all()
    values = [float(r[1] or 0) for r in rows]
    if len(values) < 5:
        return {"anomalies": [], "note": "Not enough daily data for anomaly detection."}
    mean = sum(values) / len(values)
    variance = sum((v - mean) ** 2 for v in values) / len(values)
    std = variance ** 0.5
    anomalies = []
    for row, value in zip(rows, values):
        if std > 0 and abs(value - mean) > 2 * std:
            anomalies.append(
                {
                    "date": row[0],
                    "value": round(value, 2),
                    "severity": "high" if abs(value - mean) > 3 * std else "medium",
                    "type": "revenue_spike" if value > mean else "revenue_drop",
                    "evidence": f"Daily revenue {round(value,2)} is {round((value-mean)/std,2)} standard deviations from the mean {round(mean,2)}.",
                }
            )
    return {"anomalies": anomalies, "mean_daily_revenue": round(mean, 2), "std_daily_revenue": round(std, 2)}