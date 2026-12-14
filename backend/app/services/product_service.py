"""Product analytics: catalogue, performance, categories, profitability, classification and trends.

All product-level figures are item-level: revenue and COGS come from
``order_item.line_value`` and ``order_item.line_cost`` for completed,
non-returned orders, so joining more tables can never double-count revenue.
"""

from datetime import date
from typing import Callable, Dict, List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.metrics import median, percent_change, safe_pct
from app.analytics.queries import category_totals
from app.api.deps import Pagination
from app.database.sa_models import Product
from app.services.filters import Filters
from app.services.scope import data_range, item_scope
from app.utils.dates import iter_months

# A product is flagged as low-performing below this margin, or below this share
# of the median product revenue in the window.
LOW_MARGIN_PCT = 20.0
LOW_REVENUE_SHARE = 0.25


def _iso(value) -> str:
    """ISO date string for a filter date that may be a date or an ISO string."""
    if isinstance(value, str):
        return value[:10]
    return value.isoformat()


def _as_date(value) -> date:
    """Coerce a filter date (date or ISO string) to a date object."""
    if isinstance(value, str):
        return date.fromisoformat(value[:10])
    return value


def _period(effective: Filters) -> Dict[str, str]:
    return {"start": _iso(effective.start_date), "end": _iso(effective.end_date)}


def _item_aggregate(filters: Filters):
    items = item_scope(filters).subquery("item_scope")
    return (
        select(
            items.c.product_id.label("product_id"),
            func.coalesce(func.sum(items.c.line_value), 0.0).label("revenue"),
            func.coalesce(func.sum(items.c.quantity), 0).label("units"),
            func.count(func.distinct(items.c.order_id)).label("orders"),
            func.coalesce(func.sum(items.c.line_cost), 0.0).label("cogs"),
        )
        .select_from(items)
        .group_by(items.c.product_id)
        .subquery("product_agg")
    )


def _product_rows(db: Session, filters: Filters, search: Optional[str] = None, active_only: bool = False):
    aggregate = _item_aggregate(filters)
    stmt = (
        select(
            Product.product_id,
            Product.name,
            Product.category,
            Product.subcategory,
            Product.price,
            Product.cost,
            Product.is_active,
            func.coalesce(aggregate.c.revenue, 0.0).label("revenue"),
            func.coalesce(aggregate.c.units, 0).label("units"),
            func.coalesce(aggregate.c.orders, 0).label("orders"),
            func.coalesce(aggregate.c.cogs, 0.0).label("cogs"),
        )
        .select_from(Product)
        .outerjoin(aggregate, aggregate.c.product_id == Product.product_id)
    )
    if filters.category is not None:
        stmt = stmt.where(Product.category == filters.category)
    if active_only:
        stmt = stmt.where(Product.is_active == 1)
    if search:
        needle = f"%{search.strip().lower()}%"
        stmt = stmt.where(func.lower(Product.name).like(needle))
    return stmt


def _serialize(row) -> Dict:
    revenue = float(row.revenue or 0.0)
    cogs = float(row.cogs or 0.0)
    profit = revenue - cogs
    margin = safe_pct(profit, revenue)
    price = float(row.price or 0.0)
    # ``cost`` is NOT NULL in the schema; if a future dataset drops it the
    # unit figures stay None rather than being reported as a zero margin.
    cost = float(row.cost) if row.cost is not None else None
    unit_margin = price - cost if cost is not None else None
    return {
        "product_id": row.product_id,
        "name": row.name,
        "category": row.category,
        "subcategory": row.subcategory,
        "price": round(price, 2),
        "cost": round(cost, 2) if cost is not None else None,
        "cost_available": cost is not None,
        "unit_margin": round(unit_margin, 2) if unit_margin is not None else None,
        "unit_margin_pct": round(safe_pct(unit_margin, price), 2)
        if unit_margin is not None and price
        else None,
        "is_active": bool(row.is_active),
        "units": int(row.units or 0),
        "orders": int(row.orders or 0),
        "revenue": round(revenue, 2),
        "cogs": round(cogs, 2),
        "gross_profit": round(profit, 2),
        "gross_margin_pct": round(margin, 2) if margin is not None else None,
    }


def _products(db: Session, filters: Filters) -> Tuple[Filters, List[Dict]]:
    """Effective-window filter plus every serialized product row."""
    effective = filters.with_dates(*data_range(db, filters))
    rows = db.execute(_product_rows(db, effective)).all()
    return effective, [_serialize(row) for row in rows]


def _rank(
    products: List[Dict],
    sorters: Dict[str, Callable[[Dict], float]],
    sort: str,
) -> List[Dict]:
    """Sort products best-first; unknown sort keys fall back to revenue.

    Ties break by revenue then product id so repeated calls are deterministic.
    """
    getter = sorters.get(sort) or sorters["revenue"]
    return sorted(
        products,
        key=lambda item: (getter(item), item["revenue"], item["product_id"]),
        reverse=True,
    )


PRODUCT_SORTS: Dict[str, Callable[[Dict], float]] = {
    "revenue": lambda item: item["revenue"],
    "units": lambda item: item["units"],
    "gross_profit": lambda item: item["gross_profit"],
    "margin": lambda item: item["gross_margin_pct"]
    if item["gross_margin_pct"] is not None
    else float("-inf"),
}

PROFIT_SORTS: Dict[str, Callable[[Dict], float]] = {
    "margin": PRODUCT_SORTS["margin"],
    "profit": lambda item: item["gross_profit"],
    "unit_margin": lambda item: item["unit_margin_pct"]
    if item["unit_margin_pct"] is not None
    else float("-inf"),
    "unit_profit": lambda item: item["unit_margin"]
    if item["unit_margin"] is not None
    else float("-inf"),
}


def _with_revenue_share(products: List[Dict]) -> None:
    total = sum(item["revenue"] for item in products)
    for item in products:
        item["share_of_revenue_pct"] = (
            round(safe_pct(item["revenue"], total), 2) if total else None
        )


def _low_performer_threshold(products: List[Dict]) -> Tuple[float, float]:
    revenues = [item["revenue"] for item in products if item["revenue"] > 0]
    reference = median(revenues) or 0.0
    return reference, reference * LOW_REVENUE_SHARE


def _low_performer_reasons(
    item: Dict, reference: float, threshold: float
) -> List[str]:
    """Why one product counts as low-performing; empty when it does not."""
    reasons: List[str] = []
    if item["units"] == 0:
        reasons.append("no units sold in the period")
    elif reference and item["revenue"] < threshold:
        reasons.append(
            f"revenue is below 25% of the median product revenue ({threshold:,.2f})"
        )
    if item["gross_margin_pct"] is not None and item["gross_margin_pct"] < LOW_MARGIN_PCT:
        reasons.append("gross margin below 20%")
    return reasons


def list_products(
    db: Session,
    filters: Filters,
    pagination: Pagination,
    search: Optional[str] = None,
    active_only: bool = False,
) -> Dict:
    base = _product_rows(db, filters, search, active_only)
    total = int(db.execute(select(func.count()).select_from(base.subquery())).scalar() or 0)
    rows = db.execute(
        base.order_by(Product.name).offset(pagination.offset).limit(pagination.limit)
    ).all()
    return {
        "products": [_serialize(row) for row in rows],
        "pagination": {
            "page": pagination.page,
            "limit": pagination.limit,
            "total": total,
            "pages": (total + pagination.limit - 1) // pagination.limit if pagination.limit else 0,
        },
    }


def performance(
    db: Session,
    filters: Filters,
    limit: int = 20,
    sort: str = "revenue",
) -> Dict:
    effective, products = _products(db, filters)
    ranked = _rank(products, PRODUCT_SORTS, sort)
    top = ranked[:limit]
    _with_revenue_share(top)

    return {
        "period": _period(effective),
        "products": top,
        "limit": limit,
        "sort": sort,
        "catalogue_size": len(products),
        "note": "Revenue is item-level (unit_price * quantity as stored in order_item.line_value).",
    }


def categories(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    return {
        "period": _period(effective),
        "categories": category_totals(db, effective),
    }


def low_performing(db: Session, filters: Filters, limit: int = 10) -> Dict:
    effective, products = _products(db, filters)
    reference, threshold = _low_performer_threshold(products)

    flagged: List[Dict] = []
    for item in products:
        reasons = _low_performer_reasons(item, reference, threshold)
        if reasons:
            flagged.append({**item, "reasons": reasons})

    flagged.sort(key=lambda item: item["revenue"])
    return {
        "period": _period(effective),
        "products": flagged[:limit],
        "criteria": {
            "median_revenue": round(reference, 2),
            "low_revenue_threshold": round(threshold, 2),
            "margin_threshold_pct": LOW_MARGIN_PCT,
        },
        "total_flagged": len(flagged),
    }


# ------------------------------------------------------------------- summary KPIs


def _catalogue_totals(db: Session, filters: Filters) -> Dict:
    """Window totals over every order-item line, plus the catalogue size."""
    effective = filters.with_dates(*data_range(db, filters))
    items = item_scope(effective).subquery("item_scope")
    row = db.execute(
        select(
            func.coalesce(func.sum(items.c.line_value), 0.0),
            func.coalesce(func.sum(items.c.quantity), 0),
            func.count(func.distinct(items.c.order_id)),
            func.coalesce(func.sum(items.c.line_cost), 0.0),
        ).select_from(items)
    ).one()
    revenue = float(row[0] or 0.0)
    units = int(row[1] or 0)
    return {
        "total_products": int(db.execute(select(func.count()).select_from(Product)).scalar() or 0),
        "total_units_sold": units,
        "total_revenue": round(revenue, 2),
        "total_cogs": round(float(row[3] or 0.0), 2),
        "total_orders": int(row[2] or 0),
        "average_selling_price": round(revenue / units, 2) if units else None,
    }


def summary(db: Session, filters: Filters) -> Dict:
    """Product performance KPI cards for the effective window.

    Derived from the same item aggregate as ``performance`` and
    ``categories``, so every figure reconciles with the rest of the API.
    """
    catalogue = _catalogue_totals(db, filters)
    effective, products = _products(db, filters)

    ranked_by_units = _rank(products, PRODUCT_SORTS, "units")
    best_selling = ranked_by_units[0] if ranked_by_units else None
    highest_revenue = _rank(products, PRODUCT_SORTS, "revenue")[0] if products else None

    highest_margin = _rank(products, PROFIT_SORTS, "margin")[0] if products else None
    if highest_margin and highest_margin["gross_margin_pct"] is None:
        highest_margin = None

    reference, threshold = _low_performer_threshold(products)
    low_performing_count = sum(
        1 for item in products if _low_performer_reasons(item, reference, threshold)
    )

    return {
        "period": _period(effective),
        "filters_applied": filters.applied(),
        "kpis": {
            "total_products": catalogue["total_products"],
            "total_units_sold": catalogue["total_units_sold"],
            "total_product_revenue": catalogue["total_revenue"],
            "average_selling_price": catalogue["average_selling_price"],
            "best_selling_product": {
                "product_id": best_selling["product_id"],
                "name": best_selling["name"],
                "units_sold": best_selling["units"],
                "revenue": best_selling["revenue"],
            } if best_selling else None,
            "highest_revenue_product": {
                "product_id": highest_revenue["product_id"],
                "name": highest_revenue["name"],
                "revenue": highest_revenue["revenue"],
            } if highest_revenue else None,
            "highest_margin_product": {
                "product_id": highest_margin["product_id"],
                "name": highest_margin["name"],
                "gross_margin_pct": highest_margin["gross_margin_pct"],
                "revenue": highest_margin["revenue"],
            } if highest_margin else None,
            "low_performing_products_count": low_performing_count,
        },
        "definitions": {
            "total_units_sold": "SUM(order_item.quantity) for completed, non-returned orders in the window",
            "total_product_revenue": "SUM(order_item.line_value) for completed, non-returned orders in the window",
            "average_selling_price": "total_product_revenue / total_units_sold",
            "best_selling_product": "product with the highest total units sold; ties broken by revenue then product id",
            "highest_revenue_product": "product with the highest total revenue",
            "highest_margin_product": "product with the highest gross_margin_pct; requires product cost data",
            "low_performing_products_count": "products with zero units, revenue below 25% of the median product revenue, or gross margin below 20%",
        },
        "note": "All figures are item-level from order_item for completed, non-returned orders.",
    }


# ------------------------------------------------------------------- full ranking


def top(
    db: Session,
    filters: Filters,
    limit: int = 20,
    sort: str = "revenue",
    paginate: bool = False,
    page: int = 1,
) -> Dict:
    """All products ranked by revenue, units, gross profit or margin.

    Returns the full ranking by default. When ``paginate=True``, the result is
    sliced into pages and carries a total count and page number.
    """
    effective, products = _products(db, filters)
    ranked = _rank(products, PRODUCT_SORTS, sort)
    _with_revenue_share(ranked)

    if paginate:
        offset = (page - 1) * limit
        payload = {
            "products": ranked[offset:offset + limit],
            "limit": limit,
            "page": page,
            "total": len(ranked),
            "note": "Full ranking, paginated. Revenue and COGS are item-level for completed, non-returned orders.",
        }
    else:
        payload = {
            "products": ranked[:limit],
            "limit": min(limit, len(ranked)),
            "note": "Full ranking of all products. Revenue and COGS are item-level for completed, non-returned orders.",
        }

    return {
        "period": _period(effective),
        "sort": sort,
        "catalogue_size": len(ranked),
        **payload,
    }


# ------------------------------------------------------------------- profitability


def profitability(db: Session, filters: Filters, limit: int = 20, sort: str = "margin") -> Dict:
    """Product profitability ranking.

    Unit gross profit             = price - cost
    Item gross profit             = line_value - line_cost
    Total gross profit (product)  = SUM(item gross profit) in the window
    Gross margin %                = total gross profit / total revenue * 100

    Products without a cost keep unit figures at None and are listed in
    ``unavailable_products`` rather than being reported with a zero margin.
    """
    effective, products = _products(db, filters)
    ranked = _rank(products, PROFIT_SORTS, sort)

    total_revenue = sum(item["revenue"] for item in products)
    total_profit = sum(item["gross_profit"] for item in products)
    total_cogs = sum(item["cogs"] for item in products)

    return {
        "period": _period(effective),
        "products": ranked[:limit],
        "limit": min(limit, len(ranked)),
        "sort": sort,
        "catalogue_size": len(ranked),
        "totals": {
            "total_revenue": round(total_revenue, 2),
            "total_cogs": round(total_cogs, 2),
            "total_gross_profit": round(total_profit, 2),
            "overall_gross_margin_pct": round(safe_pct(total_profit, total_revenue), 2)
            if total_revenue
            else None,
        },
        "unavailable_products": [
            {
                "product_id": item["product_id"],
                "reason": "product.cost is missing, so unit gross profit and margin are unavailable",
            }
            for item in products
            if not item["cost_available"]
        ],
        "definitions": {
            "unit_gross_profit": "product.price - product.cost (INR per unit)",
            "gross_profit": "SUM(order_item.line_value - order_item.line_cost) for completed, non-returned orders",
            "gross_margin_pct": "gross_profit / revenue * 100",
            "unavailable_products": "products whose cost is missing; their unit figures are null, never zero",
        },
        "note": "Profitability uses item-level line_value and line_cost. Product cost is NOT NULL in this dataset.",
    }


# ------------------------------------------------------------------- classification


def _percentile(values: List[float], fraction: float) -> Optional[float]:
    """Nearest-rank percentile of an unsorted list."""
    if not values:
        return None
    ordered = sorted(values)
    index = min(int(round((len(ordered) - 1) * fraction)), len(ordered) - 1)
    return ordered[index]


def _product_monthly_map(db: Session, filters: Filters) -> Dict[str, Dict[str, float]]:
    """Monthly revenue per product, for per-product trend rules."""
    items = item_scope(filters).subquery("item_scope")
    rows = db.execute(
        select(
            items.c.product_id.label("product_id"),
            items.c.month.label("month"),
            func.coalesce(func.sum(items.c.line_value), 0.0).label("revenue"),
        )
        .select_from(items)
        .group_by(items.c.product_id, items.c.month)
    ).all()
    out: Dict[str, Dict[str, float]] = {}
    for row in rows:
        out.setdefault(row[0], {})[row[1]] = float(row[2] or 0.0)
    return out


def _trend_slope(month_keys: List[str], revenue: Dict[str, float]) -> Optional[float]:
    """Least-squares slope of monthly revenue; None with fewer than two months."""
    if len(month_keys) < 2:
        return None
    xs = list(range(len(month_keys)))
    ys = [revenue.get(m, 0.0) for m in month_keys]
    n = len(xs)
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    num = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    den = sum((x - mean_x) ** 2 for x in xs)
    if den == 0:
        return None
    return num / den


def classification(db: Session, filters: Filters) -> Dict:
    """Transparent product classification using data-relative thresholds.

    Classification is an analytical segmentation of *observed* sales, not a model.
    Because this catalogue is small and its margins are tightly clustered, fixed
    absolute cut-offs would label almost everything the same; the thresholds are
    therefore the 75th percentile of each metric in the current window, reported
    in ``thresholds`` so the rule can be read off the response.

    Rules are applied in order; each product lands in exactly one bucket:

    Star Products
        units >= units_p75 AND gross_margin_pct >= margin_p75
    High Revenue Products
        revenue >= revenue_p75 (and not already a Star)
    High Margin Products
        gross_margin_pct >= margin_p75 (and not already Star or High Revenue)
    Growth Opportunities
        the product's own monthly revenue trend is positive AND units below median
    Underperforming Products
        everything else
    """
    effective, products = _products(db, filters)
    product_monthly = _product_monthly_map(db, effective)

    units_cut = _percentile([item["units"] for item in products], 0.75) or 0.0
    revenue_cut = _percentile([item["revenue"] for item in products], 0.75) or 0.0
    margin_cut = (
        _percentile(
            [
                item["gross_margin_pct"]
                for item in products
                if item["gross_margin_pct"] is not None
            ],
            0.75,
        )
        or 0.0
    )
    median_cut = _percentile([item["units"] for item in products], 0.5) or 0.0

    classified: Dict[str, List[Dict]] = {
        "Star Products": [],
        "High Revenue Products": [],
        "High Margin Products": [],
        "Growth Opportunities": [],
        "Underperforming Products": [],
    }

    for item in products:
        margin = item["gross_margin_pct"]
        per_product = product_monthly.get(item["product_id"], {})
        slope = _trend_slope(sorted(per_product.keys()), per_product)

        if item["units"] >= units_cut and margin is not None and margin >= margin_cut:
            bucket = "Star Products"
        elif item["revenue"] >= revenue_cut:
            bucket = "High Revenue Products"
        elif margin is not None and margin >= margin_cut:
            bucket = "High Margin Products"
        elif slope is not None and slope > 0 and item["units"] < median_cut:
            bucket = "Growth Opportunities"
        else:
            bucket = "Underperforming Products"

        classified[bucket].append(
            {**item, "monthly_trend_slope": round(slope, 2) if slope is not None else None}
        )

    def _bucket_summary(items: List[Dict]) -> Dict:
        margins = [item["gross_margin_pct"] for item in items if item["gross_margin_pct"] is not None]
        return {
            "product_count": len(items),
            "products": items,
            "total_revenue": round(sum(item["revenue"] for item in items), 2),
            "total_units": sum(item["units"] for item in items),
            "total_gross_profit": round(sum(item["gross_profit"] for item in items), 2),
            "avg_gross_margin_pct": round(sum(margins) / len(margins), 2) if margins else None,
        }

    return {
        "period": _period(effective),
        "buckets": {name: _bucket_summary(items) for name, items in classified.items()},
        "thresholds": {
            "units_p75": round(units_cut, 2),
            "revenue_p75": round(revenue_cut, 2),
            "gross_margin_p75_pct": round(margin_cut, 2),
            "units_median": round(median_cut, 2),
            "basis": "75th percentile of the catalogue in the selected window (median for the low-volume growth rule)",
        },
        "classification_rules": {
            "Star Products": f"units >= {round(units_cut, 2)} (units p75) AND gross_margin_pct >= {round(margin_cut, 2)} (margin p75)",
            "High Revenue Products": f"revenue >= {round(revenue_cut, 2)} (revenue p75) and not a Star",
            "High Margin Products": f"gross_margin_pct >= {round(margin_cut, 2)} (margin p75) and not Star or High Revenue",
            "Growth Opportunities": f"the product's own monthly revenue trend is positive AND units < {round(median_cut, 2)} (median units)",
            "Underperforming Products": "all remaining products",
        },
        "trend_basis": "each product's own monthly revenue trend (least-squares slope) from the same order scope as /products/trends",
        "note": "Classification is an analytical segmentation of observed sales, not a prediction. Thresholds are data-relative so a small catalogue still splits into meaningful groups; every product is assigned to exactly one bucket, evaluated in the order above.",
    }


# ------------------------------------------------------------------- trends


def trends(db: Session, filters: Filters) -> Dict:
    """Monthly product revenue, units, orders and active-product count.

    Uses the order scope so month boundaries match /revenue/monthly and the
    marketing discount analysis. Missing months are included as zero so charts
    have a continuous axis.
    """
    effective = filters.with_dates(*data_range(db, filters))
    start, end = _as_date(effective.start_date), _as_date(effective.end_date)

    items = item_scope(effective).subquery("item_scope")
    rows = db.execute(
        select(
            items.c.month,
            func.coalesce(func.sum(items.c.line_value), 0.0).label("revenue"),
            func.coalesce(func.sum(items.c.quantity), 0).label("units"),
            func.count(func.distinct(items.c.order_id)).label("orders"),
            func.count(func.distinct(items.c.product_id)).label("active_products"),
        )
        .select_from(items)
        .group_by(items.c.month)
        .order_by(items.c.month)
    ).all()

    by_month = {
        row[0]: {
            "month": row[0],
            "revenue": round(float(row[1]), 2),
            "units": int(row[2] or 0),
            "orders": int(row[3] or 0),
            "active_products": int(row[4] or 0),
            "average_selling_price": round(float(row[1]) / int(row[2]), 2)
            if int(row[2] or 0)
            else None,
        }
        for row in rows
    }

    empty = {
        "revenue": 0.0,
        "units": 0,
        "orders": 0,
        "active_products": 0,
        "average_selling_price": None,
    }
    filled = [
        by_month.get(month.strftime("%Y-%m"), {"month": month.strftime("%Y-%m"), **empty})
        for month in iter_months(start, end)
    ]

    series = []
    for index, point in enumerate(filled):
        previous = filled[index - 1]["revenue"] if index > 0 else None
        growth = percent_change(point["revenue"], previous)
        series.append(
            {
                **point,
                "revenue_growth_pct": round(growth, 2) if growth is not None else None,
            }
        )

    total_revenue = sum(point["revenue"] for point in filled)
    for point in series:
        point["share_of_total_revenue_pct"] = (
            round(safe_pct(point["revenue"], total_revenue), 2) if total_revenue else None
        )

    return {
        "period": _period(effective),
        "months": series,
        "total_revenue": round(total_revenue, 2),
        "total_units": sum(point["units"] for point in filled),
        "total_orders": sum(point["orders"] for point in filled),
        "definitions": {
            "revenue": "SUM(order_item.line_value) for completed, non-returned orders in the month",
            "units": "SUM(order_item.quantity) for completed, non-returned orders in the month",
            "orders": "distinct completed, non-returned order count in the month",
            "active_products": "distinct products with at least one completed, non-returned order in the month",
            "average_selling_price": "monthly revenue / monthly units",
            "revenue_growth_pct": "month-over-month percent change in revenue; None for the first month",
            "share_of_total_revenue_pct": "monthly revenue / total window revenue * 100",
        },
        "note": "Monthly figures come from the order scope, so they reconcile with /revenue/monthly and the marketing endpoints.",
    }
