"""Revenue endpoints."""

from typing import Any, Dict

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.api.deps import envelope, get_db, get_filters
from app.services import revenue_service
from app.services.filters import Filters

router = APIRouter(prefix="/revenue", tags=["revenue"])

SUMMARY_EXAMPLE = {
    "success": True,
    "data": {
        "period": {"start": "2025-12-04", "end": "2026-12-04"},
        "total_revenue": 372453.0,
        "total_orders": 1361,
        "avg_order_value": 273.66,
        "revenue_growth_pct": None,
        "discounted_orders": 559,
        "discount_spend": 46815.6,
        "gross_profit": 216790.5,
        "gross_margin_pct": 58.21,
    },
    "filters": {"order_status": "completed"},
    "meta": {"currency": "INR"},
}


@router.get(
    "/summary",
    summary="Revenue summary",
    description=(
        "Total revenue, orders, AOV, growth against the baseline the response names in "
        "comparison_basis and previous_period (the equal-length window before the selection, "
        "or the first half of it when the dataset has no earlier data), discount activity and "
        "gross profit. Revenue = SUM(orders.order_value) for "
        "completed, non-returned orders; order_value is the post-discount amount charged, so "
        "payments, items and deliveries are never re-summed into it."
    ),
    responses={200: {"content": {"application/json": {"example": SUMMARY_EXAMPLE}}}},
)
def get_summary(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(revenue_service.summary(db, filters), filters)


@router.get(
    "/monthly",
    summary="Monthly revenue",
    description="Revenue, orders and AOV for every month in the window; empty months are zero-filled.",
)
def get_monthly(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(revenue_service.monthly(db, filters), filters)


@router.get(
    "/weekly",
    summary="Weekly revenue",
    description=(
        "Revenue, orders and AOV per Sunday-start week, with strongest and weakest weeks. "
        "The first and last week of a window are flagged when they are partial."
    ),
)
def get_weekly(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(revenue_service.weekly(db, filters), filters)


@router.get(
    "/growth",
    summary="Revenue growth",
    description=(
        "Month-on-month and year-on-year growth. Growth is null when the comparison month "
        "has no data or zero revenue; partial months are flagged."
    ),
)
def get_growth(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(revenue_service.growth(db, filters), filters)


@router.get(
    "/by-weekday",
    summary="Revenue by weekday",
    description=(
        "Revenue, orders and per-day averages by weekday, plus weekend versus weekday "
        "comparison using revenue per calendar day."
    ),
)
def get_by_weekday(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(revenue_service.by_weekday(db, filters), filters)


@router.get(
    "/by-hour",
    summary="Revenue by hour",
    description=(
        "Revenue and orders for each hour of the day from the order timestamps, with peak "
        "hour, time bands and timestamp coverage."
    ),
)
def get_by_hour(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(revenue_service.by_hour(db, filters), filters)


@router.get(
    "/daily",
    summary="Daily revenue",
    description="Revenue, orders and AOV for every day in the window (730-day maximum span).",
)
def get_daily(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(revenue_service.daily(db, filters), filters)


@router.get(
    "/by-city",
    summary="Revenue by city",
    description="Revenue, orders, AOV and revenue share per city.",
)
def get_by_city(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(revenue_service.by_city(db, filters), filters)


@router.get(
    "/by-category",
    summary="Revenue by product category",
    description=(
        "Item-level revenue, units, orders, gross profit and margin per category. "
        "Values are item-level and can differ from order-level revenue because order_value "
        "reflects the post-discount amount charged."
    ),
)
def get_by_category(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(revenue_service.by_category(db, filters), filters)


@router.get(
    "/by-category/trend",
    summary="Monthly category revenue trend",
    description=(
        "Item-level revenue and units per category for every month in the window, with each "
        "category's total and share. Zero months are included."
    ),
)
def get_category_trend(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(revenue_service.category_trend(db, filters), filters)


@router.get(
    "/insights",
    summary="Automated revenue insights",
    description=(
        "Rule-based observations generated from the filtered data: revenue versus order volume, "
        "AOV movement, city concentration and growth, category share loss and weekend effects. "
        "Each insight includes its supporting metric, interpretation and suggested action; rules "
        "that cannot be evaluated are skipped, never estimated."
    ),
)
def get_insights(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(revenue_service.insights(db, filters), filters)


@router.get(
    "/export",
    summary="Export revenue report (CSV)",
    description=(
        "CSV export of the filtered summary KPIs, monthly series, city table, category table "
        "and weekday breakdown, using the same calculations as the JSON endpoints."
    ),
)
def export_revenue(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Response:
    content, filename = revenue_service.export_csv(db, filters)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="{}"'.format(filename)},
    )
