"""Phase 11 enterprise intelligence regression tests from browser QA."""

import pytest


@pytest.fixture()
def default_alert_config(client):
    """Restore the alert config after each test so the shared test DB stays clean."""
    original = client.get("/api/enterprise/alerts/config").json()["data"]
    yield original
    client.put("/api/enterprise/alerts/config", json=original)


def test_alert_config_rejects_out_of_range_threshold(client, default_alert_config):
    before = client.get("/api/enterprise/alerts/config").json()["data"]
    response = client.put(
        "/api/enterprise/alerts/config",
        json={"thresholds": {"revenue_drop_pct": 150}, "notifications": {}},
    )
    assert response.status_code == 400
    assert "revenue_drop_pct" in response.json()["error"]["message"]
    after = client.get("/api/enterprise/alerts/config").json()["data"]
    assert after == before


def test_alert_config_rejects_unknown_key_and_bad_severity(client, default_alert_config):
    unknown = client.put(
        "/api/enterprise/alerts/config",
        json={"thresholds": {"not_a_threshold": 5}, "notifications": {}},
    )
    assert unknown.status_code == 400
    assert "Unknown alert threshold" in unknown.json()["error"]["message"]

    severity = client.put(
        "/api/enterprise/alerts/config",
        json={"thresholds": {}, "notifications": {"minimum_severity": "urgent"}},
    )
    assert severity.status_code == 400
    assert "minimum_severity" in severity.json()["error"]["message"]

    non_numeric = client.put(
        "/api/enterprise/alerts/config",
        json={"thresholds": {"sales_drop_pct": "abc"}, "notifications": {}},
    )
    assert non_numeric.status_code in (400, 422)


def test_alert_config_valid_save_persists(client, default_alert_config):
    payload = {
        "thresholds": {"revenue_drop_pct": 15, "sales_drop_pct": 20},
        "notifications": {"minimum_severity": "warning", "in_app": True, "email": False},
    }
    response = client.put("/api/enterprise/alerts/config", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["data"]["saved"] is True
    assert body["data"]["config"]["thresholds"]["revenue_drop_pct"] == 15
    assert body["data"]["config"]["thresholds"]["sales_drop_pct"] == 20
    assert body["data"]["config"]["notifications"]["minimum_severity"] == "warning"

    persisted = client.get("/api/enterprise/alerts/config").json()["data"]
    assert persisted["thresholds"]["revenue_drop_pct"] == 15
    assert persisted["thresholds"]["sales_drop_pct"] == 20
    assert persisted["notifications"]["minimum_severity"] == "warning"


def test_product_comparison_with_explicit_ids(client):
    options = client.get("/api/enterprise/comparisons", params={"kind": "product"}).json()["data"]["options"]["products"]
    ids = [item["id"] for item in options]
    assert len(ids) >= 2
    left, right = ids[0], ids[1]
    response = client.get(
        "/api/enterprise/comparisons",
        params={"kind": "product", "left": left, "right": right},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["selection"] == {"left": left, "right": right}
    comparison = data["comparison"]
    assert comparison["entity_type"] == "product"
    assert comparison["left"]["raw"]["product_id"] == left
    assert comparison["right"]["raw"]["product_id"] == right
    assert "revenue" in comparison["metrics"]


def test_product_comparison_same_entity_picks_different_right(client):
    options = client.get("/api/enterprise/comparisons", params={"kind": "product"}).json()["data"]["options"]["products"]
    ids = [item["id"] for item in options]
    assert len(ids) >= 2
    left = ids[0]
    response = client.get(
        "/api/enterprise/comparisons",
        params={"kind": "product", "left": left, "right": left},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["selection"]["left"] == left
    assert data["selection"]["right"] != left
    assert data["comparison"]["right"]["raw"]["product_id"] != left


def test_product_comparison_unknown_id_falls_back(client):
    response = client.get(
        "/api/enterprise/comparisons",
        params={"kind": "product", "left": "PROD-UNKNOWN", "right": "PROD-UNKNOWN"},
    )
    assert response.status_code == 200
    selection = response.json()["data"]["selection"]
    assert selection["left"] is not None
    assert selection["right"] not in (None, selection["left"])


def test_campaign_comparison_with_explicit_ids(client):
    options = client.get("/api/enterprise/comparisons", params={"kind": "campaign"}).json()["data"]["options"]["campaigns"]
    ids = [item["id"] for item in options]
    assert len(ids) >= 2
    left, right = ids[0], ids[1]
    response = client.get(
        "/api/enterprise/comparisons",
        params={"kind": "campaign", "left": left, "right": right},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["selection"] == {"left": left, "right": right}
    comparison = data["comparison"]
    assert comparison["entity_type"] == "campaign"
    assert comparison["left"]["raw"]["campaign_id"] == left
    assert comparison["right"]["raw"]["campaign_id"] == right
    assert "roi_pct" in comparison["metrics"]


def test_campaign_comparison_same_entity_picks_different_right(client):
    options = client.get("/api/enterprise/comparisons", params={"kind": "campaign"}).json()["data"]["options"]["campaigns"]
    ids = [item["id"] for item in options]
    assert len(ids) >= 2
    left = ids[0]
    response = client.get(
        "/api/enterprise/comparisons",
        params={"kind": "campaign", "left": left, "right": left},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["selection"]["left"] == left
    assert data["selection"]["right"] != left
    assert data["comparison"]["right"]["raw"]["campaign_id"] != left


def test_city_comparison_same_entity_and_invalid_ids(client):
    options = client.get("/api/enterprise/comparisons", params={"kind": "city"}).json()["data"]["options"]["cities"]
    ids = [str(item["id"]) for item in options]
    assert len(ids) >= 2
    left = ids[0]
    same = client.get(
        "/api/enterprise/comparisons",
        params={"kind": "city", "left": left, "right": left},
    )
    assert same.status_code == 200
    same_data = same.json()["data"]
    assert same_data["selection"]["left"] == left
    assert same_data["selection"]["right"] != left
    assert same_data["comparison"]["left"]["name"] != same_data["comparison"]["right"]["name"]

    explicit = client.get(
        "/api/enterprise/comparisons",
        params={"kind": "city", "left": ids[0], "right": ids[1]},
    )
    assert explicit.status_code == 200
    explicit_data = explicit.json()["data"]
    names = {str(item["id"]): item["name"] for item in options}
    assert explicit_data["selection"] == {"left": ids[0], "right": ids[1]}
    assert explicit_data["comparison"]["left"]["name"] == names[ids[0]]
    assert explicit_data["comparison"]["right"]["name"] == names[ids[1]]

    invalid = client.get(
        "/api/enterprise/comparisons",
        params={"kind": "city", "left": "abc", "right": "999"},
    )
    assert invalid.status_code == 200
    invalid_data = invalid.json()["data"]
    assert invalid_data["selection"]["left"] in ids
    assert invalid_data["selection"]["right"] in ids
    assert invalid_data["selection"]["right"] != invalid_data["selection"]["left"]


@pytest.mark.parametrize("kind", ["invalid", "unknown", "sales"])
def test_invalid_comparison_kind_returns_400(client, kind):
    response = client.get("/api/enterprise/comparisons", params={"kind": kind})
    assert response.status_code == 400
    assert "Unsupported comparison type" in response.json()["error"]["message"]

    export = client.get("/api/enterprise/comparisons/export", params={"kind": kind})
    assert export.status_code == 400
    assert "Unsupported comparison type" in export.json()["error"]["message"]


def test_report_endpoints_reject_invalid_dates_with_400(client):
    preview = client.post(
        "/api/reports/preview",
        params={"report_type": "executive", "format": "pdf", "start_date": "bad-date"},
    )
    assert preview.status_code == 400
    assert "must be a valid ISO date" in preview.json()["error"]["message"]

    generate = client.post(
        "/api/reports/generate",
        json={"report_type": "executive", "format": "csv", "start_date": "bad-date"},
    )
    assert generate.status_code == 400
    assert "must be a valid ISO date" in generate.json()["error"]["message"]

    export = client.post(
        "/api/reports/export-data",
        json={"export_type": "revenue", "format": "json", "start_date": "bad-date"},
    )
    assert export.status_code == 400
    assert "must be a valid ISO date" in export.json()["error"]["message"]


def test_custom_report_sections_are_filtered_and_validated(client):
    preview = client.post(
        "/api/reports/preview",
        params={"report_type": "executive", "format": "json"},
    ).json()["data"]
    available = [section["title"] for section in preview["sections"]]
    assert len(available) >= 2
    chosen = [available[1], available[3]]

    generated = client.post(
        "/api/reports/generate",
        json={
            "report_type": "executive",
            "format": "json",
            "custom_sections": chosen,
        },
    )
    assert generated.status_code == 200
    report_id = generated.json()["data"]["report_id"]
    downloaded = client.get(f"/api/reports/download/{report_id}")
    assert downloaded.status_code == 200
    report = downloaded.json()
    assert [section["title"] for section in report["sections"]] == chosen

    pdf = client.post(
        "/api/reports/generate",
        json={"report_type": "executive", "format": "pdf", "custom_sections": [chosen[0]]},
    )
    assert pdf.status_code == 200
    pdf_download = client.get(f"/api/reports/download/{pdf.json()['data']['report_id']}")
    assert pdf_download.status_code == 200
    assert pdf_download.content.startswith(b"%PDF")

    empty = client.post(
        "/api/reports/generate",
        json={"report_type": "executive", "format": "json", "custom_sections": []},
    )
    assert empty.status_code == 400
    assert "at least one" in empty.json()["error"]["message"]

    unknown = client.post(
        "/api/reports/generate",
        json={"report_type": "executive", "format": "json", "custom_sections": ["Not a section"]},
    )
    assert unknown.status_code == 400
    assert "Unknown report section" in unknown.json()["error"]["message"]


def test_global_search_includes_metrics_and_insights_groups(client):
    response = client.get("/api/search", params={"q": "customer"})
    assert response.status_code == 200
    data = response.json()["data"]
    kinds = {group["kind"] for group in data["groups"]}
    assert "metrics" in kinds
    assert "insights" in kinds
    for group in data["groups"]:
        for result in group["results"]:
            assert result["route"].startswith("/")
