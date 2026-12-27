"""
Order / item scope builders and aggregate helpers.

Accounting rules used everywhere in the API:

* A *completed sale* is an order with ``status = 'completed'`` and
  ``is_return = 0`` (cancelled, pending and returned orders are never revenue).
* Order revenue is ``orders.order_value`` — the amount actually charged, after
  discounts. It is never re-summed from order items, payments or deliveries,
  so joining those tables cannot double count.
* COGS comes from ``order_item.line_cost`` aggregated once per order.
* The product-category filter restricts the *order* scope to orders containing
  at least one item in that category; product/category endpoints additionally
  restrict item-level figures to that category.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional, Tuple

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import Subquery

from app.core.errors import InvalidParameterError
from app.database.sa_models import (
    City,
    Customer,
    Delivery,
    DiscountUsage,
    Order,
    OrderItem,
    Product,
)
from app.services.filters import Filters
from app.utils.dates import previous_window
from app.utils.sql_compat import sql_date, sql_week


@dataclass
class Totals:
    revenue: float
    orders: int
    customers: int

    @property
    def avg_order_value(self) -> Optional[float]:
        return self.revenue / self.orders if self.orders else None


@dataclass
class DeliveryTotals:
    cost: float
    fee: float
    orders: int
    avg_minutes: Optional[float]


def _date_at_least(value):
    if isinstance(value, str):
        value = value
    if hasattr(value, "isoformat"):
        value = value.isoformat()
    return sql_date(Order.order_date) >= value


def _date_at_most(value):
    if isinstance(value, str):
        value = value
    if hasattr(value, "isoformat"):
        value = value.isoformat()
    return sql_date(Order.order_date) <= value


def category_order_ids(category: str):
    """Subquery of order ids containing at least one item of ``category``."""
    return (
        select(OrderItem.order_id)
        .join(Product, Product.product_id == OrderItem.product_id)
        .where(Product.category == category)
    )


def order_scope(filters: Filters, include_dates: bool = True) -> Select:
    """SELECT of completed-sale orders matching the filters."""
    stmt = (
        select(
            Order.order_id.label("order_id"),
            Order.customer_id.label("customer_id"),
            Order.city_id.label("city_id"),
            Order.discount_id.label("discount_id"),
            Order.order_date.label("order_date"),
            sql_date(Order.order_date).label("order_day"),
            func.substr(sql_date(Order.order_date), 1, 7).label("month"),
            sql_week(Order.order_date).label("week"),
            Order.order_value.label("order_value"),
        )
        .join(City, City.id == Order.city_id)
    )

    if filters.segment is not None:
        stmt = stmt.join(Customer, Customer.customer_id == Order.customer_id)

    # Returned orders are refunds, never completed sales.
    stmt = stmt.where(Order.is_return == 0)

    if filters.order_status != "all":
        stmt = stmt.where(Order.status == filters.order_status)

    if include_dates:
        if filters.start_date:
            stmt = stmt.where(_date_at_least(filters.start_date))
        if filters.end_date:
            stmt = stmt.where(_date_at_most(filters.end_date))

    if filters.city_id is not None:
        stmt = stmt.where(Order.city_id == filters.city_id)

    if filters.segment is not None:
        stmt = stmt.where(Customer.segment == filters.segment)

    if filters.category is not None:
        stmt = stmt.where(Order.order_id.in_(category_order_ids(filters.category)))

    return stmt


def scope_subquery(filters: Filters) -> Subquery:
    return order_scope(filters).subquery("order_scope")


def totals_from_scope(db: Session, scope: Subquery) -> Totals:
    row = db.execute(
        select(
            func.coalesce(func.sum(scope.c.order_value), 0.0),
            func.count(scope.c.order_id),
            func.count(func.distinct(scope.c.customer_id)),
        ).select_from(scope)
    ).one()
    return Totals(
        revenue=float(row[0] or 0.0),
        orders=int(row[1] or 0),
        customers=int(row[2] or 0),
    )


def order_totals(db: Session, filters: Filters) -> Totals:
    return totals_from_scope(db, scope_subquery(filters))


def cogs_by_order_subquery() -> Subquery:
    return (
        select(
            OrderItem.order_id.label("order_id"),
            func.coalesce(func.sum(OrderItem.line_cost), 0.0).label("cogs"),
        )
        .group_by(OrderItem.order_id)
        .subquery("cogs_by_order")
    )


def cogs_from_scope(db: Session, scope: Subquery, category: Optional[str] = None) -> float:
    stmt = (
        select(func.coalesce(func.sum(OrderItem.line_cost), 0.0))
        .join(scope, scope.c.order_id == OrderItem.order_id)
    )
    if category is not None:
        stmt = stmt.join(Product, Product.product_id == OrderItem.product_id).where(
            Product.category == category
        )
    value = db.execute(stmt).scalar()
    return float(value or 0.0)


def discount_spend_from_scope(db: Session, scope: Subquery) -> float:
    value = db.execute(
        select(func.coalesce(func.sum(DiscountUsage.discount_applied), 0.0)).join(
            scope, scope.c.order_id == DiscountUsage.order_id
        )
    ).scalar()
    return float(value or 0.0)


def discount_spend(db: Session, filters: Filters) -> float:
    return discount_spend_from_scope(db, scope_subquery(filters))


def delivery_from_scope(db: Session, scope: Subquery) -> DeliveryTotals:
    row = db.execute(
        select(
            func.coalesce(func.sum(Delivery.delivery_cost), 0.0),
            func.coalesce(func.sum(Delivery.delivery_fee), 0.0),
            func.count(Delivery.order_id),
            func.avg(Delivery.delivery_time_minutes),
        )
        .join(scope, scope.c.order_id == Delivery.order_id)
    ).one()
    return DeliveryTotals(
        cost=float(row[0] or 0.0),
        fee=float(row[1] or 0.0),
        orders=int(row[2] or 0),
        avg_minutes=float(row[3]) if row[3] is not None else None,
    )


def item_scope(filters: Filters) -> Select:
    """Order-item lines belonging to completed-sale orders in scope."""
    scope = scope_subquery(filters)
    stmt = (
        select(
            OrderItem.order_id.label("order_id"),
            OrderItem.product_id.label("product_id"),
            OrderItem.quantity.label("quantity"),
            OrderItem.line_value.label("line_value"),
            OrderItem.line_cost.label("line_cost"),
            scope.c.month.label("month"),
        )
        .join(scope, scope.c.order_id == OrderItem.order_id)
    )
    if filters.category is not None:
        stmt = stmt.join(Product, Product.product_id == OrderItem.product_id).where(
            Product.category == filters.category
        )
    return stmt


def data_range(db: Session, filters: Filters) -> Tuple[date, date]:
    """Effective window: explicit filters, otherwise the dataset's own range."""
    if filters.start_date and filters.end_date:
        if filters.start_date > filters.end_date:
            raise InvalidParameterError(
                "'start_date' must be on or before 'end_date'.",
                details={
                    "start_date": filters.start_date.isoformat(),
                    "end_date": filters.end_date.isoformat(),
                },
            )
        return filters.start_date, filters.end_date

    stmt = select(
        func.min(sql_date(Order.order_date)),
        func.max(sql_date(Order.order_date)),
    ).where(Order.is_return == 0)
    if filters.order_status != "all":
        stmt = stmt.where(Order.status == filters.order_status)
    if filters.city_id is not None:
        stmt = stmt.where(Order.city_id == filters.city_id)
    if filters.category is not None:
        stmt = stmt.where(Order.order_id.in_(category_order_ids(filters.category)))

    row = db.execute(stmt).one()
    if row[0] is None or row[1] is None:
        if filters.start_date and filters.end_date:
            return filters.start_date, filters.end_date
        # No orders match the active filters. Use the whole dataset window so
        # callers can return a valid period with zero metrics and an empty state.
        fallback = db.execute(
            select(
                func.min(sql_date(Order.order_date)),
                func.max(sql_date(Order.order_date)),
            ).where(Order.is_return == 0)
        ).one()
        if fallback[0] is None or fallback[1] is None:
            raise InvalidParameterError(
                "No orders exist in the database.",
                code="empty_dataset",
            )
        row = fallback

    dataset_start = date.fromisoformat(str(row[0])[:10])
    dataset_end = date.fromisoformat(str(row[1])[:10])
    start = filters.start_date or dataset_start
    end = filters.end_date or dataset_end
    if start > end:
        # One explicit bound lies outside the dataset or filtered window.
        # Use a valid zero-width window so callers show an empty state.
        if filters.start_date and not filters.end_date:
            end = start
        elif filters.end_date and not filters.start_date:
            start = end
        else:
            raise InvalidParameterError(
                "'start_date' must be on or before 'end_date'.",
                details={"start_date": start.isoformat(), "end_date": end.isoformat()},
            )
    return start, end


def previous_period_filters(db: Session, filters: Filters) -> Tuple[Filters, date, date]:
    """Filters for the equally long window immediately before the active one."""
    start, end = data_range(db, filters)
    prev_start, prev_end = previous_window(start, end)
    return filters.with_dates(prev_start, prev_end), prev_start, prev_end


def _half_filters(filters: Filters) -> Tuple[Optional[Filters], Optional[Filters]]:
    """Split a window into two equal halves (first, second)."""
    start, end = filters.start_date, filters.end_date
    if start is None or end is None:
        return None, None
    length = (end - start).days + 1
    if length < 14:
        return None, None
    first_end = start + timedelta(days=length // 2 - 1)
    return (
        filters.with_dates(start, first_end),
        filters.with_dates(first_end + timedelta(days=1), end),
    )


def comparison_filters(db: Session, filters: Filters) -> Tuple[Filters, Filters, str]:
    """Windows used by every period-over-period metric: (measured, baseline, basis).

    The baseline is normally the equal-length window before the active one. When
    the dataset has nothing there (it begins where the window begins), the second
    half of the window is measured against the first half instead of returning
    null growth and retention for every default view.
    """
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    previous_filters, _, _ = previous_period_filters(db, effective)
    if totals_from_scope(db, scope_subquery(previous_filters)).orders > 0:
        return effective, previous_filters, "previous_equal_window"

    first, second = _half_filters(effective)
    if first is not None and second is not None:
        if totals_from_scope(db, scope_subquery(first)).orders > 0:
            return second, first, "window_halves"
    return effective, previous_filters, "previous_equal_window"
