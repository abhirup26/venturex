"""Phase 5.1 decision intelligence: opportunities, recommendations, simulation and data quality."""

from __future__ import annotations

import time
from datetime import date
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.database.sa_models import (
    City,
    Customer,
    Expense,
    MarketingCampaign,
    Order,
    OrderItem,
    Product,
)
from app.ml import cache as ml_cache
from app.services.filters import Filters
from app.services.scope import (
    cogs_from_scope,
    data_range,
    order_scope,
    previous_period_filters,
    scope_subquery,
    totals_from_scope,
)
from app.utils.sql_compat import sql_date


_CACHE: Dict[str, Any] = {}
_CACHE_TTL_SECONDS = 60


def clear_cache() -> None:
    _CACHE.clear()


def _cache_key(prefix: str, filters: Filters, extra: str = "") -> str:
    return f"{prefix}:{filters.applied()}:{ml_cache._database_version()}:{extra}"


def _cache_get(key: str) -> Optional[Any]:
    item = _CACHE.get(key)
    if not item:
        return None
    timestamp, value = item
    if time.time() - timestamp > _CACHE_TTL_SECONDS:
        _CACHE.pop(key, None)
        return None
    return value


def _cache_set(key: str, value: Any) -> None:
    _CACHE[key] = (time.time(), value)


def _effective(filters: Filters, db: Session) -> Filters:
    start, end = data_range(db, filters)
    return filters.with_dates(start, end)


# ---------------------------------------------------------------------------
# Shared metric helpers
# ---------------------------------------------------------------------------


def _product_totals(db: Session, filters: Filters) -> Dict[str, Dict[str, Any]]:
    scope = scope_subquery(filters)
    stmt = (
        select(
            Product.product_id,
            Product.name,
            Product.category,
            Product.created_at,
            func.coalesce(func.sum(OrderItem.quantity), 0).label("qty"),
            func.coalesce(func.sum(OrderItem.line_value), 0.0).label("revenue"),
            func.count(func.distinct(OrderItem.order_id)).label("orders"),
        )
        .join(scope, scope.c.order_id == OrderItem.order_id)
        .join(Product, Product.product_id == OrderItem.product_id)
        .group_by(Product.product_id, Product.name, Product.category, Product.created_at)
    )
    if filters.category:
        stmt = stmt.where(Product.category == filters.category)
    rows = db.execute(stmt).all()
    result: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        result[str(row[0])] = {
            "product_id": str(row[0]),
            "name": row[1],
            "category": row[2],
            "created_at": row[3],
            "qty": int(row[4] or 0),
            "revenue": float(row[5] or 0.0),
            "orders": int(row[6] or 0),
        }
    return result


def _product_first_sale(db: Session) -> Dict[str, Optional[str]]:
    rows = db.execute(
        select(OrderItem.product_id, func.min(sql_date(Order.order_date)))
        .join(Order, Order.order_id == OrderItem.order_id)
        .group_by(OrderItem.product_id)
    ).all()
    return {str(row[0]): (str(row[1])[:10] if row[1] else None) for row in rows}


def _segment_totals(db: Session, filters: Filters) -> Dict[str, Dict[str, Any]]:
    scope = scope_subquery(filters)
    stmt = (
        select(
            Customer.segment,
            func.count(func.distinct(scope.c.customer_id)).label("customers"),
            func.coalesce(func.sum(scope.c.order_value), 0.0).label("revenue"),
            func.count(scope.c.order_id).label("orders"),
        )
        .select_from(scope)
        .join(Customer, Customer.customer_id == scope.c.customer_id)
        .group_by(Customer.segment)
    )
    rows = db.execute(stmt).all()
    result: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        segment = row[0] or "Unsegmented"
        result[segment] = {
            "segment": segment,
            "customers": int(row[1] or 0),
            "revenue": float(row[2] or 0.0),
            "orders": int(row[3] or 0),
        }
    return result


def _category_totals(db: Session, filters: Filters) -> Dict[str, Dict[str, Any]]:
    scope = scope_subquery(filters)
    stmt = (
        select(
            Product.category,
            func.coalesce(func.sum(OrderItem.quantity), 0).label("qty"),
            func.coalesce(func.sum(OrderItem.line_value), 0.0).label("revenue"),
            func.count(func.distinct(OrderItem.order_id)).label("orders"),
        )
        .join(scope, scope.c.order_id == OrderItem.order_id)
        .join(Product, Product.product_id == OrderItem.product_id)
        .group_by(Product.category)
    )
    rows = db.execute(stmt).all()
    result: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        result[str(row[0])] = {
            "category": str(row[0]),
            "qty": int(row[1] or 0),
            "revenue": float(row[2] or 0.0),
            "orders": int(row[3] or 0),
        }
    return result


def _repeat_customer_share(db: Session, filters: Filters) -> Dict[str, Any]:
    scope = scope_subquery(filters)
    rows = db.execute(
        select(scope.c.customer_id, func.count(scope.c.order_id).label("orders"))
        .select_from(scope)
        .group_by(scope.c.customer_id)
    ).all()
    total = len(rows)
    repeat = sum(1 for r in rows if int(r[1] or 0) > 1)
    return {
        "total_customers": total,
        "repeat_customers": repeat,
        "repeat_share_pct": round((repeat / total * 100.0), 2) if total else None,
    }


def _multi_category_order_share(db: Session, filters: Filters) -> Dict[str, Any]:
    scope = scope_subquery(filters)
    sub = (
        select(OrderItem.order_id, func.count(func.distinct(Product.category)).label("cat_count"))
        .join(scope, scope.c.order_id == OrderItem.order_id)
        .join(Product, Product.product_id == OrderItem.product_id)
        .group_by(OrderItem.order_id)
        .subquery("multi_cat")
    )
    total_orders = db.execute(select(func.count()).select_from(scope)).scalar() or 0
    multi = db.execute(select(func.count()).select_from(sub).where(sub.c.cat_count > 1)).scalar() or 0
    return {
        "total_orders": int(total_orders),
        "multi_category_orders": int(multi),
        "share_pct": round((int(multi) / int(total_orders) * 100.0), 2) if total_orders else None,
    }


def _priority_label(score: float) -> str:
    if score >= 80:
        return "Critical"
    if score >= 60:
        return "High"
    if score >= 40:
        return "Medium"
    return "Low"


# ---------------------------------------------------------------------------
# Opportunity detection
# ---------------------------------------------------------------------------


MIN_OBSERVATIONS = 5
MIN_GROWTH_PCT = 20.0


def opportunities(db: Session, filters: Filters, limit: int = 50, offset: int = 0) -> Dict[str, Any]:
    cache_key = _cache_key("opportunities", filters, f"{limit}:{offset}")
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    effective = _effective(filters, db)
    prev_filters, _, _ = previous_period_filters(db, effective)
    start, _ = data_range(db, effective)

    curr_products = _product_totals(db, effective)
    prev_products = _product_totals(db, prev_filters)
    first_sales = _product_first_sale(db)
    curr_categories = _category_totals(db, effective)
    prev_categories = _category_totals(db, prev_filters)
    curr_segments = _segment_totals(db, effective)
    prev_segments = _segment_totals(db, prev_filters)

    total_revenue = sum(p["revenue"] for p in curr_products.values()) or 0.0
    items: List[Dict[str, Any]] = []

    # 1. Genuine product demand growth, not missing-history false positives.
    for pid, curr in curr_products.items():
        prev = prev_products.get(pid, {"qty": 0, "revenue": 0.0, "orders": 0})
        prev_qty = int(prev.get("qty", 0) or 0)
        prev_orders = int(prev.get("orders", 0) or 0)
        curr_orders = int(curr.get("orders", 0) or 0)
        first_sale = first_sales.get(pid)

        if prev_qty >= MIN_OBSERVATIONS and curr["qty"] >= MIN_OBSERVATIONS:
            growth = (curr["qty"] - prev_qty) / prev_qty * 100.0
            if growth >= MIN_GROWTH_PCT:
                observations = min(prev_qty, curr["qty"])
                confidence = "High" if observations >= 20 else ("Medium" if observations >= 10 else "Low")
                score = min(90.0, 50.0 + growth * 0.4)
                items.append(
                    {
                        "id": f"product-demand-{pid}",
                        "type": "Product demand growth",
                        "title": f"Increasing demand: {curr['name']}",
                        "supporting_data": (
                            f"Quantity sold changed from {prev_qty} to {curr['qty']} ({growth:.1f}%). "
                            f"Previous observations: {prev_qty}; current observations: {curr['qty']}. "
                            f"Revenue in window: {curr['revenue']:.2f}."
                        ),
                        "business_impact": "Demand is rising; protecting availability can convert interest into revenue.",
                        "priority_score": round(score, 1),
                        "priority": _priority_label(score),
                        "confidence": confidence,
                        "evidence": {
                            "previous_quantity": prev_qty,
                            "current_quantity": curr["qty"],
                            "growth_pct": round(growth, 2),
                            "previous_orders": prev_orders,
                            "current_orders": curr_orders,
                        },
                        "recommended_action": "Increase inventory, review pricing and consider a targeted promotion for this product.",
                    }
                )
        elif prev_qty == 0 and curr["qty"] >= MIN_OBSERVATIONS:
            prev_total_orders = sum(p.get("orders", 0) for p in prev_products.values())
            # Only classify as genuinely new when a baseline window exists and the
            # product first appears in the current window.
            is_new_product = (
                prev_total_orders > 0
                and (first_sale is None or (start is not None and first_sale >= start.isoformat()))
            )
            if is_new_product:
                confidence = "Medium" if curr["qty"] >= 10 else "Low"
                score = 60.0
                items.append(
                    {
                        "id": f"product-new-{pid}",
                        "type": "New product demand",
                        "title": f"New product gaining traction: {curr['name']}",
                        "supporting_data": (
                            f"No prior sales before this window. Quantity sold: {curr['qty']}. "
                            f"Revenue in window: {curr['revenue']:.2f}."
                        ),
                        "business_impact": "A new product is generating demand and may justify expanded investment.",
                        "priority_score": score,
                        "priority": _priority_label(score),
                        "confidence": confidence,
                        "evidence": {
                            "previous_quantity": 0,
                            "current_quantity": curr["qty"],
                            "first_sale_date": first_sale,
                            "new_product": True,
                        },
                        "recommended_action": "Track early demand, ensure stock availability and gather customer feedback.",
                    }
                )
            # Products with missing intermittent history are intentionally excluded.

    # 2. Customer segments with growth potential.
    for segment, curr in curr_segments.items():
        prev = prev_segments.get(segment, {"revenue": 0.0, "customers": 0, "orders": 0})
        prev_revenue = float(prev.get("revenue", 0.0) or 0.0)
        prev_orders = int(prev.get("orders", 0) or 0)
        if prev_revenue > 0 and curr["orders"] >= MIN_OBSERVATIONS and prev_orders >= MIN_OBSERVATIONS:
            growth = (curr["revenue"] - prev_revenue) / prev_revenue * 100.0
            if growth >= MIN_GROWTH_PCT:
                score = min(85.0, 45.0 + growth * 0.4)
                items.append(
                    {
                        "id": f"segment-growth-{segment}",
                        "type": "Customer segment growth",
                        "title": f"Growth potential in segment: {segment}",
                        "supporting_data": (
                            f"Segment revenue changed from {prev_revenue:.2f} to {curr['revenue']:.2f} "
                            f"({growth:.1f}%). Customers: {curr['customers']}."
                        ),
                        "business_impact": "A growing segment can support tailored campaigns and retention investment.",
                        "priority_score": round(score, 1),
                        "priority": _priority_label(score),
                        "confidence": "Medium" if curr["orders"] >= 10 else "Low",
                        "evidence": {"previous_revenue": prev_revenue, "current_revenue": curr["revenue"], "growth_pct": round(growth, 2)},
                        "recommended_action": "Create segment-specific offers and measure conversion and retention.",
                    }
                )

    # 3. Underperforming product categories.
    if curr_categories:
        avg_category_revenue = sum(c["revenue"] for c in curr_categories.values()) / len(curr_categories)
        for category, curr in curr_categories.items():
            prev = prev_categories.get(category, {"revenue": 0.0, "orders": 0})
            prev_revenue = float(prev.get("revenue", 0.0) or 0.0)
            prev_orders = int(prev.get("orders", 0) or 0)
            decline = None
            if prev_revenue > 0 and prev_orders >= MIN_OBSERVATIONS:
                decline = (curr["revenue"] - prev_revenue) / prev_revenue * 100.0
            if curr["orders"] >= MIN_OBSERVATIONS and (
                curr["revenue"] < avg_category_revenue * 0.5
                or (decline is not None and decline <= -MIN_GROWTH_PCT)
            ):
                score = 55.0
                if decline is not None:
                    score = min(85.0, 55.0 + abs(decline) * 0.5)
                items.append(
                    {
                        "id": f"category-underperform-{category}",
                        "type": "Underperforming category",
                        "title": f"Underperforming category: {category}",
                        "supporting_data": (
                            f"Revenue: {curr['revenue']:.2f}; category average: {avg_category_revenue:.2f}; "
                            f"change vs previous window: {decline if decline is not None else 0:.1f}%."
                        ),
                        "business_impact": "Low or declining category revenue may indicate assortment, pricing or demand issues.",
                        "priority_score": round(score, 1),
                        "priority": _priority_label(score),
                        "confidence": "Medium" if curr["orders"] >= 10 else "Low",
                        "evidence": {"revenue": curr["revenue"], "average_revenue": round(avg_category_revenue, 2), "decline_pct": round(decline, 2) if decline is not None else None},
                        "recommended_action": "Review pricing, assortment and promotion strategy for this category.",
                    }
                )

    # 4. Revenue concentration risk.
    if total_revenue > 0 and len(curr_products) >= 5:
        top_product = max(curr_products.values(), key=lambda p: p["revenue"])
        top_product_share = top_product["revenue"] / total_revenue * 100.0
        if top_product_share >= 40:
            score = min(90.0, 50.0 + top_product_share * 0.5)
            items.append(
                {
                    "id": f"concentration-product-{top_product['product_id']}",
                    "type": "Revenue concentration risk",
                    "title": f"Revenue concentrated in {top_product['name']}",
                    "supporting_data": f"{top_product['name']} contributes {top_product_share:.1f}% of revenue.",
                    "business_impact": "Heavy reliance on one product increases risk if demand or supply changes.",
                    "priority_score": round(score, 1),
                    "priority": _priority_label(score),
                    "confidence": "High",
                    "evidence": {"top_product_share_pct": round(top_product_share, 2), "product_count": len(curr_products)},
                    "recommended_action": "Diversify revenue by promoting complementary and emerging products.",
                }
            )
    if total_revenue > 0 and len(curr_categories) >= 3:
        top_category = max(curr_categories.values(), key=lambda c: c["revenue"])
        top_category_share = top_category["revenue"] / total_revenue * 100.0
        if top_category_share >= 60:
            score = min(85.0, 45.0 + top_category_share * 0.4)
            items.append(
                {
                    "id": f"concentration-category-{top_category['category']}",
                    "type": "Revenue concentration risk",
                    "title": f"Revenue concentrated in category {top_category['category']}",
                    "supporting_data": f"{top_category['category']} contributes {top_category_share:.1f}% of revenue.",
                    "business_impact": "Category concentration can amplify market or supply shocks.",
                    "priority_score": round(score, 1),
                    "priority": _priority_label(score),
                    "confidence": "High",
                    "evidence": {"top_category_share_pct": round(top_category_share, 2), "category_count": len(curr_categories)},
                    "recommended_action": "Broaden category mix and test new products in weaker categories.",
                }
            )

    # 5. Customer retention opportunities.
    retention = _repeat_customer_share(db, effective)
    if retention["total_customers"] >= 10 and (retention["repeat_share_pct"] or 0) < 40:
        score = 60.0
        items.append(
            {
                "id": "retention-repeat-share",
                "type": "Customer retention opportunity",
                "title": "Low repeat customer share",
                "supporting_data": (
                    f"Repeat customers: {retention['repeat_customers']} of {retention['total_customers']} "
                    f"({retention['repeat_share_pct']}%)."
                ),
                "business_impact": "Improving repeat purchases can raise lifetime value without increasing acquisition cost.",
                "priority_score": score,
                "priority": _priority_label(score),
                "confidence": "Medium",
                "evidence": retention,
                "recommended_action": "Launch loyalty, follow-up and re-engagement campaigns for one-time buyers.",
            }
        )

    at_risk_count = 0
    try:
        at_risk_count = db.execute(
            select(func.count()).select_from(Customer).where(Customer.churn_risk.ilike("%high%"))
        ).scalar() or 0
    except Exception:
        at_risk_count = 0
    if int(at_risk_count or 0) > 0:
        score = min(90.0, 50.0 + float(at_risk_count))
        items.append(
            {
                "id": "retention-at-risk",
                "type": "Customer retention opportunity",
                "title": "At-risk customers identified",
                "supporting_data": f"{int(at_risk_count)} customers are marked at high churn risk.",
                "business_impact": "Retaining existing customers is usually cheaper than acquiring new ones.",
                "priority_score": round(score, 1),
                "priority": _priority_label(score),
                "confidence": "Medium",
                "evidence": {"at_risk_customers": int(at_risk_count)},
                "recommended_action": "Contact at-risk customers with personalised offers and service recovery.",
            }
        )

    # 6. Cross-selling opportunities.
    multi = _multi_category_order_share(db, effective)
    if multi["total_orders"] >= 20 and (multi["share_pct"] or 0) < 40:
        score = 50.0
        items.append(
            {
                "id": "cross-sell-low-breadth",
                "type": "Cross-selling opportunity",
                "title": "Low cross-category purchasing",
                "supporting_data": (
                    f"Only {multi['multi_category_orders']} of {multi['total_orders']} orders "
                    f"({multi['share_pct']}%) contain more than one category."
                ),
                "business_impact": "Bundling and recommendations can increase average order value.",
                "priority_score": score,
                "priority": _priority_label(score),
                "confidence": "Medium",
                "evidence": multi,
                "recommended_action": "Add bundle offers and product recommendations at checkout.",
            }
        )

    items.sort(key=lambda x: x["priority_score"], reverse=True)
    items = items[offset : offset + limit]
    result = {
        "opportunities": items,
        "count": len(items),
        "filters_applied": effective.applied(),
        "sample_requirements": {
            "minimum_observations": MIN_OBSERVATIONS,
            "minimum_growth_pct": MIN_GROWTH_PCT,
        },
    }
    _cache_set(cache_key, result)
    return result


# ---------------------------------------------------------------------------
# Dedicated recommendation engine
# ---------------------------------------------------------------------------


def smart_recommendations(
    db: Session, filters: Filters, limit: int = 50, offset: int = 0
) -> Dict[str, Any]:
    cache_key = _cache_key("smart_recommendations", filters, f"{limit}:{offset}")
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    effective = _effective(filters, db)
    repeat = _repeat_customer_share(db, effective)
    multi = _multi_category_order_share(db, effective)
    categories = _category_totals(db, effective)
    prev_filters = previous_period_filters(db, effective)[0]
    prev_categories = _category_totals(db, prev_filters)
    products = _product_totals(db, effective)
    total_revenue = sum(p["revenue"] for p in products.values()) or 0.0

    at_risk_count = 0
    try:
        at_risk_count = db.execute(
            select(func.count()).select_from(Customer).where(Customer.churn_risk.ilike("%high%"))
        ).scalar() or 0
    except Exception:
        at_risk_count = 0

    recs: List[Dict[str, Any]] = []

    seen_recommendation_keys = set()

    def add(rec: Dict[str, Any]) -> None:
        key = (rec["title"], rec["category"])
        if key in seen_recommendation_keys:
            return
        seen_recommendation_keys.add(key)
        recs.append(rec)

    if repeat["total_customers"] >= 10 and (repeat["repeat_share_pct"] or 0) < 35:
        add(
            {
                "id": "rec-retention",
                "title": "Improve customer retention",
                "category": "Customer",
                "what_is_happening": f"Repeat customer share is {repeat['repeat_share_pct']}%.",
                "why_is_it_happening": "A large share of customers purchase only once in the selected period.",
                "recommended_action": "Launch loyalty, follow-up and re-engagement campaigns for one-time buyers.",
                "supporting_metric": f"Repeat customers: {repeat['repeat_customers']} of {repeat['total_customers']}.",
                "expected_impact": "Higher repeat purchases can raise lifetime value without increasing acquisition cost.",
                "priority": "High",
                "confidence": "Medium",
                "overall_score": 75.0,
                "status": "Pending",
            }
        )

    if total_revenue > 0:
        top_product = max(products.values(), key=lambda p: p["revenue"]) if products else None
        if top_product is not None and top_product["revenue"] / total_revenue >= 0.4:
            share = top_product["revenue"] / total_revenue * 100
            add(
                {
                    "id": "rec-concentration",
                    "title": "Reduce revenue concentration risk",
                    "category": "Revenue",
                    "what_is_happening": f"{top_product['name']} contributes {share:.1f}% of revenue.",
                    "why_is_it_happening": "Revenue depends heavily on one product.",
                    "recommended_action": "Promote complementary and emerging products to diversify revenue.",
                    "supporting_metric": f"Top product revenue share: {share:.1f}%.",
                    "expected_impact": f"Potential to reduce dependency on {top_product['name']}.",
                    "priority": "High",
                    "confidence": "High",
                    "overall_score": 70.0,
                    "status": "Pending",
                }
            )

    for category, curr in categories.items():
        prev = prev_categories.get(category, {"revenue": 0.0, "orders": 0})
        prev_revenue = float(prev.get("revenue", 0.0) or 0.0)
        prev_orders = int(prev.get("orders", 0) or 0)
        if prev_revenue > 0 and prev_orders >= MIN_OBSERVATIONS and curr["orders"] >= MIN_OBSERVATIONS:
            decline = (curr["revenue"] - prev_revenue) / prev_revenue * 100.0
            if decline <= -MIN_GROWTH_PCT:
                add(
                    {
                        "id": f"rec-decline-{category}",
                        "title": f"Address declining category: {category}",
                        "category": "Product",
                        "what_is_happening": f"{category} revenue declined {abs(decline):.1f}%.",
                        "why_is_it_happening": "Demand or pricing for this category has weakened versus the previous window.",
                        "recommended_action": "Review pricing, assortment and promotion strategy for this category.",
                        "supporting_metric": f"Revenue change: {decline:.1f}%.",
                        "expected_impact": "Stabilise or recover category revenue.",
                        "priority": "Medium",
                        "confidence": "Medium",
                        "overall_score": 60.0,
                        "status": "Pending",
                    }
                )

    if multi["total_orders"] >= 20 and (multi["share_pct"] or 0) < 35:
        add(
            {
                "id": "rec-cross-sell",
                "title": "Increase cross-selling",
                "category": "Sales",
                "what_is_happening": f"Only {multi['share_pct']}% of orders contain more than one category.",
                "why_is_it_happening": "Customers are not adding complementary products to their baskets.",
                "recommended_action": "Add bundle offers and product recommendations at checkout.",
                "supporting_metric": f"Multi-category orders: {multi['multi_category_orders']} of {multi['total_orders']}.",
                "expected_impact": "Higher average order value.",
                "priority": "Medium",
                "confidence": "Medium",
                "overall_score": 55.0,
                "status": "Pending",
            }
        )

    if int(at_risk_count or 0) > 0:
        add(
            {
                "id": "rec-at-risk",
                "title": "Contact at-risk customers",
                "category": "Customer",
                "what_is_happening": f"{int(at_risk_count)} customers are marked at high churn risk.",
                "why_is_it_happening": "Customer records indicate elevated churn risk.",
                "recommended_action": "Contact at-risk customers with personalised offers and service recovery.",
                "supporting_metric": f"At-risk customers: {int(at_risk_count)}.",
                "expected_impact": "Retaining existing customers is usually cheaper than acquiring new ones.",
                "priority": "High",
                "confidence": "Medium",
                "overall_score": 72.0,
                "status": "Pending",
            }
        )

    # Data completeness recommendation.
    completeness = None
    try:
        dq = data_quality(db, filters)
        completeness = dq.get("completeness_pct")
        if completeness is not None and completeness < 80:
            add(
                {
                    "id": "rec-data-quality",
                    "title": "Improve business data completeness",
                    "category": "Data",
                    "what_is_happening": f"Data completeness is {completeness}%.",
                    "why_is_it_happening": "Some required business records or relationships are missing.",
                    "recommended_action": "Complete missing customer, product, location and expense records.",
                    "supporting_metric": f"Data completeness: {completeness}%.",
                    "expected_impact": "More reliable analytics and recommendations.",
                    "priority": "Medium",
                    "confidence": "High",
                    "overall_score": 50.0,
                    "status": "Pending",
                }
            )
    except Exception:
        pass

    recs.sort(key=lambda r: r["overall_score"], reverse=True)
    recs = recs[offset : offset + limit]
    result = {
        "recommendations": recs,
        "summary": {
            "total_recommendations": len(recs),
            "high_and_critical_priority": sum(1 for r in recs if r["priority"] in ("Critical", "High")),
            "average_priority_score": round(sum(r["overall_score"] for r in recs) / len(recs), 1) if recs else None,
        },
        "count": len(recs),
    }
    _cache_set(cache_key, result)
    return result


# ---------------------------------------------------------------------------
# What-if simulation
# ---------------------------------------------------------------------------


def simulate(db: Session, filters: Filters, payload: Dict[str, Any]) -> Dict[str, Any]:
    effective = _effective(filters, db)
    scope = scope_subquery(effective)
    totals = totals_from_scope(db, scope)
    revenue = float(totals.revenue or 0.0)
    orders = int(totals.orders or 0)
    customers = int(totals.customers or 0)
    cogs = cogs_from_scope(db, scope, category=effective.category)
    gross_profit = revenue - cogs

    start, end = data_range(db, effective)
    expense_stmt = select(Expense)
    if start:
        expense_stmt = expense_stmt.where(Expense.expense_date >= start.isoformat())
    if end:
        expense_stmt = expense_stmt.where(Expense.expense_date <= end.isoformat())
    expenses = db.execute(expense_stmt).scalars().all()
    historical_total_expenses = float(sum(e.amount or 0.0 for e in expenses))
    historical_marketing_expenses = float(sum(e.amount or 0.0 for e in expenses if "marketing" in (e.category or "").lower()))
    if historical_marketing_expenses <= 0:
        campaigns = db.execute(select(MarketingCampaign)).scalars().all()
        historical_marketing_expenses = float(sum(c.spend_inr or 0.0 for c in campaigns))
    historical_non_marketing_expenses = max(0.0, historical_total_expenses - historical_marketing_expenses)

    price_pct = float(payload.get("price_change_pct", 0.0) or 0.0)
    volume_pct = float(payload.get("volume_change_pct", 0.0) or 0.0)
    product_cost_pct = float(payload.get("product_cost_change_pct", 0.0) or 0.0)
    marketing_pct = float(payload.get("marketing_spend_change_pct", 0.0) or 0.0)
    opex_pct = float(payload.get("operating_expense_change_pct", 0.0) or 0.0)
    retention_pct = float(payload.get("retention_rate_change_pct", 0.0) or 0.0)
    sales_target_pct = float(payload.get("sales_target_change_pct", 0.0) or 0.0)
    acquisition_pct = float(payload.get("customer_acquisition_budget_change_pct", 0.0) or 0.0)
    marketing_override = payload.get("marketing_spend_override")
    opex_override = payload.get("operating_expense_override")
    acquisition_override = payload.get("customer_acquisition_budget_override")

    marketing_override = float(marketing_override) if marketing_override is not None else None
    opex_override = float(opex_override) if opex_override is not None else None
    acquisition_override = float(acquisition_override) if acquisition_override is not None else None

    if marketing_override is not None:
        baseline_marketing = marketing_override
        marketing_source = "user assumption"
    elif historical_marketing_expenses > 0:
        baseline_marketing = historical_marketing_expenses
        marketing_source = "historical data"
    else:
        baseline_marketing = 0.0
        marketing_source = "unavailable"

    if opex_override is not None:
        baseline_opex = opex_override
        opex_source = "user assumption"
    elif historical_non_marketing_expenses > 0:
        baseline_opex = historical_non_marketing_expenses
        opex_source = "historical data"
    else:
        baseline_opex = 0.0
        opex_source = "unavailable"

    if acquisition_override is not None:
        baseline_acquisition = acquisition_override
        acquisition_source = "user assumption"
    else:
        baseline_acquisition = 0.0
        acquisition_source = "unavailable"

    if marketing_override is not None or opex_override is not None or acquisition_override is not None:
        baseline_total_expenses = baseline_marketing + baseline_opex + baseline_acquisition
        expense_source = "user assumptions and available historical data"
    elif historical_total_expenses > 0:
        baseline_total_expenses = historical_total_expenses
        expense_source = "historical data"
    else:
        baseline_total_expenses = baseline_marketing + baseline_opex + baseline_acquisition
        expense_source = "unavailable"

    net_profit = gross_profit - baseline_total_expenses

    price_factor = 1.0 + price_pct / 100.0
    volume_factor = 1.0 + volume_pct / 100.0
    retention_factor = 1.0 + retention_pct / 100.0
    quantity_factor = volume_factor * retention_factor
    product_cost_factor = 1.0 + product_cost_pct / 100.0
    marketing_factor = 1.0 + marketing_pct / 100.0
    opex_factor = 1.0 + opex_pct / 100.0
    acquisition_factor = 1.0 + acquisition_pct / 100.0

    new_revenue = revenue * price_factor * quantity_factor
    new_cogs = cogs * quantity_factor * product_cost_factor
    new_gross_profit = new_revenue - new_cogs
    new_marketing = baseline_marketing * marketing_factor
    new_opex = baseline_opex * opex_factor
    new_acquisition = baseline_acquisition * acquisition_factor
    new_total_expenses = new_marketing + new_opex + new_acquisition
    new_net_profit = new_gross_profit - new_total_expenses
    simulated_sales_target = revenue * (1.0 + sales_target_pct / 100.0)

    def _pct(new, old):
        if old == 0:
            return None
        return round((new - old) / old * 100.0, 2)

    return {
        "label": "Simulation only - not an actual result or guaranteed forecast.",
        "baseline": {
            "revenue": round(revenue, 2),
            "cogs": round(cogs, 2),
            "gross_profit": round(gross_profit, 2),
            "gross_margin_pct": round((gross_profit / revenue * 100.0), 2) if revenue else None,
            "marketing_spend": round(baseline_marketing, 2),
            "operating_expenses": round(baseline_opex, 2),
            "customer_acquisition_budget": round(baseline_acquisition, 2),
            "total_expenses": round(baseline_total_expenses, 2),
            "net_profit": round(net_profit, 2),
            "sales_target": round(revenue, 2),
            "orders": orders,
            "customers": customers,
        },
        "simulated": {
            "revenue": round(new_revenue, 2),
            "cogs": round(new_cogs, 2),
            "gross_profit": round(new_gross_profit, 2),
            "gross_margin_pct": round((new_gross_profit / new_revenue * 100.0), 2) if new_revenue else None,
            "marketing_spend": round(new_marketing, 2),
            "operating_expenses": round(new_opex, 2),
            "customer_acquisition_budget": round(new_acquisition, 2),
            "total_expenses": round(new_total_expenses, 2),
            "net_profit": round(new_net_profit, 2),
            "sales_target": round(simulated_sales_target, 2),
            "sales_target_gap": round(new_revenue - simulated_sales_target, 2),
        },
        "change": {
            "revenue": round(new_revenue - revenue, 2),
            "revenue_pct": _pct(new_revenue, revenue),
            "gross_profit": round(new_gross_profit - gross_profit, 2),
            "gross_profit_pct": _pct(new_gross_profit, gross_profit),
            "net_profit": round(new_net_profit - net_profit, 2),
            "net_profit_pct": _pct(new_net_profit, net_profit),
            "total_expenses": round(new_total_expenses - baseline_total_expenses, 2),
            "total_expenses_pct": _pct(new_total_expenses, baseline_total_expenses),
            "sales_target_gap": round((new_revenue - simulated_sales_target) - 0.0, 2),
        },
        "inputs": {
            "price_change_pct": price_pct,
            "volume_change_pct": volume_pct,
            "product_cost_change_pct": product_cost_pct,
            "marketing_spend_change_pct": marketing_pct,
            "operating_expense_change_pct": opex_pct,
            "retention_rate_change_pct": retention_pct,
            "sales_target_change_pct": sales_target_pct,
            "customer_acquisition_budget_change_pct": acquisition_pct,
            "marketing_spend_override": marketing_override,
            "operating_expense_override": opex_override,
            "customer_acquisition_budget_override": acquisition_override,
        },
        "baseline_sources": {
            "marketing_spend": marketing_source,
            "operating_expenses": opex_source,
            "customer_acquisition_budget": acquisition_source,
            "total_expenses": expense_source,
        },
        "data_availability": {
            "marketing_spend_available": historical_marketing_expenses > 0,
            "expense_data_available": historical_total_expenses > 0,
            "customer_acquisition_budget_available": acquisition_override is not None,
        },
    }


# ---------------------------------------------------------------------------
# Data quality
# ---------------------------------------------------------------------------


def data_quality(db: Session, filters: Filters) -> Dict[str, Any]:
    cache_key = _cache_key("data_quality", filters)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    effective = _effective(filters, db)

    def _count(table: str) -> int:
        try:
            return int(db.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar() or 0)
        except Exception:
            return 0

    def _null_count(table: str, column: str) -> int:
        try:
            return int(db.execute(text(f"SELECT COUNT(*) FROM {table} WHERE {column} IS NULL")).scalar() or 0)
        except Exception:
            return 0

    tables = {
        "customer": _count("customer"),
        "product": _count("product"),
        "orders": _count("orders"),
        "order_item": _count("order_item"),
        "expense": _count("expense"),
        "marketing_campaign": _count("marketing_campaign"),
        "city": _count("city"),
    }

    duplicate_customers = 0
    duplicate_products = 0
    duplicate_orders = 0
    try:
        duplicate_customers = int(
            db.execute(text("SELECT COUNT(*) FROM (SELECT customer_id FROM customer GROUP BY customer_id HAVING COUNT(*) > 1)")).scalar() or 0
        )
    except Exception:
        duplicate_customers = 0
    try:
        duplicate_products = int(
            db.execute(text("SELECT COUNT(*) FROM (SELECT product_id FROM product GROUP BY product_id HAVING COUNT(*) > 1)")).scalar() or 0
        )
    except Exception:
        duplicate_products = 0
    try:
        duplicate_orders = int(
            db.execute(text("SELECT COUNT(*) FROM (SELECT order_id FROM orders GROUP BY order_id HAVING COUNT(*) > 1)")).scalar() or 0
        )
    except Exception:
        duplicate_orders = 0

    missing_customer_city = 0
    missing_order_customer = 0
    missing_order_city = 0
    missing_item_product = 0
    try:
        missing_customer_city = int(
            db.execute(text("SELECT COUNT(*) FROM customer WHERE city_id IS NULL")).scalar() or 0
        )
    except Exception:
        missing_customer_city = 0
    try:
        missing_order_customer = int(
            db.execute(text("SELECT COUNT(*) FROM orders o LEFT JOIN customer c ON c.customer_id = o.customer_id WHERE c.customer_id IS NULL")).scalar() or 0
        )
    except Exception:
        missing_order_customer = 0
    try:
        missing_order_city = int(
            db.execute(text("SELECT COUNT(*) FROM orders o LEFT JOIN city c ON c.id = o.city_id WHERE c.id IS NULL")).scalar() or 0
        )
    except Exception:
        missing_order_city = 0
    try:
        missing_item_product = int(
            db.execute(text("SELECT COUNT(*) FROM order_item oi LEFT JOIN product p ON p.product_id = oi.product_id WHERE p.product_id IS NULL")).scalar() or 0
        )
    except Exception:
        missing_item_product = 0

    invalid_order_dates = 0
    try:
        invalid_order_dates = int(
            db.execute(text("SELECT COUNT(*) FROM orders WHERE order_date IS NULL OR date(order_date) IS NULL")).scalar() or 0
        )
    except Exception:
        invalid_order_dates = 0

    customer_segment_missing = _null_count("customer", "segment")
    product_cost_missing = 0
    try:
        product_cost_missing = int(db.execute(text("SELECT COUNT(*) FROM product WHERE cost IS NULL OR cost = 0")).scalar() or 0)
    except Exception:
        product_cost_missing = 0

    customer_completeness = 0.0
    if tables["customer"] > 0:
        customer_completeness = (tables["customer"] - missing_customer_city - customer_segment_missing) / tables["customer"] * 100.0
    product_completeness = 0.0
    if tables["product"] > 0:
        product_completeness = (tables["product"] - product_cost_missing) / tables["product"] * 100.0

    available_analytics = [
        {"name": "Revenue analytics", "available": tables["orders"] > 0, "requires": "orders table with order values"},
        {"name": "Profitability analytics", "available": tables["order_item"] > 0 and product_cost_missing == 0, "requires": "order_item cost data and product costs"},
        {"name": "Customer segmentation", "available": tables["customer"] > 0, "requires": "customer records"},
        {"name": "Marketing ROI", "available": tables["marketing_campaign"] > 0 or tables["expense"] > 0, "requires": "marketing_campaign or marketing expense records"},
        {"name": "Expense analysis", "available": tables["expense"] > 0, "requires": "expense records"},
        {"name": "Location analytics", "available": tables["city"] > 0, "requires": "city records"},
    ]

    result = {
        "tables": tables,
        "completeness_pct": round((customer_completeness + product_completeness) / 2, 2) if tables["customer"] and tables["product"] else None,
        "customer_completeness_pct": round(customer_completeness, 2),
        "product_completeness_pct": round(product_completeness, 2),
        "duplicates": {
            "customers": duplicate_customers,
            "products": duplicate_products,
            "orders": duplicate_orders,
        },
        "missing_relationships": {
            "customers_without_city": missing_customer_city,
            "orders_without_customer": missing_order_customer,
            "orders_without_city": missing_order_city,
            "order_items_without_product": missing_item_product,
        },
        "data_issues": {
            "invalid_order_dates": invalid_order_dates,
            "customers_without_segment": customer_segment_missing,
            "products_without_cost": product_cost_missing,
        },
        "available_analytics": available_analytics,
        "additional_data_needed": [
            "Historical marketing spend by date if unavailable.",
            "Complete operating expense records if expense analysis is unavailable.",
            "Customer segment and city assignments if missing.",
            "Product cost data if profitability is unavailable.",
        ],
    }
    _cache_set(cache_key, result)
    return result
