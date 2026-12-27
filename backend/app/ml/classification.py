from __future__ import annotations

import math
from datetime import timedelta
from datetime import datetime, timezone
from typing import Dict, List, Tuple

from app.ml import cache as prediction_cache

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    average_precision_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.ml.data import load_orders
from app.ml.model_store import load_model, save_model


def _customer_features(orders: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    history = orders[orders["order_date"] <= as_of]
    max_date = as_of
    grouped = history.groupby("customer_id").agg(
        first_order=("order_date", "min"),
        last_order=("order_date", "max"),
        frequency=("order_id", "count"),
        monetary=("order_value", "sum"),
    ).reset_index()
    grouped["recency_days"] = (max_date - grouped["last_order"]).dt.days
    grouped["tenure_days"] = (max_date - grouped["first_order"]).dt.days
    grouped["avg_order_value"] = grouped["monetary"] / grouped["frequency"].replace(0, np.nan)
    grouped["avg_order_value"] = grouped["avg_order_value"].fillna(0.0)

    # Orders in last 30 vs previous 30 days for trend.
    last30 = history[history["order_date"] > as_of - pd.Timedelta(days=30)].groupby("customer_id").size()
    prev30 = history[(history["order_date"] > as_of - pd.Timedelta(days=60)) & (history["order_date"] <= as_of - pd.Timedelta(days=30))].groupby("customer_id").size()
    grouped["orders_last_30"] = grouped["customer_id"].map(last30).fillna(0).astype(int)
    grouped["orders_prev_30"] = grouped["customer_id"].map(prev30).fillna(0).astype(int)
    grouped["purchase_trend"] = grouped["orders_last_30"] - grouped["orders_prev_30"]

    # Include all customers from the customer table? We'll merge later.
    return grouped


def build_churn_dataset(db, horizon_days: int = 90):
    orders = load_orders(db)
    if orders.empty:
        return None, None, None
    max_date = orders["order_date"].max()
    cutoff = max_date - pd.Timedelta(days=horizon_days)

    features = _customer_features(orders, cutoff)
    # Label: no order after cutoff.
    future_customers = set(orders[orders["order_date"] > cutoff]["customer_id"].tolist())
    all_customers = set(orders["customer_id"].tolist())
    labels = []
    for cid in all_customers:
        labels.append({"customer_id": cid, "churned": 0 if cid in future_customers else 1})
    label_df = pd.DataFrame(labels)
    dataset = features.merge(label_df, on="customer_id", how="right")
    dataset = dataset.sort_values("customer_id").reset_index(drop=True)
    # Fill customers with no history before cutoff.
    dataset["frequency"] = dataset["frequency"].fillna(0)
    dataset["monetary"] = dataset["monetary"].fillna(0.0)
    dataset["avg_order_value"] = dataset["avg_order_value"].fillna(0.0)
    dataset["recency_days"] = dataset["recency_days"].fillna((max_date - (cutoff - pd.Timedelta(days=365))).days)
    dataset["tenure_days"] = dataset["tenure_days"].fillna(0)
    dataset["orders_last_30"] = dataset["orders_last_30"].fillna(0)
    dataset["orders_prev_30"] = dataset["orders_prev_30"].fillna(0)
    dataset["purchase_trend"] = dataset["purchase_trend"].fillna(0)
    dataset["churned"] = dataset["churned"].fillna(1).astype(int)
    return dataset, cutoff, max_date


def _feature_columns():
    return ["recency_days", "frequency", "monetary", "avg_order_value", "tenure_days", "orders_last_30", "orders_prev_30", "purchase_trend"]


def train_classifier(dataset: pd.DataFrame):
    X = dataset[_feature_columns()].fillna(0.0)
    y = dataset["churned"] if "churned" in dataset else dataset["will_purchase"]
    target_name = "churned" if "churned" in dataset else "will_purchase"

    # Chronological split already encoded by cutoff; use a simple holdout by customer order? 
    # We'll split by index order (dataset is already from a fixed cutoff).
    split = int(len(dataset) * 0.8)
    X_train, X_test = X.iloc[:split], X.iloc[split:]
    y_train, y_test = y.iloc[:split], y.iloc[split:]

    models = {
        "logistic_regression": Pipeline([("scaler", StandardScaler()), ("clf", LogisticRegression(max_iter=1000, class_weight="balanced"))]),
        "random_forest": RandomForestClassifier(n_estimators=200, class_weight="balanced", random_state=42),
        "gradient_boosting": GradientBoostingClassifier(random_state=42),
    }
    trained = {}
    metrics = {}
    for name, model in models.items():
        model.fit(X_train, y_train)
        pred = model.predict(X_test)
        proba = model.predict_proba(X_test)[:, 1] if hasattr(model, "predict_proba") else pred
        metrics[name] = {
            "accuracy": float(accuracy_score(y_test, pred)),
            "precision": float(precision_score(y_test, pred, zero_division=0)),
            "recall": float(recall_score(y_test, pred, zero_division=0)),
            "f1": float(f1_score(y_test, pred, zero_division=0)),
            "roc_auc": float(roc_auc_score(y_test, proba)) if len(set(y_test)) > 1 else None,
            "pr_auc": float(average_precision_score(y_test, proba)) if len(set(y_test)) > 1 else None,
            "confusion_matrix": confusion_matrix(y_test, pred).tolist(),
        }
        trained[name] = model

    best_name = max(metrics, key=lambda n: (metrics[n]["roc_auc"] or 0, metrics[n]["f1"]))
    best_model = trained[best_name]
    # Feature importance
    importances = None
    final = best_model.named_steps["clf"] if hasattr(best_model, "named_steps") else best_model
    if hasattr(final, "feature_importances_"):
        importances = dict(zip(_feature_columns(), [float(x) for x in final.feature_importances_]))
    elif hasattr(final, "coef_"):
        importances = dict(zip(_feature_columns(), [float(x) for x in final.coef_[0]]))

    return best_name, best_model, metrics, importances


def train_churn(db, horizon_days: int = 90):
    dataset, cutoff, max_date = build_churn_dataset(db, horizon_days)
    if dataset is None or len(dataset) < 20:
        return {"status": "not_ready", "reason": "Insufficient data"}
    best_name, model, metrics, importances = train_classifier(dataset)
    # rename target column for consistency
    metadata = {
        "model_name": "churn_" + best_name,
        "algorithm": best_name,
        "target": "churned",
        "horizon_days": horizon_days,
        "cutoff_date": str(cutoff.date()),
        "max_date": str(max_date.date()),
        "row_count": int(len(dataset)),
        "metrics": metrics,
        "best_metrics": metrics[best_name],
        "feature_importance": importances,
        "status": "ready",
    }
    save_model("churn", model, metadata)
    # store dataset? no
    return metadata


def predict_churn(db, horizon_days: int = 90):
    cache_params = {"horizon_days": horizon_days}
    cached = prediction_cache.get("churn", cache_params)
    if cached is not None:
        return cached
    model = load_model("churn")
    meta = load_metadata("churn")
    if model is None or meta is None or meta.get("status") != "ready":
        return {"status": "not_ready", "predictions": []}
    orders = load_orders(db)
    max_date = orders["order_date"].max()
    features = _customer_features(orders, max_date)
    # Ensure all customers
    all_customers = pd.DataFrame({"customer_id": orders["customer_id"].unique()})
    features = all_customers.merge(features, on="customer_id", how="left")
    features["frequency"] = features["frequency"].fillna(0)
    features["monetary"] = features["monetary"].fillna(0.0)
    features["avg_order_value"] = features["avg_order_value"].fillna(0.0)
    features["recency_days"] = features["recency_days"].fillna(999)
    features["tenure_days"] = features["tenure_days"].fillna(0)
    features["orders_last_30"] = features["orders_last_30"].fillna(0)
    features["orders_prev_30"] = features["orders_prev_30"].fillna(0)
    features["purchase_trend"] = features["purchase_trend"].fillna(0)
    X = features[_feature_columns()].fillna(0.0)
    proba = model.predict_proba(X)[:, 1]
    features["churn_probability"] = proba
    features["risk_category"] = pd.cut(features["churn_probability"], bins=[-0.01, 0.33, 0.66, 1.01], labels=["Low", "Medium", "High"])
    # Add customer names
    cust = pd.read_sql_query("SELECT customer_id, name, city_id FROM customer", db.bind if hasattr(db, 'bind') else None)
    # db is Session; use bind
    cust = pd.read_sql_query("SELECT customer_id, name, city_id FROM customer", db.get_bind())
    features = features.merge(cust, on="customer_id", how="left")
    preds = features[["customer_id", "name", "city_id", "churn_probability", "risk_category", "recency_days", "frequency", "monetary"]].to_dict(orient="records")
    for p in preds:
        p["churn_probability"] = round(float(p["churn_probability"]), 4)
    result = {
        "status": "ready",
        "horizon_days": meta["horizon_days"],
        "model": meta.get("model_name"),
        "model_version": meta.get("version"),
        "trained_at": meta.get("trained_at"),
        "prediction_date": datetime.now(timezone.utc).date().isoformat(),
        "evaluation": meta.get("best_metrics"),
        "data_limitations": meta.get("data_limitations", []),
        "output_type": "trained_model",
        "predictions": preds,
        "feature_importance": meta.get("feature_importance"),
    }
    prediction_cache.set_value("churn", cache_params, result, meta.get("version") or "unknown", 300)
    return result


def build_purchase_dataset(db, horizon_days: int = 30):
    orders = load_orders(db)
    if orders.empty:
        return None, None, None
    max_date = orders["order_date"].max()
    cutoff = max_date - pd.Timedelta(days=horizon_days)
    features = _customer_features(orders, cutoff)
    future_customers = set(orders[orders["order_date"] > cutoff]["customer_id"].tolist())
    all_customers = set(orders["customer_id"].tolist())
    labels = [{"customer_id": cid, "will_purchase": 1 if cid in future_customers else 0} for cid in all_customers]
    label_df = pd.DataFrame(labels)
    dataset = features.merge(label_df, on="customer_id", how="right")
    dataset = dataset.sort_values("customer_id").reset_index(drop=True)
    dataset["frequency"] = dataset["frequency"].fillna(0)
    dataset["monetary"] = dataset["monetary"].fillna(0.0)
    dataset["avg_order_value"] = dataset["avg_order_value"].fillna(0.0)
    dataset["recency_days"] = dataset["recency_days"].fillna(999)
    dataset["tenure_days"] = dataset["tenure_days"].fillna(0)
    dataset["orders_last_30"] = dataset["orders_last_30"].fillna(0)
    dataset["orders_prev_30"] = dataset["orders_prev_30"].fillna(0)
    dataset["purchase_trend"] = dataset["purchase_trend"].fillna(0)
    dataset["will_purchase"] = dataset["will_purchase"].fillna(0).astype(int)
    return dataset, cutoff, max_date


def train_purchase(db, horizon_days: int = 30):
    dataset, cutoff, max_date = build_purchase_dataset(db, horizon_days)
    if dataset is None or len(dataset) < 20:
        return {"status": "not_ready", "reason": "Insufficient data"}
    # reuse train_classifier but target column will_purchase
    dataset = dataset.rename(columns={"will_purchase": "churned"})  # trick to reuse? Better generalise.
    # Instead, create a generic training function:
    return {"status": "not_ready", "reason": "Use train_classifier_target"}


# We'll refactor: create generic train function for a target column name.
def train_target(db, dataset: pd.DataFrame, target_col: str, model_prefix: str, horizon_days: int):
    if dataset is None or len(dataset) < 20:
        return {"status": "not_ready", "reason": "Insufficient data"}
    X = dataset[_feature_columns()].fillna(0.0)
    y = dataset[target_col]
    split = int(len(dataset) * 0.8)
    X_train, X_test = X.iloc[:split], X.iloc[split:]
    y_train, y_test = y.iloc[:split], y.iloc[split:]
    models = {
        "logistic_regression": Pipeline([("scaler", StandardScaler()), ("clf", LogisticRegression(max_iter=1000, class_weight="balanced"))]),
        "random_forest": RandomForestClassifier(n_estimators=200, class_weight="balanced", random_state=42),
        "gradient_boosting": GradientBoostingClassifier(random_state=42),
    }
    trained = {}
    metrics = {}
    for name, model in models.items():
        model.fit(X_train, y_train)
        pred = model.predict(X_test)
        proba = model.predict_proba(X_test)[:, 1] if hasattr(model, "predict_proba") else pred
        metrics[name] = {
            "accuracy": float(accuracy_score(y_test, pred)),
            "precision": float(precision_score(y_test, pred, zero_division=0)),
            "recall": float(recall_score(y_test, pred, zero_division=0)),
            "f1": float(f1_score(y_test, pred, zero_division=0)),
            "roc_auc": float(roc_auc_score(y_test, proba)) if len(set(y_test)) > 1 else None,
            "pr_auc": float(average_precision_score(y_test, proba)) if len(set(y_test)) > 1 else None,
            "confusion_matrix": confusion_matrix(y_test, pred).tolist(),
        }
        trained[name] = model
    best_name = max(metrics, key=lambda n: (metrics[n]["roc_auc"] or 0, metrics[n]["f1"]))
    best_model = trained[best_name]
    final = best_model.named_steps["clf"] if hasattr(best_model, "named_steps") else best_model
    importances = None
    if hasattr(final, "feature_importances_"):
        importances = dict(zip(_feature_columns(), [float(x) for x in final.feature_importances_]))
    elif hasattr(final, "coef_"):
        importances = dict(zip(_feature_columns(), [float(x) for x in final.coef_[0]]))
    positive_rate = float(y.mean()) if len(y) else 0.0
    baseline_pr_auc = positive_rate
    best_pr_auc = metrics[best_name].get("pr_auc") or 0.0
    best_roc_auc = metrics[best_name].get("roc_auc") or 0.0
    status = "ready" if len(dataset) >= 50 and (best_pr_auc >= baseline_pr_auc or best_roc_auc >= 0.5) else "not_ready"
    reason = None if status == "ready" else "Model did not beat the majority-class baseline"
    metadata = {
        "model_name": f"{model_prefix}_{best_name}",
        "algorithm": best_name,
        "target": target_col,
        "version": "4.1",
        "horizon_days": horizon_days,
        "row_count": int(len(dataset)),
        "positive_rate": positive_rate,
        "baseline_pr_auc": baseline_pr_auc,
        "metrics": metrics,
        "best_metrics": metrics[best_name],
        "feature_importance": importances,
        "trained_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "data_limitations": [
            "Labels depend on a fixed historical cutoff.",
            "Only 12 months of synthetic demo data are available.",
        ],
        "quality_gate": "passed" if status == "ready" else "failed",
        "quality_reason": reason,
        "status": status,
    }
    if target_col == "churned":
        metadata["churn_definition"] = (
            "A customer is labelled churned when they have no completed, non-returned order "
            "in the 90 days after the feature cutoff date. Features use only orders on or before the cutoff."
        )
    save_model(model_prefix, best_model, metadata)
    return metadata


def train_churn(db, horizon_days: int = 90):
    dataset, cutoff, max_date = build_churn_dataset(db, horizon_days)
    if dataset is None:
        return {"status": "not_ready", "reason": "Insufficient data"}
    metadata = train_target(db, dataset, "churned", "churn", horizon_days)
    if metadata.get("status") == "ready":
        metadata["cutoff_date"] = str(cutoff.date())
        metadata["max_date"] = str(max_date.date())
        from app.ml.model_store import save_model, load_model
        # re-save metadata with dates
        model = load_model("churn")
        save_model("churn", model, metadata)
    return metadata


def train_purchase(db, horizon_days: int = 30):
    dataset, cutoff, max_date = build_purchase_dataset(db, horizon_days)
    if dataset is None:
        return {"status": "not_ready", "reason": "Insufficient data"}
    metadata = train_target(db, dataset, "will_purchase", "purchase", horizon_days)
    if metadata.get("status") == "ready":
        metadata["cutoff_date"] = str(cutoff.date())
        metadata["max_date"] = str(max_date.date())
        from app.ml.model_store import save_model, load_model
        model = load_model("purchase")
        save_model("purchase", model, metadata)
    return metadata


def predict_purchase(db, horizon_days: int = 30):
    cache_params = {"horizon_days": horizon_days}
    cached = prediction_cache.get("purchase", cache_params)
    if cached is not None:
        return cached
    model = load_model("purchase")
    meta = load_metadata("purchase")
    if model is None or meta is None or meta.get("status") != "ready":
        return {"status": "not_ready", "predictions": []}
    orders = load_orders(db)
    max_date = orders["order_date"].max()
    features = _customer_features(orders, max_date)
    all_customers = pd.DataFrame({"customer_id": orders["customer_id"].unique()})
    features = all_customers.merge(features, on="customer_id", how="left")
    features["frequency"] = features["frequency"].fillna(0)
    features["monetary"] = features["monetary"].fillna(0.0)
    features["avg_order_value"] = features["avg_order_value"].fillna(0.0)
    features["recency_days"] = features["recency_days"].fillna(999)
    features["tenure_days"] = features["tenure_days"].fillna(0)
    features["orders_last_30"] = features["orders_last_30"].fillna(0)
    features["orders_prev_30"] = features["orders_prev_30"].fillna(0)
    features["purchase_trend"] = features["purchase_trend"].fillna(0)
    X = features[_feature_columns()].fillna(0.0)
    proba = model.predict_proba(X)[:, 1]
    features["purchase_probability"] = proba
    cust = pd.read_sql_query("SELECT customer_id, name, city_id FROM customer", db.get_bind())
    features = features.merge(cust, on="customer_id", how="left")
    preds = features[["customer_id", "name", "city_id", "purchase_probability", "recency_days", "frequency", "monetary"]].to_dict(orient="records")
    for p in preds:
        p["purchase_probability"] = round(float(p["purchase_probability"]), 4)
    result = {
        "status": "ready",
        "horizon_days": meta["horizon_days"],
        "model": meta.get("model_name"),
        "model_version": meta.get("version"),
        "trained_at": meta.get("trained_at"),
        "prediction_date": datetime.now(timezone.utc).date().isoformat(),
        "evaluation": meta.get("best_metrics"),
        "data_limitations": meta.get("data_limitations", []),
        "output_type": "trained_model",
        "predictions": preds,
        "feature_importance": meta.get("feature_importance"),
    }
    prediction_cache.set_value("purchase", cache_params, result, meta.get("version") or "unknown", 300)
    return result


# purchase alias
from app.ml.model_store import load_model, load_metadata


def explain_predictions(db, limit: int = 10, horizon_days: int = 90) -> Dict[str, Any]:
    """Explain the highest-risk customers using the trained churn model.

    Returns per-customer feature contributions plus the model metadata needed
    to interpret them. The model is not retrained or modified here.
    """
    from app.ml.explain import explain_batch
    from app.ml.model_store import load_metadata, load_model

    model = load_model("churn")
    meta = load_metadata("churn")
    if model is None or meta is None or meta.get("status") != "ready":
        return {"status": "not_ready", "reason": "Churn model is not ready.", "explanations": []}

    orders = load_orders(db)
    if orders.empty:
        return {"status": "not_ready", "reason": "No orders available.", "explanations": []}
    max_date = orders["order_date"].max()
    features = _customer_features(orders, max_date)
    all_customers = pd.DataFrame({"customer_id": orders["customer_id"].unique()})
    features = all_customers.merge(features, on="customer_id", how="left")
    features["frequency"] = features["frequency"].fillna(0)
    features["monetary"] = features["monetary"].fillna(0.0)
    features["avg_order_value"] = features["avg_order_value"].fillna(0.0)
    features["recency_days"] = features["recency_days"].fillna(999)
    features["tenure_days"] = features["tenure_days"].fillna(0)
    features["orders_last_30"] = features["orders_last_30"].fillna(0)
    features["orders_prev_30"] = features["orders_prev_30"].fillna(0)
    features["purchase_trend"] = features["purchase_trend"].fillna(0)

    columns = _feature_columns()
    result = explain_batch(
        model,
        features[columns],
        columns,
        limit=limit,
        model_name=meta.get("model_name", ""),
        model_version=meta.get("version", ""),
        evaluation=meta.get("best_metrics"),
    )
    result["status"] = "ready"
    result["model"] = meta.get("model_name")
    result["trained_at"] = meta.get("trained_at")
    result["feature_columns"] = columns
    result["labels"] = {
        "definition": meta.get("churn_definition"),
        "note": "Contributions are model outputs. They are not causal effects.",
    }
    return result
