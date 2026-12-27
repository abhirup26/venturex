"""Customer intelligence: directory, summary, RFM segments, top spenders, retention."""

from typing import Dict, List, Optional

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.analytics.customers import (
    activity_totals,
    monthly_retention,
    per_customer_subquery,
    retention_summary,
)
from app.analytics.metrics import safe_pct
from app.api.deps import Pagination
from app.database.sa_models import City, Customer, Order
from app.services.filters import Filters
from app.services.scope import data_range, scope_subquery, totals_from_scope
from app.utils.sql_compat import sql_date


def list_customers(
    db: Session,
    filters: Filters,
    pagination: Pagination,
    search: Optional[str] = None,
) -> Dict:
    per_customer = per_customer_subquery(filters)
    base = (
        select(
            Customer.customer_id,
            Customer.name,
            Customer.email,
            Customer.segment,
            Customer.signup_date,
            Customer.lifetime_value,
            Customer.churn_risk,
            City.name.label("city"),
            func.coalesce(per_customer.c.orders, 0).label("orders"),
            func.coalesce(per_customer.c.revenue, 0.0).label("revenue"),
            per_customer.c.last_order_date,
        )
        .join(City, City.id == Customer.city_id)
        .outerjoin(per_customer, per_customer.c.customer_id == Customer.customer_id)
    )

    conditions = []
    if filters.city_id is not None:
        conditions.append(Customer.city_id == filters.city_id)
    if filters.segment is not None:
        conditions.append(Customer.segment == filters.segment)
    if search:
        needle = f"%{search.strip().lower()}%"
        conditions.append(
            func.lower(Customer.name).like(needle) | func.lower(Customer.email).like(needle)
        )
    for condition in conditions:
        base = base.where(condition)

    total = int(
        db.execute(select(func.count()).select_from(base.subquery())).scalar() or 0
    )
    rows = db.execute(
        base.order_by(func.coalesce(per_customer.c.revenue, 0.0).desc(), Customer.name)
        .offset(pagination.offset)
        .limit(pagination.limit)
    ).all()

    customers: List[Dict] = [
        {
            "customer_id": row.customer_id,
            "name": row.name,
            "email": row.email,
            "segment": row.segment,
            "city": row.city,
            "signup_date": str(row.signup_date)[:10],
            "orders": int(row.orders or 0),
            "revenue": round(float(row.revenue or 0.0), 2),
            "avg_order_value": round(float(row.revenue) / int(row.orders), 2)
            if row.orders
            else None,
            "last_order_date": str(row.last_order_date) if row.last_order_date else None,
            "lifetime_value": round(float(row.lifetime_value), 2) if row.lifetime_value else None,
            "churn_risk": row.churn_risk,
        }
        for row in rows
    ]

    return {
        "customers": customers,
        "pagination": {
            "page": pagination.page,
            "limit": pagination.limit,
            "total": total,
            "pages": (total + pagination.limit - 1) // pagination.limit if pagination.limit else 0,
        },
    }


def summary(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    activity = activity_totals(db, effective)
    retention = retention_summary(db, effective)

    base_conditions = []
    if filters.city_id is not None:
        base_conditions.append(Customer.city_id == filters.city_id)
    if filters.segment is not None:
        base_conditions.append(Customer.segment == filters.segment)

    total_stmt = select(func.count(Customer.id))
    new_stmt = select(func.count(Customer.id))
    for condition in base_conditions:
        total_stmt = total_stmt.where(condition)
        new_stmt = new_stmt.where(condition)
    total_customers = int(db.execute(total_stmt).scalar() or 0)
    new_customers = int(
        db.execute(
            new_stmt.where(
                sql_date(Customer.signup_date) >= start.isoformat(),
                sql_date(Customer.signup_date) <= end.isoformat(),
            )
        ).scalar()
        or 0
    )

    revenue = activity["revenue"] or 0.0
    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "total_customers": total_customers,
        "active_customers": activity["active_customers"],
        "new_customers": new_customers,
        "repeat_customers": activity["repeat_customers"],
        "repeat_purchase_rate_pct": activity["repeat_purchase_rate_pct"],
        "retention_rate_pct": retention["retention_rate_pct"],
        "retention_basis": retention["basis"],
        "retention_note": (
            "Customers active in the first half of the period who ordered again in the second half."
            if retention["basis"] == "window_halves"
            else "Active in both this window and the previous equal-length window."
        ),
        "revenue": revenue,
        "orders": activity["orders"],
        "avg_spend_per_active_customer": activity["avg_spend_per_active_customer"],
        "avg_spend_per_customer": round(revenue / total_customers, 2) if total_customers else None,
        "definitions": {
            "active_customers": "customers with at least one completed, non-returned order in the window",
            "repeat_purchase_rate_pct": "customers with 2+ completed orders / active customers * 100",
            "retention_rate_pct": (
                "customers active in both halves of the period / customers active in the "
                "first half * 100 (the dataset has no window before this period)"
                if retention["basis"] == "window_halves"
                else "customers active in both the current and equal-length previous window "
                "/ customers active in that previous window * 100"
            ),
            "avg_spend_per_active_customer": "revenue / active customers",
        },
    }


def segments(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    per_customer = per_customer_subquery(effective)

    stmt = (
        select(
            Customer.segment,
            func.count(Customer.id),
            func.count(per_customer.c.customer_id),
            func.coalesce(func.sum(per_customer.c.revenue), 0.0),
            func.coalesce(func.sum(per_customer.c.orders), 0),
            func.coalesce(func.sum(case((per_customer.c.orders >= 2, 1), else_=0)), 0),
        )
        .join(City, City.id == Customer.city_id)
        .outerjoin(per_customer, per_customer.c.customer_id == Customer.customer_id)
        .group_by(Customer.segment)
        .order_by(func.coalesce(func.sum(per_customer.c.revenue), 0.0).desc())
    )
    if filters.city_id is not None:
        stmt = stmt.where(Customer.city_id == filters.city_id)
    if filters.segment is not None:
        stmt = stmt.where(Customer.segment == filters.segment)

    rows = db.execute(stmt).all()
    demand_scope = totals_from_scope(db, scope_subquery(effective)).revenue

    result = []
    for segment, customers, active, revenue, orders, repeat in rows:
        revenue_value = float(revenue or 0.0)
        customer_count = int(customers or 0)
        active_count = int(active or 0)
        result.append(
            {
                "segment": segment or "Unsegmented",
                "customers": customer_count,
                "active_customers": active_count,
                "revenue": round(revenue_value, 2),
                "orders": int(orders or 0),
                "avg_revenue_per_customer": round(revenue_value / customer_count, 2)
                if customer_count
                else None,
                "repeat_purchase_rate_pct": round(safe_pct(int(repeat or 0), active_count), 2)
                if safe_pct(int(repeat or 0), active_count) is not None
                else None,
                "share_of_revenue_pct": round(safe_pct(revenue_value, demand_scope), 2)
                if demand_scope
                else None,
            }
        )

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "segments": result,
        "total_revenue": round(demand_scope, 2),
        "note": "Segments come from the stored customer.segment RFM snapshot (Part 2 seed); scores are recomputed from current order data.",
    }


def top_customers(db: Session, filters: Filters, limit: int = 10) -> Dict:
    per_customer = per_customer_subquery(filters)
    rows = db.execute(
        select(
            Customer.customer_id,
            Customer.name,
            Customer.email,
            Customer.segment,
            City.name.label("city"),
            per_customer.c.orders,
            per_customer.c.revenue,
            per_customer.c.last_order_date,
        )
        .join(City, City.id == Customer.city_id)
        .join(per_customer, per_customer.c.customer_id == Customer.customer_id)
        .order_by(per_customer.c.revenue.desc())
        .limit(limit)
    ).all()

    return {
        "top_customers": [
            {
                "customer_id": row.customer_id,
                "name": row.name,
                "email": row.email,
                "segment": row.segment,
                "city": row.city,
                "orders": int(row.orders or 0),
                "revenue": round(float(row.revenue or 0.0), 2),
                "avg_order_value": round(float(row.revenue) / int(row.orders), 2)
                if row.orders
                else None,
                "last_order_date": str(row.last_order_date) if row.last_order_date else None,
            }
            for row in rows
        ],
        "limit": limit,
    }


def retention(db: Session, filters: Filters, include_months: bool = True) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    result = retention_summary(db, effective)
    if include_months:
        result["monthly"] = monthly_retention(db, effective)
    return result
