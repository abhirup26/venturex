from __future__ import annotations

import numpy as np
import pandas as pd
from datetime import datetime, timezone

from app.ml import cache as prediction_cache

from app.ml.model_store import load_metadata, load_model


def build_demand_frame(db) -> pd.DataFrame:
    from app.ml.data import load_order_items, load_orders

    orders = load_orders(db)
    items = load_order_items(db)
    merged = items.merge(orders[["order_id", "order_date"]], on="order_id", how="inner")
    merged["day"] = merged["order_date"].dt.date
    daily = merged.groupby(["product_id", "name", "category", "day"], as_index=False)["quantity"].sum()
    daily["day"] = pd.to_datetime(daily["day"])
    frames = []
    for pid, g in daily.groupby("product_id"):
        full = pd.date_range(daily["day"].min(), daily["day"].max(), freq="D")
        g = g.set_index("day").reindex(full).fillna({"quantity": 0})
        g.index.name = "day"
        g = g.reset_index()
        g["product_id"] = pid
        g["name"] = g["name"].ffill().bfill()
        g["category"] = g["category"].ffill().bfill()
        g["quantity"] = g["quantity"].fillna(0).astype(int)
        frames.append(g)
    if not frames:
        return pd.DataFrame()
    df = pd.concat(frames, ignore_index=True)
    df["product_code"] = pd.factorize(df["product_id"])[0]
    df["day_of_week"] = df["day"].dt.dayofweek
    df["month"] = df["day"].dt.month
    df["time_index"] = (df["day"] - df["day"].min()).dt.days
    df = df.sort_values(["product_id", "day"])
    df["lag_1"] = df.groupby("product_id")["quantity"].shift(1).fillna(0)
    df["lag_7"] = df.groupby("product_id")["quantity"].shift(7).fillna(0)
    df["rolling_7"] = df.groupby("product_id")["quantity"].transform(lambda s: s.shift(1).rolling(7, min_periods=1).mean()).fillna(0)
    return df


def train_demand(db):
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.metrics import mean_absolute_error, mean_squared_error

    df = build_demand_frame(db)
    if df.empty or len(df) < 50:
        return {"status": "not_ready", "reason": "Insufficient data"}
    feature_cols = ["product_code", "day_of_week", "month", "time_index", "lag_1", "lag_7", "rolling_7"]
    X = df[feature_cols]
    y = df["quantity"]
    cutoff_day = df["day"].quantile(0.8)
    train_mask = df["day"] <= cutoff_day
    X_train, y_train = X[train_mask], y[train_mask]
    X_test, y_test = X[~train_mask], y[~train_mask]
    # Keep the model small: on the 512 MB free Render instance an unlimited
    # 200-tree forest was 93 MB on disk and pushed RSS close to the limit.
    # A single job also avoids copying the training data across workers.
    model = RandomForestRegressor(
        n_estimators=100,
        max_depth=12,
        min_samples_leaf=5,
        random_state=42,
        n_jobs=1,
    )
    model.fit(X_train, y_train)
    pred = model.predict(X_test)
    metrics = {
        "mae": float(mean_absolute_error(y_test, pred)),
        "rmse": float(mean_squared_error(y_test, pred, squared=False)),
    }
    # Quality gate: reject if worse than a naive baseline (predict training mean).
    baseline_pred = np.repeat(float(y_train.mean()), len(y_test))
    baseline_mae = float(mean_absolute_error(y_test, baseline_pred))
    status = "ready" if metrics["mae"] <= baseline_mae else "not_ready"
    reason = None if status == "ready" else "Model did not beat the training-mean baseline"
    metadata = {
        "model_name": "demand_random_forest",
        "algorithm": "random_forest",
        "target": "daily_quantity",
        "version": "4.1",
        "row_count": int(len(df)),
        "metrics": metrics,
        "baseline_mae": baseline_mae,
        "quality_gate": "passed" if status == "ready" else "failed",
        "quality_reason": reason,
        "feature_importance": dict(zip(feature_cols, [float(x) for x in model.feature_importances_])),
        "trained_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "data_limitations": [
            "Demand is sparse for many products.",
            "The trained model did not beat the zero baseline.",
        ],
        "status": status,
    }
    from app.ml.model_store import save_model

    save_model("demand", model, metadata)
    return metadata


def predict_demand(db, product_id=None, category=None, horizon: int = 7):
    from app.ml.model_store import load_metadata, load_model

    cache_params = {"product_id": product_id, "category": category, "horizon": horizon}
    cached = prediction_cache.get("demand", cache_params)
    if cached is not None:
        return cached
    model = load_model("demand")
    meta = load_metadata("demand")
    model_ready = not (model is None or meta is None or meta.get("status") != "ready")
    if not model_ready:
        # Fall back to a simple trailing-average baseline and label it clearly.
        df = build_demand_frame(db)
        if product_id is not None:
            df = df[df["product_id"] == product_id]
        if category is not None:
            df = df[df["category"] == category]
        if df.empty:
            return {"status": "baseline", "predictions": [], "note": "Demand model failed its quality gate; showing a simple trailing-average baseline."}
        results = []
        for pid, g in df.groupby("product_id"):
            g = g.sort_values("day")
            history = [float(x) for x in g["quantity"].tolist()]
            baseline = float(sum(history[-7:]) / max(1, min(7, len(history)))) if history else 0.0
            last_day = g["day"].max()
            preds = [{"date": str((last_day + pd.Timedelta(days=i)).date()), "predicted_quantity": round(max(0.0, baseline), 2)} for i in range(1, horizon + 1)]
            results.append({
                "product_id": pid,
                "name": g["name"].iloc[-1],
                "category": g["category"].iloc[-1],
                "forecast": preds,
                "total_predicted": round(sum(p["predicted_quantity"] for p in preds), 2),
                "model_based": False,
                "data_quality": "baseline_only",
            })
        result = {
            "status": "baseline",
            "horizon_days": horizon,
            "model": "trailing_average",
            "model_version": "baseline",
            "trained_at": None,
            "prediction_date": datetime.now(timezone.utc).date().isoformat(),
            "evaluation": {"baseline_mae": meta.get("baseline_mae") if meta else None},
            "data_limitations": [
                "Demand model failed its quality gate.",
                "Predictions are trailing-average baseline estimates.",
            ],
            "output_type": "baseline_estimate",
            "predictions": results,
            "note": "Demand model failed its quality gate; showing a simple trailing-average baseline.",
        }
        prediction_cache.set_value("demand", cache_params, result, "baseline", 300)
        return result
    df = build_demand_frame(db)
    if product_id is not None:
        df = df[df["product_id"] == product_id]
    if category is not None:
        df = df[df["category"] == category]
    if df.empty:
        return {"status": "ready", "predictions": []}

    feature_cols = ["product_code", "day_of_week", "month", "time_index", "lag_1", "lag_7", "rolling_7"]
    day_min = df["day"].min()
    sufficient = []
    sparse = []
    for pid, g in df.groupby("product_id"):
        g = g.sort_values("day")
        history = [float(x) for x in g["quantity"].tolist()]
        if len(history) < 14 or sum(1 for x in history if x > 0) < 3:
            sparse.append((pid, g, history))
        else:
            sufficient.append((pid, g, history))

    # Forecasts keyed by product.
    forecasts = {pid: [] for pid, _, _ in sufficient}
    histories = {pid: list(hist) for pid, _, hist in sufficient}
    product_info = {pid: (g["name"].iloc[-1], g["category"].iloc[-1], int(g["product_code"].iloc[-1]), g["day"].max()) for pid, g, _ in sufficient}

    for _ in range(horizon):
        rows = []
        pids = []
        for pid, _, _ in sufficient:
            g_name, g_cat, product_code, last_day = product_info[pid]
            work = histories[pid]
            future_day = last_day + pd.Timedelta(days=len(forecasts[pid]) + 1)
            lag_1 = work[-1] if work else 0.0
            lag_7 = work[-7] if len(work) >= 7 else (work[0] if work else 0.0)
            rolling_7 = float(sum(work[-7:]) / max(1, min(7, len(work)))) if work else 0.0
            rows.append([
                product_code,
                int(future_day.dayofweek),
                int(future_day.month),
                int((future_day - day_min).days),
                float(lag_1),
                float(lag_7),
                rolling_7,
            ])
            pids.append(pid)
        if rows:
            predicted = model.predict(rows)
            for pid, value in zip(pids, predicted):
                value = max(0.0, float(value))
                last_day = product_info[pid][3]
                step = len(forecasts[pid]) + 1
                forecasts[pid].append({"date": str((last_day + pd.Timedelta(days=step)).date()), "predicted_quantity": round(value, 2)})
                histories[pid].append(value)

    results = []
    for pid, g, history in sufficient:
        preds = forecasts[pid]
        results.append({
            "product_id": pid,
            "name": product_info[pid][0],
            "category": product_info[pid][1],
            "forecast": preds,
            "total_predicted": round(sum(p["predicted_quantity"] for p in preds), 2),
            "model_based": True,
            "data_quality": "sufficient_history",
        })

    for pid, g, history in sparse:
        baseline = float(sum(history[-7:]) / max(1, min(7, len(history)))) if history else 0.0
        last_day = g["day"].max()
        preds = [{"date": str((last_day + pd.Timedelta(days=i)).date()), "predicted_quantity": round(max(0.0, baseline), 2)} for i in range(1, horizon + 1)]
        results.append({
            "product_id": pid,
            "name": g["name"].iloc[-1],
            "category": g["category"].iloc[-1],
            "forecast": preds,
            "total_predicted": round(sum(p["predicted_quantity"] for p in preds), 2),
            "model_based": False,
            "data_quality": "insufficient_history",
        })

    result = {
        "status": "ready",
        "horizon_days": horizon,
        "model": meta.get("model_name") if meta else None,
        "model_version": meta.get("version") if meta else None,
        "trained_at": meta.get("trained_at") if meta else None,
        "prediction_date": datetime.now(timezone.utc).date().isoformat(),
        "evaluation": meta.get("metrics") if meta else None,
        "data_limitations": meta.get("data_limitations", []) if meta else [],
        "output_type": "trained_model",
        "predictions": results,
        "feature_importance": meta.get("feature_importance") if meta else None,
    }
    prediction_cache.set_value("demand", cache_params, result, (meta.get("version") if meta else "unknown") or "unknown", 300)
    return result
