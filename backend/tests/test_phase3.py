"""Phase 3 tests: advanced BI endpoints, calculations and exports."""

from tests.conftest import scalar


def test_bi_endpoints_return_success(client):
    paths = [
        "/api/business-intelligence/insights",
        "/api/business-intelligence/profitability",
        "/api/business-intelligence/clv",
        "/api/business-intelligence/marketing-roi",
        "/api/business-intelligence/comparisons",
        "/api/business-intelligence/alerts",
        "/api/business-intelligence/executive-summary",
    ]
    for path in paths:
        response = client.get(path)
        assert response.status_code == 200, (path, response.text)
        payload = response.json()
        assert payload["success"] is True
        assert payload["data"] is not None


def test_profitability_reconciles_with_finance(client, sqlite_db):
    bi = client.get("/api/business-intelligence/profitability").json()["data"]
    finance = client.get("/api/finance/summary").json()["data"]

    assert bi["company"]["revenue"] == finance["revenue"]
    assert bi["company"]["gross_profit"] == finance["gross_profit"]
    assert bi["company"]["gross_margin_pct"] == finance["gross_margin_pct"]

    product_revenue = sum(item.get("revenue", 0) or 0 for item in bi.get("products", []))
    category_revenue = sum(item.get("revenue", 0) or 0 for item in bi.get("categories", []))
    assert round(product_revenue, 2) == round(category_revenue, 2)

    assert bi["cost_availability"]["product_cost"]["unavailable_products"] >= 0
    assert bi["cost_availability"]["operating_expenses"]["net_profit_available"] == finance["net_profit_available"]


def test_clv_methodology_and_calculations(client):
    data = client.get("/api/business-intelligence/clv").json()["data"]
    assert data["methodology"]["historical_clv"]
    assert data["methodology"]["predictive_12_month_estimate"]
    assert isinstance(data["methodology"]["limitations"], list)
    assert data["customers_with_orders"] >= 0
    if data["average_historical_clv"] is not None:
        assert data["total_historical_value"] >= 0


def test_marketing_roi_calculations(client):
    data = client.get("/api/business-intelligence/marketing-roi").json()["data"]
    assert data["customer_acquisition_cost"]["available"] is False
    assert data["customer_acquisition_cost"]["value"] is None
    programme = data["roi"]["programme"]
    if programme["campaign_cost"] and programme["campaign_cost"] > 0:
        assert programme["roi_pct"] is not None or programme["return_on_spend_pct"] is not None
    assert isinstance(data["roi"].get("per_campaign", []), list)


def test_comparisons_and_zero_baseline_handling(client):
    data = client.get("/api/business-intelligence/comparisons").json()["data"]
    for key in ("month_comparison", "quarter_comparison", "year_comparison"):
        assert key in data
        block = data[key]
        assert "metrics" in block
        for metric, values in block["metrics"].items():
            assert "current" in values and "previous" in values
            assert "percentage_change" in values
            if values["previous"] == 0:
                assert values["percentage_change"] is None


def test_alerts_are_unique(client):
    data = client.get("/api/business-intelligence/alerts").json()["data"]
    ids = [alert["id"] for alert in data["alerts"]]
    assert len(ids) == len(set(ids))
    for alert in data["alerts"]:
        assert alert["severity"] in {"critical", "warning", "info"}
        assert alert["suggested_action"]
        assert alert["date"]


def test_executive_summary_accuracy(client):
    executive = client.get("/api/business-intelligence/executive-summary").json()["data"]
    finance = client.get("/api/finance/summary").json()["data"]
    assert executive["revenue_profit_highlights"]["revenue"] == finance["revenue"]
    assert executive["revenue_profit_highlights"]["gross_profit"] == finance["gross_profit"]
    assert executive["overall_performance"]["revenue"] == finance["revenue"]
    assert isinstance(executive["risks"], list)
    assert isinstance(executive["recommended_actions"], list)


def test_global_filter_integration(client, sqlite_db):
    unfiltered = client.get("/api/business-intelligence/profitability").json()["data"]
    city_id = scalar(sqlite_db, "SELECT id FROM city ORDER BY id LIMIT 1")
    filtered = client.get("/api/business-intelligence/profitability", params={"city_id": city_id}).json()["data"]
    assert filtered["period"] is not None
    assert (filtered["company"]["revenue"] or 0) <= (unfiltered["company"]["revenue"] or 0) + 1e-9


def test_executive_pdf_export(client):
    response = client.post(
        "/api/reports/generate",
        json={"report_type": "executive", "format": "pdf"},
    )
    assert response.status_code == 200, response.text
    report_id = response.json()["data"]["report_id"]
    download = client.get(f"/api/reports/download/{report_id}")
    assert download.status_code == 200
    assert len(download.content) > 100
    assert download.headers.get("content-type", "").startswith("application/pdf")
