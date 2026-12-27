"""Regression tests for the Part 11 report & export endpoints.

These cover the contract the Reports page depends on: templates, preview,
generation in all four formats, download, history, deletion, data export and
the path-traversal guard. Added in Part 12 after a live 500 in
``/api/reports/export-data`` (``datetime.datetime`` used on an imported class)
showed the endpoints had no automated coverage.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


REPORT_TYPES = [
    "executive",
    "revenue",
    "customer",
    "product",
    "marketing",
    "financial",
    "market_expansion",
    "recommendations",
]
FORMATS = ["pdf", "xlsx", "csv", "json"]


def test_templates_returns_all_report_types(client):
    response = client.get("/api/reports/templates")

    assert response.status_code == 200
    body = response.json()
    templates = body["data"]["templates"]
    assert {t["report_type"] for t in templates} == set(REPORT_TYPES)
    for template in templates:
        assert template["title"]
        assert template["sections"]


@pytest.mark.parametrize("report_type", REPORT_TYPES)
def test_preview_returns_sections_and_kpis(client, report_type):
    response = client.post("/api/reports/preview", params={"report_type": report_type, "format": "json"})

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["report_type"] == report_type
    assert isinstance(data["sections"], list)
    assert isinstance(data["kpis"], list)
    assert data["data_source"] == "SYNTHETIC DEMO DATA"
    assert data["methodology"]["notes"]


@pytest.mark.parametrize("export_format", FORMATS)
def test_generate_and_download_every_format(client, export_format):
    generated = client.post(
        "/api/reports/generate",
        json={"report_type": "executive", "format": export_format},
    )

    assert generated.status_code == 200
    payload = generated.json()["data"]
    assert payload["file_size_bytes"] > 0

    download = client.get(f"/api/reports/download/{payload['report_id']}")
    assert download.status_code == 200
    assert len(download.content) > 0


def test_undeclared_format_is_rejected(client):
    response = client.post(
        "/api/reports/generate",
        json={"report_type": "executive", "format": "docx"},
    )

    assert response.status_code == 400


def test_unknown_report_type_is_rejected(client):
    response = client.post(
        "/api/reports/preview",
        params={"report_type": "does-not-exist", "format": "json"},
    )

    assert response.status_code == 400


def test_download_rejects_path_traversal(client):
    response = client.get("/api/reports/download/..%2F..%2F..%2Fetc%2Fpasswd")

    assert response.status_code == 404


def test_generated_report_is_listed_and_can_be_deleted(client):
    generated = client.post(
        "/api/reports/generate",
        json={"report_type": "revenue", "format": "csv"},
    )
    assert generated.status_code == 200
    report_id = generated.json()["data"]["report_id"]

    history = client.get("/api/reports/history")
    assert history.status_code == 200
    assert report_id in {entry["report_id"] for entry in history.json()["data"]["reports"]}

    from tests.conftest import TEST_ADMIN_PASSWORD, login_session

    headers = login_session(client, "admin", TEST_ADMIN_PASSWORD)

    deleted = client.delete(f"/api/reports/{report_id}", headers=headers)
    assert deleted.status_code == 200

    assert client.get(f"/api/reports/download/{report_id}").status_code == 404


@pytest.mark.parametrize("export_type", ["all", "revenue", "customers", "products", "marketing", "finance"])
@pytest.mark.parametrize("export_format", ["json", "csv"])
def test_export_data_returns_content(client, export_type, export_format):
    response = client.post(
        "/api/reports/export-data",
        json={"export_type": export_type, "format": export_format},
    )

    assert response.status_code == 200
    assert len(response.content) > 0


def test_export_data_meta_has_generated_at(client):
    response = client.post(
        "/api/reports/export-data",
        json={"export_type": "revenue", "format": "json"},
    )

    assert response.status_code == 200
    assert response.json()["meta"]["generated_at"].endswith("Z")
