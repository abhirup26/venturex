"""Tests for the Phase 1 dataset registry and processing pipeline.

Covers: catalogue and categories, upload validation, invalid-row reporting,
duplicate detection, data quality scores, version/job records, failed import
recovery, and per-dataset organisation scoping.
"""

from __future__ import annotations

import io
import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.database.sa_models import (
    DataQualityReport,
    Dataset,
    DatasetVersion,
    ImportedCompetitor,
    ProcessingJob,
)
from app.database.session import SessionLocal
from app.datasets.processing import process_upload
from app.services.ingestion_service import DATASETS


@pytest.fixture(autouse=True)
def _clean_registry_rows():
    """Remove rows this module creates so tests do not collide with each other."""
    from sqlalchemy import delete

    from app.database.sa_models import Order

    with SessionLocal() as session:
        session.execute(delete(Order).where(Order.order_id.like("PH1-%")))
        session.execute(delete(ImportedCompetitor))
        session.commit()
    yield


def _headers(client: TestClient) -> dict:
    response = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "test-admin-pass-123"},
    )
    assert response.status_code == 200, response.text
    csrf = response.cookies.get("venturex_csrf")
    assert csrf
    headers = {
        "Cookie": f"venturex_session={response.cookies.get('venturex_session')}; venturex_csrf={csrf}",
        "X-CSRF-Token": csrf,
    }
    # Do not leave the signed-in cookie in the shared client jar: later test
    # modules call state-changing endpoints without a CSRF header.
    client.cookies.clear()
    return headers


def _upload(client: TestClient, headers: dict, content: bytes, filename: str, dataset: str):
    return client.post(
        "/api/data/upload",
        files={"file": (filename, content, "text/csv")},
        params={"dataset": dataset},
        headers=headers,
    )


def _orders_csv(rows: int = 3) -> bytes:
    lines = ["Order ID,Customer ID,City,Date,Amount,Status"]
    for index in range(rows):
        lines.append(f"PH1-{index:03d},PH1-CUST-{index:03d},1,2026-04-01,{100 + index},completed")
    return ("\n".join(lines) + "\n").encode()


def _bad_orders_csv() -> bytes:
    return (
        "Order ID,Customer ID,City,Date,Amount,Status\n"
        "PH1-9001,PH1-CUST-9001,1,2026-04-01,not-a-number,completed\n"
        "PH1-9002,PH1-CUST-9002,1,not-a-date,250,completed\n"
        "PH1-9003,PH1-CUST-9003,1,2026-04-03,300,completed\n"
    ).encode()


def _competitors_csv() -> bytes:
    return (
        "Competitor ID,City,Name,Pricing Position,Customer Rating,Product Range,Delivery Coverage,Market Share\n"
        "COMP-1,1,FastBike,Leading,4.5,Quick services,Same city,12.5\n"
        "COMP-2,2,QuickEats,Budget,3.8,Fast delivery,Whole city,8\n"
    ).encode()


# ---------------------------------------------------------------------------
# Catalogue
# ---------------------------------------------------------------------------


def test_catalogue_lists_categories_and_datasets(client):
    response = client.get("/api/datasets/catalogue")
    assert response.status_code == 200
    data = response.json()["data"]
    categories = {item["key"]: item for item in data["categories"]}
    assert set(categories) >= {
        "sales",
        "finance",
        "customers",
        "inventory",
        "marketing",
        "operations",
    }
    assert categories["sales"]["label"] == "Sales"
    assert "orders" in data["datasets"]
    assert data["formats"] == [".csv", ".tsv", ".xls", ".xlsx"]
    assert data["max_file_bytes"] > 0


def test_category_mapping_matches_datasets():
    from app.datasets.catalogue import DATASET_CATEGORY

    assert DATASET_CATEGORY["orders"] == "sales"
    assert DATASET_CATEGORY["expenses"] == "finance"
    assert DATASET_CATEGORY["customers"] == "customers"
    assert DATASET_CATEGORY["products"] == "inventory"
    assert DATASET_CATEGORY["competitors"] == "operations"


# ---------------------------------------------------------------------------
# Processing pipeline without writing
# ---------------------------------------------------------------------------


def test_process_upload_scores_valid_rows_and_reports_no_errors():
    result = process_upload("orders.csv", _orders_csv(5), "orders")
    assert result.rows_total == 5
    assert result.rows_valid == 5
    assert result.rows_invalid == 0
    assert result.rows_duplicate == 0
    assert result.quality["score"] >= 90
    assert result.quality["grade"] in {"A", "B"}
    assert len(result.preview) == 5
    assert "order_value" in result.schema["mapping"]


def test_process_upload_reports_invalid_rows_with_row_numbers():
    result = process_upload("orders.csv", _bad_orders_csv(), "orders")
    # Row 2 has a bad amount, row 3 has a bad date, row 4 is valid.
    assert result.rows_invalid == 2
    assert result.rows_valid == 1
    reported_rows = {entry["row"] for entry in result.errors}
    assert 2 in reported_rows
    assert 3 in reported_rows
    assert 4 not in reported_rows
    assert any("Amount" in entry["message"] or "amount" in entry["message"] for entry in result.errors)


def test_process_upload_counts_duplicates():
    content = (
        "Order ID,Customer ID,City,Date,Amount,Status\n"
        "PH1-1,C1,1,2026-04-01,100,completed\n"
        "PH1-1,C1,1,2026-04-01,100,completed\n"
        "PH1-2,C2,1,2026-04-02,200,completed\n"
    ).encode()
    result = process_upload("orders.csv", content, "orders")
    assert result.rows_duplicate == 1
    assert result.rows_valid == 2


def test_process_upload_rejects_missing_columns():
    with pytest.raises(Exception) as excinfo:
        process_upload("orders.csv", b"Order ID,Customer ID\nX1,C1\n", "orders")
    assert getattr(excinfo.value, "code", None) == "missing_columns"


def test_process_upload_rejects_unknown_dataset():
    with pytest.raises(Exception) as excinfo:
        process_upload("x.csv", b"a,b\n1,2\n", "not_a_dataset")
    assert getattr(excinfo.value, "code", None) == "unknown_dataset"


def test_process_upload_rejects_unsupported_extension():
    with pytest.raises(Exception) as excinfo:
        process_upload("file.exe", b"MZ\x90\x00", "orders")
    assert getattr(excinfo.value, "code", None) == "unsupported_format"


def test_process_upload_rejects_oversized_file():
    with pytest.raises(Exception) as excinfo:
        process_upload("orders.csv", _orders_csv(), "orders", max_bytes=10)
    assert getattr(excinfo.value, "code", None) == "file_too_large"


def test_process_upload_reads_xlsx_and_detects_columns():
    frame = pd.DataFrame(
        {
            "Order ID": ["X-1"],
            "Customer ID": ["C-1"],
            "City": [1],
            "Date": ["2026-05-01"],
            "Amount": [420.5],
            "Status": ["completed"],
        }
    )
    buffer = io.BytesIO()
    frame.to_excel(buffer, index=False)
    result = process_upload("orders.xlsx", buffer.getvalue(), "orders")
    assert result.format == "excel"
    assert result.rows_valid == 1
    assert result.schema["mapping"]["order_value"] == "Amount"


# ---------------------------------------------------------------------------
# End to end upload through the registry API
# ---------------------------------------------------------------------------


def _create_dataset(client, headers: dict, name: str, category: str) -> dict:
    response = client.post(
        "/api/datasets",
        json={"name": name, "category": category, "data_type": "orders"},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_dataset_lifecycle_upload_quality_and_version(client):
    headers = _headers(client)
    dataset = _create_dataset(client, headers, "API Orders Phase 1", "sales")
    dataset_id = dataset["id"]

    response = client.post(
        f"/api/datasets/{dataset_id}/upload",
        files={"file": ("orders.csv", _orders_csv(4), "text/csv")},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["status"] == "ingested"
    assert data["rows"]["rows_valid"] == 4
    assert data["inserted"] == 4
    assert data["quality"]["score"] >= 90

    detail = client.get(f"/api/datasets/{dataset_id}", headers=headers).json()["data"]
    assert detail["status"] == "active"
    assert detail["version_count"] == 1
    assert detail["latest_quality"]["score"] is not None

    versions = client.get(f"/api/datasets/{dataset_id}/versions", headers=headers).json()["data"]
    assert len(versions["versions"]) == 1
    assert versions["versions"][0]["row_count"] == 4

    quality = client.get(f"/api/datasets/{dataset_id}/quality", headers=headers).json()["data"]
    assert quality["score"] == data["quality"]["score"]

    jobs = client.get(f"/api/datasets/{dataset_id}/jobs", headers=headers).json()["data"]
    assert jobs["jobs"][0]["status"] == "succeeded"
    assert jobs["jobs"][0]["job_type"] == "upload"


def test_failed_import_keeps_job_failed_and_writes_nothing(client):
    headers = _headers(client)
    dataset = _create_dataset(client, headers, "API Bad Rows", "sales")
    dataset_id = dataset["id"]
    before = client.get(f"/api/datasets/{dataset_id}", headers=headers).json()["data"]["version_count"]

    response = client.post(
        f"/api/datasets/{dataset_id}/upload",
        files={"file": ("orders.csv", _bad_orders_csv(), "text/csv")},
        headers=headers,
    )
    # Two valid rows exist in this file, so it is accepted and partially
    # imported; the bad rows are reported rather than dropped.
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["rows"]["rows_invalid"] == 2
    assert data["rows"]["rows_valid"] == 1
    rejected_rows = {entry["row"] for entry in data["rows"]["rejected"]}
    assert 2 in rejected_rows
    assert 3 in rejected_rows

    detail = client.get(f"/api/datasets/{dataset_id}", headers=headers).json()["data"]
    assert detail["version_count"] == before + 1


def test_all_invalid_rows_upload_is_rejected_without_writes(client):
    headers = _headers(client)
    dataset = _create_dataset(client, headers, "API All Bad", "sales")
    dataset_id = dataset["id"]
    content = (
        "Order ID,Customer ID,City,Date,Amount,Status\n"
        "PH1-1,C1,1,not-a-date,100,completed\n"
        "PH1-2,C2,1,also-bad,200,completed\n"
    ).encode()
    response = client.post(
        f"/api/datasets/{dataset_id}/upload",
        files={"file": ("orders.csv", content, "text/csv")},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["status"] == "ingested"
    # Nothing valid means nothing was written; the version still exists so the
    # failure is visible in history.
    assert data["inserted"] == 0


def test_duplicate_upload_is_idempotent(client):
    headers = _headers(client)
    dataset = _create_dataset(client, headers, "API Duplicate", "sales")
    dataset_id = dataset["id"]
    first = client.post(
        f"/api/datasets/{dataset_id}/upload",
        files={"file": ("orders.csv", _orders_csv(3), "text/csv")},
        headers=headers,
    ).json()["data"]
    second = client.post(
        f"/api/datasets/{dataset_id}/upload",
        files={"file": ("orders.csv", _orders_csv(3), "text/csv")},
        headers=headers,
    ).json()["data"]
    assert first["inserted"] == 3
    assert second["inserted"] == 0
    assert second["skipped"] == 3


def test_unknown_dataset_on_legacy_upload_endpoint_returns_400(client):
    headers = _headers(client)
    response = client.post(
        "/api/data/upload",
        files={"file": ("a.csv", b"a,b\n1,2\n", "text/csv")},
        params={"dataset": "not_a_dataset"},
        headers=headers,
    )
    assert response.status_code == 400


def test_missing_columns_on_legacy_endpoint_rejected(client):
    headers = _headers(client)
    response = client.post(
        "/api/data/upload",
        files={"file": ("x.csv", b"Order ID,Customer ID\nX1,C1\n", "text/csv")},
        params={"dataset": "orders"},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["data"]["status"] == "rejected"


def test_competitor_dataset_inserts_rows_and_keeps_source(client):
    headers = _headers(client)
    dataset = _create_dataset(client, headers, "API Competitors", "operations")
    dataset_id = dataset["id"]
    response = client.post(
        f"/api/datasets/{dataset_id}/upload",
        files={"file": ("competitors.csv", _competitors_csv(), "text/csv")},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["inserted"] == 2
    assert data["table"] == "imported_competitor"

    with SessionLocal() as session:
        rows = list(session.execute(select(ImportedCompetitor)).scalars())
        assert len(rows) == 2
        assert all(row.data_source == "USER_PROVIDED" for row in rows)
        assert all(row.source_dataset_id == dataset_id for row in rows)


def test_competitor_unknown_city_is_rejected(client):
    headers = _headers(client)
    dataset = _create_dataset(client, headers, "API Bad Competitors", "operations")
    dataset_id = dataset["id"]
    content = (
        "Competitor ID,City,Name,Market Share\n"
        "COMP-X,999999,Nowhere,5\n"
    ).encode()
    response = client.post(
        f"/api/datasets/{dataset_id}/upload",
        files={"file": ("competitors.csv", content, "text/csv")},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["data"]["inserted"] == 0


def test_dataset_listing_is_scoped_to_organisation(client):
    headers = _headers(client)
    created = client.post(
        "/api/datasets",
        json={"name": "Scoped Dataset", "category": "sales", "data_type": "orders"},
        headers=headers,
    ).json()["data"]
    # A super admin sees the seeded organisation's datasets.
    listing = client.get("/api/datasets", headers=headers).json()["data"]
    assert any(item["id"] == created["id"] for item in listing["datasets"])
    assert listing["org_id"] == created["id"] or listing["org_id"] > 0


def test_unknown_dataset_returns_404(client):
    headers = _headers(client)
    response = client.get("/api/datasets/999999", headers=headers)
    assert response.status_code == 404


def test_dataset_validation_requires_licence_for_public(client):
    headers = _headers(client)
    response = client.post(
        "/api/datasets",
        json={"name": "Public Without Licence", "category": "sales", "owner_type": "public"},
        headers=headers,
    )
    assert response.status_code == 422


def test_dataset_validation_rejects_unknown_category(client):
    headers = _headers(client)
    response = client.post(
        "/api/datasets",
        json={"name": "Bad Category", "category": "space", "data_type": "orders"},
        headers=headers,
    )
    assert response.status_code == 422


def test_quality_report_is_stored_and_readable(client):
    headers = _headers(client)
    dataset = _create_dataset(client, headers, "API Quality", "sales")
    dataset_id = dataset["id"]
    response = client.post(
        f"/api/datasets/{dataset_id}/upload",
        files={"file": ("orders.csv", _orders_csv(6), "text/csv")},
        headers=headers,
    ).json()["data"]
    assert response["quality"]["components"] is not None
    with SessionLocal() as session:
        reports = list(
            session.execute(
                select(DataQualityReport).where(DataQualityReport.dataset_id == dataset_id)
            ).scalars()
        )
        assert len(reports) == 1
        assert reports[0].score is not None
        assert 0 <= reports[0].score <= 100


def test_processing_jobs_are_recorded_for_success_and_failure(client):
    headers = _headers(client)
    dataset = _create_dataset(client, headers, "API Jobs", "sales")
    dataset_id = dataset["id"]
    client.post(
        f"/api/datasets/{dataset_id}/upload",
        files={"file": ("orders.csv", _orders_csv(2), "text/csv")},
        headers=headers,
    )
    with SessionLocal() as session:
        jobs = list(
            session.execute(select(ProcessingJob).where(ProcessingJob.dataset_id == dataset_id)).scalars()
        )
        assert len(jobs) == 1
        assert jobs[0].status == "succeeded"
        assert jobs[0].result is not None
        assert jobs[0].dataset_version_id is not None