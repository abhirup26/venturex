"""Phase 4 predictive intelligence endpoints."""

import logging
import time
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import envelope, get_db
from app.core.config import settings
from app.ml import service as ml_service
from app.ml.classification import explain_predictions, predict_churn, predict_purchase
from app.ml.demand import predict_demand
from app.ml.sales_forecast import predict_sales

router = APIRouter(prefix="/ml", tags=["ml"])
logger = logging.getLogger(__name__)


def _handle_prediction_error(operation: str, exc: Exception) -> None:
    logger.exception("ML operation failed: %s", operation)
    raise HTTPException(status_code=500, detail=f"{operation} could not be completed.")


@router.get("/sales-forecast", summary="Sales and revenue forecast")
def read_sales_forecast(
    db: Session = Depends(get_db),
    horizon: int = Query(7, ge=1, le=365, description="Forecast horizon in days."),
    city_id: Optional[int] = Query(None, ge=1),
    category: Optional[str] = Query(None, max_length=100),
) -> Dict[str, Any]:
    try:
        ml_service.ensure_models(db)
        data = predict_sales(db, horizon=horizon, city_id=city_id, category=category)
        return envelope(data)
    except HTTPException:
        raise
    except Exception as exc:
        _handle_prediction_error("Sales forecast", exc)


@router.get("/churn", summary="Customer churn predictions")
def read_churn(
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
    horizon_days: int = Query(90, ge=1, le=365, description="Prediction horizon in days."),
) -> Dict[str, Any]:
    try:
        ml_service.ensure_models(db)
        data = predict_churn(db, horizon_days=horizon_days)
        if data.get("predictions"):
            data["predictions"] = data["predictions"][:limit]
        return envelope(data)
    except HTTPException:
        raise
    except Exception as exc:
        _handle_prediction_error("Churn prediction", exc)


@router.get("/purchase-probability", summary="Customer purchase predictions")
def read_purchase(
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
    horizon_days: int = Query(90, ge=1, le=365, description="Prediction horizon in days."),
) -> Dict[str, Any]:
    try:
        ml_service.ensure_models(db)
        data = predict_purchase(db, horizon_days=horizon_days)
        if data.get("predictions"):
            data["predictions"] = data["predictions"][:limit]
        return envelope(data)
    except HTTPException:
        raise
    except Exception as exc:
        _handle_prediction_error("Purchase prediction", exc)


@router.get("/demand", summary="Product demand forecast")
def read_demand(
    db: Session = Depends(get_db),
    product_id: Optional[int] = Query(None, ge=1),
    category: Optional[str] = Query(None, max_length=100),
    horizon: int = Query(7, ge=1, le=90),
) -> Dict[str, Any]:
    try:
        ml_service.ensure_models(db)
        data = predict_demand(db, product_id=product_id, category=category, horizon=horizon)
        return envelope(data)
    except HTTPException:
        raise
    except Exception as exc:
        _handle_prediction_error("Demand forecast", exc)


@router.get("/explanations", summary="Feature contributions for the highest-risk customers")
def read_explanations(
    db: Session = Depends(get_db),
    limit: int = Query(10, ge=1, le=100),
) -> Dict[str, Any]:
    """Explain the highest-risk customers with per-feature contributions.

    This is explainability for the trained churn model. It does not retrain or
    change the model.
    """
    try:
        ml_service.ensure_models(db)
        data = explain_predictions(db, limit=limit)
        return envelope(data)
    except HTTPException:
        raise
    except Exception as exc:
        _handle_prediction_error("Model explanations", exc)


@router.get("/forecast-interval", summary="Forecast with a labeled prediction interval")
def read_forecast_interval(
    db: Session = Depends(get_db),
    horizon: int = Query(14, ge=1, le=90),
) -> Dict[str, Any]:
    """Return a sales forecast with its prediction interval and method.

    The interval is labelled as a prediction interval (not a confidence
    interval) and states its assumptions. Coverage is not claimed; it is
    measured separately by the evaluation harness.
    """
    try:
        ml_service.ensure_models(db)
        from app.ml.sales_forecast import predict_sales

        data = predict_sales(db, horizon=horizon)
        if data.get("status") != "ready":
            return envelope({"status": data.get("status", "not_ready"), "forecasts": []})
        interval = data.get("prediction_interval") or {}
        return envelope(
            {
                "status": "ready",
                "model": data.get("model"),
                "horizon_days": horizon,
                "prediction_interval": interval,
                "forecasts": data.get("forecasts", []),
                "note": (
                    "The bounds are a prediction interval for a single future day. "
                    "They are not a confidence interval for an average and are not a guarantee."
                ),
            }
        )
    except HTTPException:
        raise
    except Exception as exc:
        _handle_prediction_error("Forecast interval", exc)


@router.get("/models", summary="Model performance and status")
def read_models(db: Session = Depends(get_db)) -> Dict[str, Any]:
    try:
        ml_service.ensure_models(db)
        return envelope(ml_service.model_performance())
    except HTTPException:
        raise
    except Exception as exc:
        _handle_prediction_error("Model performance", exc)


@router.get("/recommendations", summary="Predictive recommendations")
def read_recommendations(db: Session = Depends(get_db)) -> Dict[str, Any]:
    try:
        ml_service.ensure_models(db)
        return envelope({"recommendations": ml_service.predictive_recommendations(db)})
    except HTTPException:
        raise
    except Exception as exc:
        _handle_prediction_error("Predictive recommendations", exc)


@router.post("/retrain", summary="Controlled model retraining")
def retrain(
    db: Session = Depends(get_db),
    x_ml_retrain_key: Optional[str] = Header(None, alias="X-ML-Retrain-Key"),
) -> Dict[str, Any]:
    expected_key = settings.ml_retrain_api_key
    if expected_key and x_ml_retrain_key != expected_key:
        raise HTTPException(status_code=403, detail="Retraining requires a valid X-ML-Retrain-Key header.")
    try:
        started = time.perf_counter()
        data = ml_service.retrain_all(db)
        elapsed = round((time.perf_counter() - started) * 1000, 2)
        return envelope(data, meta={"retrain_time_ms": elapsed})
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Model retraining failed")
        raise HTTPException(status_code=500, detail="Model retraining could not be completed.")
