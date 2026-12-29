from __future__ import annotations

import gc
import threading
import time
from typing import Any, Dict

from sqlalchemy.orm import Session

from app.ml.classification import predict_churn, predict_purchase, train_churn, train_purchase
from app.ml.demand import predict_demand, train_demand
from app.ml.model_store import load_metadata, model_status
from app.ml.sales_forecast import predict_sales, train_sales


MODEL_NAMES = ["sales_forecast", "churn", "purchase", "demand"]

# One training run at a time per process. Several ML endpoints are often
# requested together (the predictive page sends six at once). Without this
# lock every request trains every missing model, which doubles memory use and
# can kill a small (512 MB) container.
_ENSURE_LOCK = threading.Lock()

_PREDICTION_CACHE: dict[str, tuple[float, Any]] = {}
_CACHE_TTL_SECONDS = 300


def _cache_key(name: str, **kwargs) -> str:
    return name + ":" + ":".join(f"{k}={v}" for k, v in sorted(kwargs.items()))


def cached(name: str, factory, **kwargs):
    key = _cache_key(name, **kwargs)
    now = time.time()
    if key in _PREDICTION_CACHE:
        cached_at, value = _PREDICTION_CACHE[key]
        if now - cached_at < _CACHE_TTL_SECONDS:
            return value
    value = factory()
    _PREDICTION_CACHE[key] = (now, value)
    return value


def clear_prediction_cache() -> None:
    _PREDICTION_CACHE.clear()
    from app.ml import cache as prediction_cache

    prediction_cache.clear_all()


def _train_missing_models(db: Session) -> None:
    for name in MODEL_NAMES:
        meta = load_metadata(name)
        if meta is None:
            if name == "sales_forecast":
                train_sales(db)
            elif name == "churn":
                train_churn(db)
            elif name == "purchase":
                train_purchase(db)
            elif name == "demand":
                train_demand(db)
    # Release the temporary training frames before the next request runs.
    gc.collect()


def ensure_models(db: Session) -> None:
    if all(load_metadata(name) is not None for name in MODEL_NAMES):
        return
    with _ENSURE_LOCK:
        # Another request may have finished the training while we waited.
        if all(load_metadata(name) is not None for name in MODEL_NAMES):
            return
        _train_missing_models(db)


def retrain_all(db: Session) -> Dict[str, Any]:
    with _ENSURE_LOCK:
        clear_prediction_cache()
        from app.ml.model_store import clear_cache

        clear_cache()
        results = {}
        results["sales_forecast"] = train_sales(db)
        results["churn"] = train_churn(db)
        results["purchase"] = train_purchase(db)
        results["demand"] = train_demand(db)
        gc.collect()
    return results


def model_performance() -> Dict[str, Any]:
    out = {}
    for name in MODEL_NAMES:
        out[name] = model_status(name)
    return out


def predictive_recommendations(db: Session) -> list:
    recs = []
    # Sales forecast
    try:
        sales = cached("sales", lambda: predict_sales(db, horizon=30), horizon=30)
        if sales.get("status") == "ready":
            forecasts = sales.get("forecasts", [])
            if forecasts:
                first = forecasts[0]["predicted_revenue"]
                last = forecasts[-1]["predicted_revenue"]
                if last < first * 0.9:
                    recs.append({
                        "issue": "Expected sales decline over next 30 days",
                        "supporting_data": f"Forecast falls from {first} to {last}",
                        "prediction": "Sales forecast model",
                        "action": "Review pricing, promotions and marketing spend",
                        "priority": "High",
                        "expected_impact": "May stabilise revenue; not guaranteed",
                    })
    except Exception:
        pass
    # Churn
    try:
        churn = cached("churn", lambda: predict_churn(db))
        if churn.get("status") == "ready":
            high = [p for p in churn["predictions"] if p.get("risk_category") == "High"]
            if high:
                recs.append({
                    "issue": f"{len(high)} customers at high churn risk",
                    "supporting_data": "Churn model probabilities",
                    "prediction": "Customer churn model",
                    "action": "Launch retention campaign for high-risk customers",
                    "priority": "High",
                    "expected_impact": "May reduce churn; not guaranteed",
                })
    except Exception:
        pass
    # Purchase
    try:
        purchase = cached("purchase", lambda: predict_purchase(db))
        if purchase.get("status") == "ready":
            low = [p for p in purchase["predictions"] if p.get("purchase_probability", 0) < 0.3]
            if low:
                recs.append({
                    "issue": f"{len(low)} customers unlikely to purchase soon",
                    "supporting_data": "Purchase probability model",
                    "prediction": "Customer purchase model",
                    "action": "Send engagement or reactivation offers",
                    "priority": "Medium",
                    "expected_impact": "May lift repeat purchases; not guaranteed",
                })
    except Exception:
        pass
    # Demand
    try:
        demand = cached("demand", lambda: predict_demand(db, horizon=7), horizon=7)
        if demand.get("status") == "ready":
            declining = []
            for p in demand["predictions"]:
                vals = [x["predicted_quantity"] for x in p["forecast"]]
                if len(vals) >= 2 and vals[-1] < vals[0] * 0.8:
                    declining.append(p["name"])
            if declining:
                recs.append({
                    "issue": f"Declining demand for {len(declining)} products",
                    "supporting_data": ", ".join(declining[:5]),
                    "prediction": "Product demand model",
                    "action": "Review assortment, pricing and availability",
                    "priority": "Medium",
                    "expected_impact": "May protect sales; not guaranteed",
                })
    except Exception:
        pass
    return recs
