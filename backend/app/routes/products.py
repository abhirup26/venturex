"""Product endpoints: catalogue, performance, categories, profitability, classification, trends and low performers.

All product-level figures are item-level: revenue and COGS come from
``order_item.line_value`` and ``order_item.line_cost`` for completed,
non-returned orders, so joining more tables can never double-count revenue.
"""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import Pagination, envelope, get_db, get_filters, get_pagination
from app.services import product_service
from app.services.filters import Filters

router = APIRouter(prefix="/products", tags=["products"])


@router.get(
    "",
    summary="Product catalogue",
    description="Paginated product list with units, orders, revenue, COGS and margin in the filtered window.",
)
def list_products(
    q: Optional[str] = Query(None, description="Case-insensitive product name search."),
    active_only: bool = Query(False, description="Only products marked active."),
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
    pagination: Pagination = Depends(get_pagination),
) -> Dict[str, Any]:
    return envelope(
        product_service.list_products(db, filters, pagination, q, active_only), filters
    )


@router.get(
    "/summary",
    summary="Product performance summary",
    description=(
        "KPI cards for products: total products, units sold, revenue, average selling price, "
        "best-selling product, highest-revenue product, highest-margin product and low-performer count. "
        "All figures are item-level for completed, non-returned orders."
    ),
)
def get_summary(
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(product_service.summary(db, filters), filters)


@router.get(
    "/performance",
    summary="Product performance",
    description=(
        "Products ranked by revenue, units, gross profit or margin. Revenue and COGS are "
        "item-level (order_item.line_value / line_cost) for completed, non-returned orders."
    ),
)
def get_performance(
    limit: int = Query(20, ge=1, le=200),
    sort: str = Query("revenue", description="revenue | units | gross_profit | margin"),
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(product_service.performance(db, filters, limit, sort), filters)


@router.get(
    "/top",
    summary="Product ranking",
    description=(
        "All products ranked by revenue, units, gross profit or margin, in the selected "
        "order. Returns the full ranking by default; query parameter ``paginate=true`` "
        "returns it page-by-page with a total count."
    ),
)
def get_top(
    limit: int = Query(20, ge=1, le=200, description="Rows per page when paginated; otherwise the top N products returned."),
    sort: str = Query("revenue", description="revenue | units | gross_profit | margin"),
    paginate: bool = Query(False, description="Return paginated rows with a total count."),
    page: int = Query(1, ge=1, description="1-based page number when paginated."),
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(product_service.top(db, filters, limit, sort, paginate, page), filters)


@router.get(
    "/categories",
    summary="Category performance",
    description="Revenue, units, orders, gross profit, margin and revenue share per category.",
)
def get_categories(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(product_service.categories(db, filters), filters)


@router.get(
    "/profitability",
    summary="Product profitability",
    description=(
        "Products ranked by gross margin, gross profit, unit margin or unit profit. "
        "Unit gross profit = price - cost; gross profit = SUM(line_value - line_cost) for "
        "completed, non-returned orders; gross margin % = gross profit / revenue * 100. "
        "When product cost is unavailable the metric is marked unavailable rather than assumed zero."
    ),
)
def get_profitability(
    limit: int = Query(20, ge=1, le=200),
    sort: str = Query("margin", description="margin | profit | unit_margin | unit_profit"),
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(product_service.profitability(db, filters, limit, sort), filters)


@router.get(
    "/classification",
    summary="Product performance classification",
    description=(
        "Transparent classification of products into Star, High Revenue, High Margin, "
        "Growth Opportunities and Underperforming buckets. Rules are documented in the "
        "response and evaluated in order; each product is placed in exactly one bucket."
    ),
)
def get_classification(
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(product_service.classification(db, filters), filters)


@router.get(
    "/trends",
    summary="Product sales trends",
    description=(
        "Monthly product revenue, units, orders and active-product count, with month-over-month "
        "revenue growth. Monthly figures come from the same order scope used elsewhere, so they "
        "reconcile with /revenue/monthly and the marketing endpoints."
    ),
)
def get_trends(
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(product_service.trends(db, filters), filters)


@router.get(
    "/low-performing",
    summary="Low-performing products",
    description=(
        "Products with no sales, revenue below 25% of the median product revenue, or a gross "
        "margin below 20%. Every row carries the reason(s) it was flagged."
    ),
)
def get_low_performing(
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(product_service.low_performing(db, filters, limit), filters)
