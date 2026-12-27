"""Focused Phase 4.1 ML tests."""

import os
from pathlib import Path

import numpy as np
import pandas as pd

from app.ml import classification as cl
from app.ml import demand as dm
from app.ml import model_store as ms
from app.ml import sales_forecast as sf
from app.ml import service as ml_service


def test_feature_engineering_columns(client, sqlite_db):
    from app.database.session import engine
    from sqlalchemy.orm import sessionmaker

    db = sessionmaker(bind=engine)()
    dataset, cutoff, max_date = cl.build_churn_dataset(db, horizon_days=90)
    assert not dataset.empty
    for column in ("recency_days", "frequency", "monetary", "avg_order_value", "tenure_days", "churned"):
        assert column in dataset.columns
    assert set(dataset["churned"].unique()).issubset({0, 1})


def test_prediction_outputs_valid(client):
    from app.database.session import engine
    from sqlalchemy.orm import sessionmaker

    db = sessionmaker(bind=engine)()
    data = cl.predict_churn(db, horizon_days=90)
    assert data["status"] in {"ready", "not_ready"}
    if data["status"] == "ready":
        for item in data["predictions"]:
            assert 0 <= item["churn_probability"] <= 1
            assert item["risk_category"] in {"Low", "Medium", "High"}


def test_invalid_inputs_handled(client):
    from app.database.session import engine
    from sqlalchemy.orm import sessionmaker

    db = sessionmaker(bind=engine)()
    empty = dm.predict_demand(db, product_id=999999, horizon=7)
    assert empty["predictions"] == []
    sales = sf.predict_sales(db, horizon=0)
    assert sales["status"] == "ready"
    assert sales["forecasts"] == []


def test_missing_values_handled(client):
    frame = dm.build_demand_frame.__wrapped__ if hasattr(dm.build_demand_frame, "__wrapped__") else None
    from app.database.session import engine
    from sqlalchemy.orm import sessionmaker

    db = sessionmaker(bind=engine)()
    df = dm.build_demand_frame(db)
    assert not df.empty
    assert df["quantity"].isna().sum() == 0
    assert (df["quantity"] >= 0).all()


def test_model_persistence_and_loading(client):
    assert ms.load_model("sales_forecast") is not None
    assert ms.load_metadata("sales_forecast") is not None
    assert ms.load_model("churn") is not None
    assert ms.load_metadata("churn") is not None


def test_retraining(client):
    from app.database.session import engine
    from sqlalchemy.orm import sessionmaker

    db = sessionmaker(bind=engine)()
    result = ml_service.retrain_all(db)
    assert set(result.keys()) == {"sales_forecast", "churn", "purchase", "demand"}
    for name, meta in result.items():
        assert "status" in meta


def test_data_leakage_prevention(client):
    from app.database.session import engine
    from sqlalchemy.orm import sessionmaker

    db = sessionmaker(bind=engine)()
    dataset, cutoff, max_date = cl.build_churn_dataset(db, horizon_days=90)
    # Feature columns must not include any post-cutoff order data.
    assert "order_date" not in dataset.columns
    assert "future_orders" not in dataset.columns
    meta = ms.load_metadata("churn")
    assert "churn_definition" in meta


def test_baseline_comparison(client):
    meta = ms.load_metadata("sales_forecast")
    assert "baseline_mae" in meta
    assert meta["best_metrics"]["mae"] <= meta["baseline_mae"] * 1.05


def test_weak_model_rejection(client):
    meta = ms.load_metadata("demand")
    assert meta["status"] in {"ready", "not_ready", "baseline"}
    if meta["status"] == "not_ready":
        assert meta.get("quality_gate") == "failed"
        assert meta.get("quality_reason")


def test_model_store_cache(client):
    first = ms.load_model("sales_forecast")
    second = ms.load_model("sales_forecast")
    assert first is second
