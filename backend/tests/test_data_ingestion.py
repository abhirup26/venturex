"""Tests for dataset ingestion: schema detection, validation, cleaning, storage."""

from __future__ import annotations

import io

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.database.session import SessionLocal
from app.database.sa_models import Order, OrderItem, Product
from app.main import app
from app.services.ingestion_service import (
    DATASETS,
    IngestionError,
    build_cleaned_rows,
    detect_schema,
    ingest_dataset,
)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="module", autouse=True)
def _clean_test_rows():
    """Remove rows created by ingestion tests so the suite stays isolated.

    The upload endpoint commits its writes, so rows created here must be
    removed after the module finishes. Test data is identified by a stable
    prefix that no real or seeded row uses.
    """
    yield
    from sqlalchemy import delete

    from app.database.sa_models import Order, OrderItem, Payment, Product

    db = SessionLocal()
    try:
        db.execute(delete(Order).where(Order.order_id.like("TEST-ORD-%")))
        db.execute(delete(Order).where(Order.order_id.like("API-ORD-%")))
        db.execute(delete(OrderItem).where(OrderItem.order_id.like("TEST-ORD-%")))
        db.execute(delete(OrderItem).where(OrderItem.order_id.like("API-ORD-%")))
        db.execute(delete(Product).where(Product.product_id.like("TEST-SKU-%")))
        db.execute(delete(Payment).where(Payment.order_id.like("TEST-ORD-%")))
        db.execute(delete(Payment).where(Payment.order_id.like("API-ORD-%")))
        db.commit()
    finally:
        db.close()


def _login(client: TestClient) -> dict:
    from app.core.config import settings

    response = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": settings.bootstrap_admin_password},
    )
    assert response.status_code == 200, response.text
    csrf = response.cookies.get(settings.csrf_cookie_name)
    return {"X-CSRF-Token": csrf}


def _upload(client: TestClient, csv: bytes, dataset: str, filename: str = "data.csv"):
    headers = _login(client)
    return client.post(
        "/api/data/upload",
        files={"file": (filename, csv, "text/csv")},
        params={"dataset": dataset},
        headers=headers,
    )


# ---------------------------------------------------------------------------
# Schema detection
# ---------------------------------------------------------------------------


def test_detect_schema_maps_aliases_and_reports_missing():
    df = pd.DataFrame([{"Order ID": "1", "Amount": "10", "Date": "2026-01-01"}])
    schema = detect_schema(df.columns, DATASETS["orders"])
    assert schema["complete"] is False
    assert schema["mapping"]["order_id"] == "Order ID"
    assert schema["mapping"]["order_value"] == "Amount"
    assert schema["mapping"]["order_date"] == "Date"
    assert set(schema["missing_required_columns"]) == {"customer_id", "city_id"}


def test_detect_schema_unknown_columns_reported():
    df = pd.DataFrame([{"order_id": "1", "customer_id": "C1", "city_id": "1",
                        "order_date": "2026-01-01", "order_value": 5, "notes": "x"}])
    schema = detect_schema(df.columns, DATASETS["orders"])
    assert schema["complete"] is True
    assert schema["unknown_columns"] == ["notes"]


def test_detect_schema_unsupported_dataset_key():
    with pytest.raises(IngestionError):
        ingest_dataset(SessionLocal(), "does_not_exist", pd.DataFrame({"a": [1]}))


# ---------------------------------------------------------------------------
# Cleaning and row validation
# ---------------------------------------------------------------------------


def test_cleaning_rejects_invalid_date_and_keeps_valid_rows():
    df = pd.DataFrame(
        [
            {"order_id": "O1", "customer_id": "C1", "city_id": "1",
             "order_date": "2026-01-01", "order_value": 100, "status": "completed"},
            {"order_id": "O2", "customer_id": "C2", "city_id": "1",
             "order_date": "not-a-date", "order_value": 200, "status": "completed"},
        ]
    )
    schema = detect_schema(df.columns, DATASETS["orders"])
    rows, counters, notes = build_cleaned_rows(df, DATASETS["orders"], schema["mapping"])
    assert len(rows) == 1
    assert rows[0]["order_id"] == "O1"
    assert rows[0]["order_value"] == 100.0
    assert counters["rows_rejected"] == 1
    assert counters["rejected_for_invalid_value"] == 1


def test_cleaning_removes_duplicate_business_keys():
    df = pd.DataFrame(
        [
            {"order_id": "O1", "customer_id": "C1", "city_id": "1",
             "order_date": "2026-01-01", "order_value": 100, "status": "completed"},
            {"order_id": "O1", "customer_id": "C1", "city_id": "1",
             "order_date": "2026-01-01", "order_value": 100, "status": "completed"},
        ]
    )
    schema = detect_schema(df.columns, DATASETS["orders"])
    rows, counters, _ = build_cleaned_rows(df, DATASETS["orders"], schema["mapping"])
    assert len(rows) == 1
    assert counters["duplicates_removed"] == 1


def test_cleaning_normalizes_number_strings_with_commas():
    df = pd.DataFrame([{"order_id": "O1", "customer_id": "C1", "city_id": "1",
                        "order_date": "2026-01-01", "order_value": "1,250.50",
                        "status": "completed"}])
    schema = detect_schema(df.columns, DATASETS["orders"])
    rows, _, _ = build_cleaned_rows(df, DATASETS["orders"], schema["mapping"])
    assert rows[0]["order_value"] == 1250.50


def test_cleaning_parses_day_first_dates():
    df = pd.DataFrame([{"order_id": "O1", "customer_id": "C1", "city_id": "1",
                        "order_date": "05/01/2026", "order_value": 10,
                        "status": "completed"}])
    schema = detect_schema(df.columns, DATASETS["orders"])
    rows, _, _ = build_cleaned_rows(df, DATASETS["orders"], schema["mapping"])
    assert rows[0]["order_date"] == "2026-01-05"


def test_cleaning_trims_text_and_handles_blank_optional_fields():
    df = pd.DataFrame([{"order_id": "  O1 ", "customer_id": "C1", "city_id": "1",
                        "order_date": "2026-01-01", "order_value": 10,
                        "status": "  "}])
    schema = detect_schema(df.columns, DATASETS["orders"])
    rows, _, _ = build_cleaned_rows(df, DATASETS["orders"], schema["mapping"])
    assert rows[0]["order_id"] == "O1"
    assert rows[0]["status"] == "completed"  # default when blank


# ---------------------------------------------------------------------------
# Persistence into the real tables
# ---------------------------------------------------------------------------


def test_ingest_orders_writes_rows_analytics_can_read():
    db = SessionLocal()
    before = db.query(Order).count()
    try:
        df = pd.DataFrame(
            [
                {"order_id": "TEST-ORD-1", "customer_id": "CUST-1", "city_id": "1",
                 "order_date": "2026-03-01", "order_value": 1234.56, "status": "completed"},
            ]
        )
        report = ingest_dataset(db, "orders", df)
        assert report["inserted"] == 1
        assert report["rows"]["rows_accepted"] == 1
        after = db.query(Order).count()
        assert after == before + 1
        row = db.query(Order).filter(Order.order_id == "TEST-ORD-1").one()
        assert row.order_value == pytest.approx(1234.56)
        assert row.status == "completed"
    finally:
        db.rollback()
        db.close()


def test_ingest_is_idempotent_for_existing_keys():
    db = SessionLocal()
    try:
        df = pd.DataFrame(
            [
                {"order_id": "TEST-ORD-2", "customer_id": "CUST-2", "city_id": "1",
                 "order_date": "2026-03-02", "order_value": 100, "status": "completed"},
            ]
        )
        first = ingest_dataset(db, "orders", df)
        second = ingest_dataset(db, "orders", df)
        assert first["inserted"] == 1
        assert second["inserted"] == 0
        assert second["skipped"] == 1
    finally:
        db.rollback()
        db.close()


def test_ingest_rejects_unknown_city_without_writing():
    db = SessionLocal()
    before = db.query(Order).count()
    try:
        df = pd.DataFrame(
            [
                {"order_id": "TEST-ORD-3", "customer_id": "CUST-3", "city_id": "NOT-A-CITY",
                 "order_date": "2026-03-03", "order_value": 100, "status": "completed"},
            ]
        )
        with pytest.raises(IngestionError) as exc:
            ingest_dataset(db, "orders", df)
        assert exc.value.code == "unknown_reference"
        assert db.query(Order).count() == before
    finally:
        db.rollback()
        db.close()


def test_ingest_order_items_creates_product_and_lines():
    db = SessionLocal()
    try:
        order = Order(
            order_id="TEST-ORD-ITEM-1",
            customer_id="CUST-9",
            city_id=1,
            order_date="2026-03-04",
            order_value=500,
            status="completed",
            is_return=0,
            created_at="2026-03-04T00:00:00",
        )
        db.add(order)
        db.commit()
        df = pd.DataFrame(
            [{"order_id": "TEST-ORD-ITEM-1", "product_id": "TEST-SKU-1",
              "quantity": 2, "unit_price": 100, "unit_cost": 40}]
        )
        report = ingest_dataset(db, "order_items", df)
        assert report["inserted"] == 1
        line = db.query(OrderItem).filter(OrderItem.order_id == "TEST-ORD-ITEM-1").one()
        assert line.line_value == 200
        assert line.line_cost == 80
        assert db.query(Product).filter(Product.product_id == "TEST-SKU-1").one() is not None
    finally:
        db.rollback()
        db.close()


# ---------------------------------------------------------------------------
# HTTP endpoints
# ---------------------------------------------------------------------------


def test_upload_endpoint_ingests_and_reports(client):
    csv = (
        "Order ID,Customer ID,City,Date,Amount,Status\n"
        "API-ORD-1,CUST-API,1,2026-04-01,777,completed\n"
    )
    response = _upload(client, csv.encode(), "orders", "api_orders.csv")
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["status"] == "ingested"
    assert data["inserted"] == 1
    assert data["column_mapping"]["order_value"] == "Amount"


def test_upload_endpoint_rejects_missing_required_columns(client):
    csv = "Order ID,Customer ID\nX1,C1\n"
    response = _upload(client, csv.encode(), "orders")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "rejected"
    assert "order_date" in data["missing_required_columns"]
    assert "order_value" in data["missing_required_columns"]


def test_upload_endpoint_rejects_unknown_dataset(client):
    headers = _login(client)
    response = client.post(
        "/api/data/upload",
        files={"file": ("a.csv", b"a,b\n1,2\n", "text/csv")},
        params={"dataset": "not_a_dataset"},
        headers=headers,
    )
    assert response.status_code == 400


def test_clean_download_returns_real_csv(client):
    response = client.get("/api/data/clean", params={"dataset": "orders", "limit": 3})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    lines = response.text.strip().splitlines()
    assert len(lines) == 4  # header + 3 rows
    assert "order_id" in lines[0]
    assert int(response.headers["x-row-count"]) == 3


def test_clean_download_deduplicates_by_key(client):
    response = client.get("/api/data/clean", params={"dataset": "products", "limit": 100000})
    assert response.status_code == 200
    lines = response.text.strip().splitlines()
    ids = [line.split(",")[0] for line in lines[1:]]
    assert len(ids) == len(set(ids))


def test_data_status_reports_row_counts(client):
    response = client.get("/api/data/status")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["orders_in_database"] > 0
    assert set(data["supported_datasets"]) == set(DATASETS)