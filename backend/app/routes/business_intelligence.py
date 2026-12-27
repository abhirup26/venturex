"""Phase 3 advanced business intelligence endpoints."""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import envelope, get_db, get_filters
from app.services import business_intelligence_service as bi
from app.services.filters import Filters

router = APIRouter(prefix="/business-intelligence", tags=["business-intelligence"])


@router.get("/insights", summary="Automated business insights")
def read_insights(
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(bi.insights(db, filters), filters=filters)


@router.get("/profitability", summary="Advanced profitability intelligence")
def read_profitability(
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(bi.profitability_intelligence(db, filters), filters=filters)


@router.get("/clv", summary="Customer lifetime value analytics")
def read_clv(
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(bi.clv_analytics(db, filters), filters=filters)


@router.get("/marketing-roi", summary="Marketing ROI intelligence")
def read_marketing_roi(
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(bi.marketing_roi(db, filters), filters=filters)


@router.get("/comparisons", summary="Business performance comparisons")
def read_comparisons(
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
    period: Optional[str] = Query(None, description="month, quarter or year for a single period comparison"),
    left_city_id: Optional[int] = Query(None),
    right_city_id: Optional[int] = Query(None),
    left_category: Optional[str] = Query(None),
    right_category: Optional[str] = Query(None),
) -> Dict[str, Any]:
    data = bi.comparisons(
        db,
        filters,
        period=period,
        left_city_id=left_city_id,
        right_city_id=right_city_id,
        left_category=left_category,
        right_category=right_category,
    )
    return envelope(data, filters=filters)


@router.get("/alerts", summary="Business performance alerts")
def read_alerts(
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
    revenue_drop_pct: float = Query(10.0, ge=0),
    margin_drop_pp: float = Query(5.0, ge=0),
    product_drop_pct: float = Query(25.0, ge=0),
    customer_drop_pct: float = Query(10.0, ge=0),
    marketing_roi_target: float = Query(100.0),
    revenue_min: Optional[float] = Query(None),
) -> Dict[str, Any]:
    data = bi.alerts(
        db,
        filters,
        revenue_drop_pct=revenue_drop_pct,
        margin_drop_pp=margin_drop_pp,
        product_drop_pct=product_drop_pct,
        customer_drop_pct=customer_drop_pct,
        marketing_roi_target=marketing_roi_target,
        revenue_min=revenue_min,
    )
    return envelope(data, filters=filters)


@router.get("/executive-summary", summary="Executive business summary")
def read_executive_summary(
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(bi.executive_summary(db, filters), filters=filters)
