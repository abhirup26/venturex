"""Phase 5.2 decision intelligence endpoints."""

import time
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import envelope, get_db, get_filters
from app.services import decision_intelligence_service as di
from app.services.filters import Filters


class WhatIfRequest(BaseModel):
    price_change_pct: float = Field(0.0, ge=-90, le=300, description="Percentage change in product price.")
    volume_change_pct: float = Field(0.0, ge=-100, le=500, description="Percentage change in sales volume.")
    product_cost_change_pct: float = Field(0.0, ge=-90, le=300, description="Percentage change in product cost.")
    marketing_spend_change_pct: float = Field(0.0, ge=-100, le=500, description="Percentage change in marketing spend.")
    operating_expense_change_pct: float = Field(0.0, ge=-100, le=500, description="Percentage change in operating expenses.")
    retention_rate_change_pct: float = Field(0.0, ge=-100, le=500, description="Percentage change in customer retention rate.")
    sales_target_change_pct: float = Field(0.0, ge=-90, le=500, description="Percentage change in the sales target.")
    customer_acquisition_budget_change_pct: float = Field(0.0, ge=-100, le=500, description="Percentage change in customer acquisition budget.")
    marketing_spend_override: Optional[float] = Field(None, ge=0, le=1000000000, description="Optional hypothetical marketing spend baseline.")
    operating_expense_override: Optional[float] = Field(None, ge=0, le=1000000000, description="Optional hypothetical operating expense baseline.")
    customer_acquisition_budget_override: Optional[float] = Field(None, ge=0, le=1000000000, description="Optional hypothetical customer acquisition budget baseline.")


router = APIRouter(prefix="/decision-intelligence", tags=["decision-intelligence"])


@router.get("/opportunities", summary="Business opportunity detection")
def read_opportunities(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    start = time.perf_counter()
    data = di.opportunities(db, filters, limit=limit, offset=offset)
    elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
    return envelope(data, filters=filters, meta={"processing_time_ms": elapsed_ms})


@router.get("/recommendations", summary="Smart business recommendations")
def read_smart_recommendations(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    start = time.perf_counter()
    data = di.smart_recommendations(db, filters, limit=limit, offset=offset)
    elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
    return envelope(data, filters=filters, meta={"processing_time_ms": elapsed_ms})


@router.post("/what-if", summary="What-if business simulation")
def run_what_if(
    payload: WhatIfRequest,
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    start = time.perf_counter()
    data = di.simulate(db, filters, payload.model_dump())
    elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
    return envelope(data, filters=filters, meta={"processing_time_ms": elapsed_ms})


@router.get("/data-quality", summary="Data completeness and quality audit")
def read_data_quality(
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    start = time.perf_counter()
    data = di.data_quality(db, filters)
    elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
    return envelope(data, filters=filters, meta={"processing_time_ms": elapsed_ms})
