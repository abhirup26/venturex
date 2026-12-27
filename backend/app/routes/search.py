"""Global search across customers, products, orders, recommendations, reports and cities."""

from typing import Any, Dict, List
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import envelope, get_db
from app.database.sa_models import City, Customer, Order, Product, Recommendation
from app.services import reports_service
from app.services import decision_intelligence_service as di
from app.services import customer_service, finance_service, revenue_service
from app.services.filters import Filters

router = APIRouter(tags=["search"])


def _needle(value: str) -> str:
    return f"%{value.lower()}%"


@router.get("/search", summary="Global search")
def global_search(
    q: str = Query("", description="Search text (minimum 2 characters)."),
    limit: int = Query(5, ge=1, le=20, description="Maximum results per group."),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    raw_query = (q or "").strip()
    if len(raw_query) < 2:
        return envelope(
            {"query": raw_query, "groups": [], "total": 0, "min_query_length": 2},
            meta={"note": "Type at least 2 characters to search."},
        )

    needle = _needle(raw_query)
    groups: List[Dict[str, Any]] = []

    # Customers
    customer_rows = db.execute(
        select(Customer.customer_id, Customer.name, Customer.email, City.name)
        .join(City, City.id == Customer.city_id, isouter=True)
        .where(
            or_(
                func.lower(Customer.name).like(needle),
                func.lower(Customer.email).like(needle),
                func.lower(Customer.customer_id).like(needle),
            )
        )
        .order_by(Customer.name)
        .limit(limit)
    ).all()
    if customer_rows:
        groups.append(
            {
                "kind": "customers",
                "label": "Customers",
                "results": [
                    {
                        "id": str(customer_id),
                        "title": name,
                        "subtitle": " · ".join(
                            part for part in [str(customer_id), city or "", email or ""] if part
                        ),
                        "route": f"/customers?customer={quote(str(customer_id), safe='')}",
                    }
                    for customer_id, name, email, city in customer_rows
                ],
            }
        )

    # Products
    product_rows = db.execute(
        select(Product.product_id, Product.name, Product.category)
        .where(
            or_(
                func.lower(Product.name).like(needle),
                func.lower(Product.product_id).like(needle),
                func.lower(Product.category).like(needle),
            )
        )
        .order_by(Product.name)
        .limit(limit)
    ).all()
    if product_rows:
        groups.append(
            {
                "kind": "products",
                "label": "Products",
                "results": [
                    {
                        "id": str(product_id),
                        "title": name,
                        "subtitle": f"{product_id} · {category}",
                        "route": f"/products?search={quote(str(product_id), safe='')}",
                    }
                    for product_id, name, category in product_rows
                ],
            }
        )

    # Orders
    order_rows = db.execute(
        select(
            Order.order_id,
            Order.customer_id,
            Customer.name,
            Order.order_date,
            Order.order_value,
            Order.status,
        )
        .join(Customer, Customer.customer_id == Order.customer_id, isouter=True)
        .where(
            or_(
                func.lower(Order.order_id).like(needle),
                func.lower(Order.customer_id).like(needle),
                func.lower(Customer.name).like(needle),
                func.lower(Order.status).like(needle),
            )
        )
        .order_by(Order.order_date.desc())
        .limit(limit)
    ).all()
    if order_rows:
        groups.append(
            {
                "kind": "orders",
                "label": "Orders",
                "results": [
                    {
                        "id": str(order_id),
                        "title": f"Order {order_id}",
                        "subtitle": (
                            f"{customer_name or customer_id} · {str(order_date)[:10]} · "
                            f"{status} · ₹{float(order_value or 0):,.0f}"
                        ),
                        "route": (
                            f"/customers?customer={quote(str(customer_id), safe='')}"
                            f"&order={quote(str(order_id), safe='')}"
                        ),
                    }
                    for order_id, customer_id, customer_name, order_date, order_value, status in order_rows
                ],
            }
        )

    # Recommendations
    rec_rows = db.execute(
        select(Recommendation.id, Recommendation.title, Recommendation.category, Recommendation.priority, Recommendation.status)
        .where(
            or_(
                func.lower(Recommendation.title).like(needle),
                func.lower(Recommendation.description).like(needle),
                func.lower(Recommendation.id).like(needle),
                func.lower(Recommendation.category).like(needle),
            )
        )
        .order_by(Recommendation.overall_score.desc())
        .limit(limit)
    ).all()
    if rec_rows:
        groups.append(
            {
                "kind": "recommendations",
                "label": "Recommendations",
                "results": [
                    {
                        "id": str(rec_id),
                        "title": title,
                        "subtitle": f"{category} · {priority} · {status}",
                        "route": f"/recommendations?search={quote(str(rec_id), safe='')}",
                    }
                    for rec_id, title, category, priority, status in rec_rows
                ],
            }
        )

    # Reports (in-memory generation history)
    history = reports_service.get_history().get("reports", [])
    report_matches = [
        item
        for item in history
        if raw_query.lower()
        in " ".join(
            str(item.get(field) or "")
            for field in ("report_id", "report_name", "report_type", "export_format")
        ).lower()
    ][:limit]
    if report_matches:
        groups.append(
            {
                "kind": "reports",
                "label": "Reports",
                "results": [
                    {
                        "id": str(item["report_id"]),
                        "title": item["report_name"],
                        "subtitle": f"{item['report_type']} · {item['export_format'].upper()} · {str(item['generated_at'])[:10]}",
                        "route": f"/reports?tab=history&search={quote(str(item['report_name']), safe='')}",
                    }
                    for item in report_matches
                ],
            }
        )

    # Cities
    city_rows = db.execute(
        select(City.id, City.name, City.state)
        .where(
            or_(
                func.lower(City.name).like(needle),
                func.lower(City.state).like(needle),
                func.lower(City.city_id).like(needle),
            )
        )
        .order_by(City.name)
        .limit(limit)
    ).all()
    if city_rows:
        groups.append(
            {
                "kind": "cities",
                "label": "Cities",
                "results": [
                    {
                        "id": str(city_db_id),
                        "title": name,
                        "subtitle": f"{state} · city_id {city_db_id}",
                        "route": f"/expansion?section=ranking&city={city_db_id}",
                    }
                    for city_db_id, name, state in city_rows
                ],
            }
        )

    # Business metrics computed from the default full window.
    try:
        default_filters = Filters()
        revenue = revenue_service.summary(db, default_filters)
        finance = finance_service.summary(db, default_filters)
        customers = customer_service.summary(db, default_filters)
        metrics = [
            ("Net revenue", revenue.get("total_revenue"), "/revenue"),
            ("Revenue growth", revenue.get("revenue_growth_pct"), "/revenue"),
            ("Total orders", revenue.get("total_orders"), "/revenue"),
            ("Average order value", revenue.get("avg_order_value"), "/revenue"),
            ("Gross profit", finance.get("gross_profit"), "/financial"),
            ("Gross margin", finance.get("gross_margin_pct"), "/financial"),
            ("Net profit", finance.get("net_profit"), "/financial"),
            ("Contribution profit", finance.get("contribution_profit"), "/financial"),
            ("Total customers", customers.get("total_customers"), "/customers"),
            ("Active customers", customers.get("active_customers"), "/customers"),
            ("Retention rate", customers.get("retention_rate_pct"), "/customers"),
            ("Repeat purchase rate", customers.get("repeat_purchase_rate_pct"), "/customers"),
        ]
        metric_matches = [
            {
                "id": label,
                "title": label,
                "subtitle": (
                    "Not available for this period"
                    if value is None
                    else f"{float(value):,.2f}"
                ),
                "route": route,
            }
            for label, value, route in metrics
            if raw_query.lower() in label.lower()
        ][:limit]
        if metric_matches:
            groups.append(
                {
                    "kind": "metrics",
                    "label": "Business metrics",
                    "results": metric_matches,
                }
            )
    except Exception:
        pass

    # AI business insights and recommendations.
    try:
        insight_data = di.smart_recommendations(db, Filters(), limit=50)
        insight_matches = [
            {
                "id": str(rec.get("id")),
                "title": rec.get("title"),
                "subtitle": f"{rec.get('category', 'General')} · {rec.get('priority', 'Medium')}",
                "route": "/decision-intelligence",
            }
            for rec in insight_data.get("recommendations", [])
            if raw_query.lower()
            in " ".join(
                str(rec.get(field) or "")
                for field in ("id", "title", "category", "what_is_happening", "recommended_action")
            ).lower()
        ][:limit]
        if insight_matches:
            groups.append(
                {
                    "kind": "insights",
                    "label": "Business insights",
                    "results": insight_matches,
                }
            )
    except Exception:
        pass

    total = sum(len(group["results"]) for group in groups)
    return envelope(
        {"query": raw_query, "groups": groups, "total": total, "min_query_length": 2},
        meta={"searched": ["customers", "products", "orders", "recommendations", "reports", "cities", "metrics", "insights"]},
    )
