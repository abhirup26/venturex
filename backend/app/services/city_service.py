"""City analytics: directory, performance and side-by-side comparison."""

from typing import Dict, List, Optional

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.analytics.metrics import percent_change, safe_pct
from app.analytics.queries import city_totals, cogs_by_city
from app.database.sa_models import City, Competitor, Customer, Delivery, Order
from app.services.filters import Filters
from app.services.scope import data_range, previous_period_filters, scope_subquery, totals_from_scope
from app.utils.sql_compat import sql_date


def _base_conditions(filters: Filters, start, end) -> List:
    conditions = [Order.is_return == 0]
    if filters.order_status != "all":
        conditions.append(Order.status == filters.order_status)
    if filters.category is not None:
        from app.services.scope import category_order_ids

        conditions.append(Order.order_id.in_(category_order_ids(filters.category)))
    conditions.append(sql_date(Order.order_date) >= start.isoformat())
    conditions.append(sql_date(Order.order_date) <= end.isoformat())
    return conditions


def list_cities(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    conditions = _base_conditions(filters, start, end)

    order_counts = (
        select(Order.city_id, func.count(Order.id).label("orders"))
        .where(*conditions)
        .group_by(Order.city_id)
        .subquery("orders_by_city")
    )
    customer_counts = (
        select(Customer.city_id, func.count(Customer.id).label("customers"))
        .group_by(Customer.city_id)
        .subquery("customers_by_city")
    )
    competitor_counts = (
        select(Competitor.city_id, func.count(Competitor.id).label("competitors"))
        .group_by(Competitor.city_id)
        .subquery("competitors_by_city")
    )

    stmt = (
        select(
            City,
            func.coalesce(order_counts.c.orders, 0),
            func.coalesce(customer_counts.c.customers, 0),
            func.coalesce(competitor_counts.c.competitors, 0),
        )
        .outerjoin(order_counts, order_counts.c.city_id == City.id)
        .outerjoin(customer_counts, customer_counts.c.city_id == City.id)
        .outerjoin(competitor_counts, competitor_counts.c.city_id == City.id)
        .order_by(City.name)
    )
    if filters.city_id is not None:
        stmt = stmt.where(City.id == filters.city_id)

    rows = db.execute(stmt).all()
    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "cities": [
            {
                "city_id": city.id,
                "city_code": city.city_id,
                "name": city.name,
                "state": city.state,
                "population_estimate": int(city.population_estimate or 0),
                "has_quickbite_center": bool(city.has_quickbite_center),
                "customers": int(customers or 0),
                "orders": int(orders or 0),
                "competitors": int(competitors or 0),
            }
            for city, orders, customers, competitors in rows
        ],
        "count": len(rows),
    }


def _delivery_by_city(db: Session, filters: Filters, start, end) -> Dict[int, Dict]:
    conditions = _base_conditions(filters, start, end)
    rows = db.execute(
        select(
            Order.city_id,
            func.coalesce(func.sum(Delivery.delivery_cost), 0.0),
            func.avg(Delivery.delivery_time_minutes),
            func.count(Delivery.order_id),
        )
        .join(Delivery, Delivery.order_id == Order.order_id)
        .where(*conditions)
        .group_by(Order.city_id)
    ).all()
    return {
        int(city_id): {
            "delivery_cost": float(cost or 0.0),
            "avg_delivery_minutes": float(avg_minutes) if avg_minutes is not None else None,
            "deliveries": int(deliveries or 0),
        }
        for city_id, cost, avg_minutes, deliveries in rows
    }


def _cancellation_by_city(db: Session, start, end) -> Dict[int, Dict]:
    rows = db.execute(
        select(
            Order.city_id,
            func.count(Order.id),
            func.coalesce(func.sum(case((Order.status == "cancelled", 1), else_=0)), 0),
        )
        .where(sql_date(Order.order_date) >= start.isoformat(), sql_date(Order.order_date) <= end.isoformat())
        .group_by(Order.city_id)
    ).all()
    return {
        int(city_id): {"orders": int(total or 0), "cancelled": int(cancelled or 0)}
        for city_id, total, cancelled in rows
    }


def performance(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    rows = city_totals(db, effective)
    cogs_map = cogs_by_city(db, effective)
    delivery_map = _delivery_by_city(db, effective, start, end)
    cancellation_map = _cancellation_by_city(db, start, end)

    previous_filters, previous_start, previous_end = previous_period_filters(db, effective)
    previous_scope = scope_subquery(previous_filters)
    previous_rows = db.execute(
        select(previous_scope.c.city_id, func.coalesce(func.sum(previous_scope.c.order_value), 0.0))
        .select_from(previous_scope)
        .group_by(previous_scope.c.city_id)
    ).all()
    previous_revenue = {int(city_id): float(revenue or 0.0) for city_id, revenue in previous_rows}

    cities: List[Dict] = []
    for row in rows:
        city_id = row["city_id"]
        cogs = cogs_map.get(city_id, 0.0)
        gross = row["revenue"] - cogs
        delivery = delivery_map.get(city_id, {})
        cancellations = cancellation_map.get(city_id, {"orders": 0, "cancelled": 0})
        growth = percent_change(row["revenue"], previous_revenue.get(city_id, 0.0))
        cities.append(
            {
                **row,
                "cogs": round(cogs, 2),
                "gross_profit": round(gross, 2),
                "gross_margin_pct": round(safe_pct(gross, row["revenue"]), 2)
                if row["revenue"]
                else None,
                "delivery_cost": round(delivery.get("delivery_cost", 0.0), 2),
                "avg_delivery_minutes": round(delivery["avg_delivery_minutes"], 1)
                if delivery.get("avg_delivery_minutes") is not None
                else None,
                "cancelled_orders": cancellations["cancelled"],
                "cancellation_rate_pct": round(
                    safe_pct(cancellations["cancelled"], cancellations["orders"]), 2
                )
                if cancellations["orders"]
                else None,
                "revenue_growth_pct": round(growth, 2) if growth is not None else None,
            }
        )

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "previous_period": {"start": previous_start.isoformat(), "end": previous_end.isoformat()},
        "cities": cities,
        "note": "Cancellation rate is computed on all orders in the window, regardless of the "
        "order_status filter, because it measures operational loss rather than completed sales.",
    }


def comparison(db: Session, filters: Filters) -> Dict:
    result = performance(db, filters)
    cities = result["cities"]

    if not cities:
        return {**result, "rankings": [], "averages": None}

    def rank_by(key: str, reverse: bool = True) -> Dict[int, Optional[int]]:
        values = [row[key] for row in cities]
        if all(value is None for value in values):
            return {row["city_id"]: None for row in cities}
        ordered = sorted(
            cities,
            key=lambda row: (
                row[key] is None,
                -(row[key] or 0) if reverse else (row[key] or 0),
            ),
        )
        return {row["city_id"]: index + 1 for index, row in enumerate(ordered)}

    revenue_rank = rank_by("revenue")
    aov_rank = rank_by("avg_order_value")
    margin_rank = rank_by("gross_margin_pct")
    growth_rank = rank_by("revenue_growth_pct")

    total_revenue = sum(row["revenue"] for row in cities)
    avg_aov = (
        sum(row["revenue"] for row in cities) / sum(row["orders"] for row in cities)
        if sum(row["orders"] for row in cities)
        else None
    )

    rankings: List[Dict] = []
    for row in cities:
        rankings.append(
            {
                **row,
                "rank_revenue": revenue_rank[row["city_id"]],
                "rank_avg_order_value": aov_rank[row["city_id"]],
                "rank_gross_margin": margin_rank[row["city_id"]],
                "rank_growth": growth_rank[row["city_id"]],
                "revenue_vs_average_pct": round(
                    safe_pct(row["revenue"] - total_revenue / len(cities), total_revenue / len(cities)), 2
                )
                if total_revenue
                else None,
                "aov_vs_average_pct": round(safe_pct(row["avg_order_value"] - avg_aov, avg_aov), 2)
                if avg_aov and row["avg_order_value"] is not None
                else None,
            }
        )

    return {
        "period": result["period"],
        "previous_period": result["previous_period"],
        "averages": {
            "revenue_per_city": round(total_revenue / len(cities), 2) if cities else None,
            "avg_order_value": round(avg_aov, 2) if avg_aov else None,
            "gross_margin_pct": round(
                safe_pct(
                    sum(row["gross_profit"] for row in cities),
                    total_revenue,
                ),
                2,
            )
            if total_revenue
            else None,
        },
        "rankings": rankings,
        "note": "Ranks are 1 = best. Averages are simple unweighted means across the cities returned.",
    }
