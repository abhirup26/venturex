"""Phase 11 enterprise intelligence endpoints."""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import envelope, get_db, get_filters
from app.services import decision_intelligence_service as di
from app.services import enterprise_intelligence_service as ei
from app.services.filters import Filters

router = APIRouter(prefix="/enterprise", tags=["enterprise-intelligence"])


class WhatIfRequest(BaseModel):
    price_change_pct: float = Field(0.0, ge=-90, le=300)
    volume_change_pct: float = Field(0.0, ge=-100, le=500)
    product_cost_change_pct: float = Field(0.0, ge=-90, le=300)
    marketing_spend_change_pct: float = Field(0.0, ge=-100, le=500)
    operating_expense_change_pct: float = Field(0.0, ge=-100, le=500)
    retention_rate_change_pct: float = Field(0.0, ge=-100, le=500)
    sales_target_change_pct: float = Field(0.0, ge=-90, le=500)
    customer_acquisition_budget_change_pct: float = Field(0.0, ge=-100, le=500)
    marketing_spend_override: Optional[float] = Field(None, ge=0, le=1000000000)
    operating_expense_override: Optional[float] = Field(None, ge=0, le=1000000000)
    customer_acquisition_budget_override: Optional[float] = Field(None, ge=0, le=1000000000)


class AlertConfigRequest(BaseModel):
    thresholds: Dict[str, float] = Field(default_factory=dict)
    notifications: Dict[str, Any] = Field(default_factory=dict)


@router.get("/command-center", summary="Executive intelligence command center")
def command_center(
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(ei.command_center(db, filters), filters=filters)


@router.get("/decisions", summary="AI business decision engine")
def decision_engine(
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(ei.decisions(db, filters), filters=filters)


@router.get("/forecasts", summary="Predictive business intelligence")
def predictive_intelligence(
    horizon_days: int = Query(30, ge=7, le=365),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return envelope(ei.forecasts(db, horizon_days=horizon_days))


@router.get("/alerts", summary="Automated business alerts")
def business_alerts(
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    config = ei.get_alert_config(db)
    return envelope(ei.enterprise_alerts(db, filters, config), filters=filters)


@router.get("/alerts/config", summary="Get alert thresholds and notification preferences")
def read_alert_config(db: Session = Depends(get_db)) -> Dict[str, Any]:
    return envelope(ei.get_alert_config(db))


@router.put("/alerts/config", summary="Update alert thresholds and notification preferences")
def update_alert_config(
    payload: AlertConfigRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        config = ei.save_alert_config(db, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return envelope({"saved": True, "config": config}, meta={"saved": True})


@router.post("/simulate", summary="What-if business simulator")
def simulate(
    payload: WhatIfRequest,
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    data = di.simulate(db, filters, payload.model_dump())
    return envelope(data, filters=filters, meta={"simulation_only": True})


@router.get("/comparisons", summary="Advanced business comparisons")
def comparisons(
    kind: str = Query("period", description="period, product, city, campaign or actual_vs_predicted"),
    left: Optional[str] = Query(None),
    right: Optional[str] = Query(None),
    horizon_days: int = Query(30, ge=7, le=365),
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    try:
        data = ei.comparisons(
            db,
            filters,
            kind=kind,
            left=left,
            right=right,
            horizon_days=horizon_days,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return envelope(data, filters=filters)


@router.get("/comparisons/export", summary="Download comparison as CSV")
def export_comparison(
    kind: str = Query("period"),
    left: Optional[str] = Query(None),
    right: Optional[str] = Query(None),
    horizon_days: int = Query(30, ge=7, le=365),
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Response:
    try:
        data = ei.comparisons(
            db,
            filters,
            kind=kind,
            left=left,
            right=right,
            horizon_days=horizon_days,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    content = ei.comparison_csv(data)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="venturex-comparison-{kind}.csv"'},
    )
