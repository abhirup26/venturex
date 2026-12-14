"""Overview endpoints: dashboard KPIs, trends, city and category performance."""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import envelope, get_db, get_filters
from app.services import overview_service
from app.services.filters import Filters

router = APIRouter(prefix="/overview", tags=["overview"])

KPI_EXAMPLE = {
    "success": True,
    "data": {
        "period": {"start": "2025-12-04", "end": "2026-12-04"},
        "kpis": [
            {
                "id": "total_revenue",
                "label": "Net revenue",
                "value": 372453.0,
                "format": "currency",
                "suffix": None,
                "available": True,
                "note": None,
            }
        ],
    },
    "filters": {"start_date": None, "order_status": "completed"},
    "meta": {"currency": "INR", "data_source": "SYNTHETIC DEMO DATA"},
}


@router.get(
    "/kpis",
    summary="Headline business KPIs",
    description=(
        "Returns the dashboard KPI set for the filtered window: revenue, orders, AOV, "
        "gross profit and margin, contribution profit and margin, active customers, "
        "repeat purchase rate, retention rate, revenue growth and discount spend. "
        "Only completed, non-returned orders count as sales. Growth and retention report the "
        "baseline they used in `comparison.basis` (the equal-length window before the "
        "selection, or its first half when the dataset has no earlier data). Metrics that "
        "cannot be computed return null with available: false."
    ),
    responses={200: {"content": {"application/json": {"example": KPI_EXAMPLE}}}},
)
def get_kpis(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(overview_service.kpis(db, filters), filters)


@router.get(
    "/revenue-trend",
    summary="Revenue trend series",
    description="Revenue, orders and AOV per day, week or month. Missing periods are returned as zeros.",
)
def get_revenue_trend(
    granularity: str = Query("month", description="day | week | month"),
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(overview_service.revenue_trend(db, filters, granularity), filters)


@router.get(
    "/city-performance",
    summary="Revenue and margin by city",
    description="Order-level revenue, COGS, gross profit and gross margin per city, with revenue share.",
)
def get_city_performance(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(overview_service.city_performance(db, filters), filters)


@router.get(
    "/category-performance",
    summary="Revenue and margin by product category",
    description=(
        "Item-level revenue, units, orders, gross profit and margin per product category. "
        "Category revenue is based on order_item.line_value so the shares reconcile to 100%."
    ),
)
def get_category_performance(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(overview_service.category_performance(db, filters), filters)
