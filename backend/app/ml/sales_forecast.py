from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.ml import cache as prediction_cache

import numpy as np
import pandas as pd

from app.ml.data import daily_revenue
from app.ml.forecasting import best_model, evaluate_models, forecast, mae, mape, rmse
from app.ml.model_store import load_metadata, save_model


def train_sales(db, city_id: Optional[int] = None, category: Optional[str] = None) -> Dict[str, Any]:
    daily = daily_revenue(db, city_id=city_id, category=category)
    if daily.empty or len(daily) < 30:
        return {"status": "not_ready", "reason": "Insufficient historical data"}
    series = daily["revenue"]
    metrics = evaluate_models(series)
    chosen = min(metrics, key=lambda name: metrics[name]["mae"])
    baseline_mae = metrics["naive"]["mae"]
    status = "ready" if metrics[chosen]["mae"] <= baseline_mae * 1.05 else "not_ready"
    metadata = {
        "model_name": chosen,
        "algorithm": chosen,
        "target": "daily_revenue",
        "version": "4.1",
        "city_id": city_id,
        "category": category,
        "row_count": int(len(series)),
        "date_start": str(daily["day"].min().date()),
        "date_end": str(daily["day"].max().date()),
        "trained_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "metrics": metrics,
        "best_metrics": metrics[chosen],
        "baseline_mae": baseline_mae,
        "quality_gate": "passed" if status == "ready" else "failed",
        "quality_reason": None if status == "ready" else "Selected model did not beat the naive baseline",
        "data_limitations": [
            "Only 12 months of synthetic demo data are available.",
            "Holiday and promotion effects are not explicitly modelled.",
        ],
        "status": status,
    }
    save_model("sales_forecast", chosen, metadata)
    return metadata


def predict_sales(db, horizon: int = 7, city_id: Optional[int] = None, category: Optional[str] = None) -> Dict[str, Any]:
    if horizon is None or horizon < 1:
        return {"status": "ready", "horizon_days": 0, "model": None, "metrics": None, "forecasts": [], "actual_vs_predicted": [], "historical": []}
    cache_params = {"horizon": horizon, "city_id": city_id, "category": category}
    cached = prediction_cache.get("sales_forecast", cache_params)
    if cached is not None:
        return cached
    meta = load_metadata("sales_forecast")
    if meta is None or meta.get("status") != "ready":
        # train on demand
        meta = train_sales(db, city_id=city_id, category=category)
        if meta.get("status") != "ready":
            return {"status": "not_ready", "forecasts": []}
    daily = daily_revenue(db, city_id=city_id, category=category)
    if daily.empty:
        return {"status": "not_ready", "forecasts": []}
    series = daily["revenue"]
    model_name = meta.get("model_name", "naive")
    pred, (lower, upper), interval_info = forecast(series, horizon, model_name)
    future_dates = pd.date_range(daily["day"].max() + pd.Timedelta(days=1), periods=horizon, freq="D")
    forecasts = []
    for i, d in enumerate(future_dates):
        forecasts.append({
            "date": str(d.date()),
            "predicted_revenue": round(float(pred[i]), 2),
            "lower_bound": round(float(lower[i]), 2),
            "upper_bound": round(float(upper[i]), 2),
        })
    # Actual vs predicted on holdout (last horizon days) for display
    actual_vs_predicted = []
    if len(series) > horizon:
        holdout = series.iloc[-horizon:]
        holdout_dates = daily["day"].iloc[-horizon:]
        prior = series.iloc[:-horizon]
        p2, _, _ = forecast(prior, horizon, model_name)
        for i in range(horizon):
            actual_vs_predicted.append({
                "date": str(holdout_dates.iloc[i].date()),
                "actual": round(float(holdout.iloc[i]), 2),
                "predicted": round(float(p2[i]), 2),
            })
    result = {
        "status": "ready",
        "horizon_days": horizon,
        "model": model_name,
        "model_version": meta.get("version"),
        "trained_at": meta.get("trained_at"),
        "prediction_date": datetime.now(timezone.utc).date().isoformat(),
        "metrics": meta.get("best_metrics"),
        "evaluation": meta.get("best_metrics"),
        "data_limitations": meta.get("data_limitations", []),
        "output_type": "trained_model",
        "prediction_interval": interval_info,
        "forecasts": forecasts,
        "actual_vs_predicted": actual_vs_predicted,
        "historical": [{"date": str(r["day"].date()), "revenue": round(float(r["revenue"]), 2)} for r in daily.tail(30).to_dict("records")],
    }
    prediction_cache.set_value("sales_forecast", cache_params, result, meta.get("version") or "unknown", 300)
    return result
