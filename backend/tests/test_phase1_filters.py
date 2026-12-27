"""Phase 1: global filters, cross-module consistency and empty-result safety."""

import pytest

from tests.conftest import _session_headers

MODULES = [
    "/api/overview/kpis",
    "/api/overview/revenue-trend",
    "/api/overview/city-performance",
    "/api/overview/category-performance",
    "/api/revenue/summary",
    "/api/revenue/monthly",
    "/api/products/summary",
    "/api/products/trends",
    "/api/marketing/summary",
    "/api/customers/summary",
    "/api/customers/rfm",
    "/api/finance/summary",
    "/api/finance/profitability-breakdown",
    "/api/finance/profitability",
    "/api/market/overview",
    "/api/market/city-opportunity",
]

COMBOS = [
    {},
    {"start_date": "2026-01-01", "end_date": "2026-06-30"},
    {"city_id": 4},
    {"category": "Burgers"},
    {"order_status": "pending"},
    {
        "city_id": 1,
        "category": "Burgers",
        "order_status": "all",
        "start_date": "2026-01-01",
        "end_date": "2026-12-31",
    },
]


def _data(client, path, params=None):
    response = client.get(path, params=params)
    assert response.status_code == 200, (path, params, response.text[:300])
    body = response.json()
    assert body["success"] is True
    return body["data"]


def _kpi(data, key):
    return {row["id"]: row for row in data["kpis"]}[key]["value"]


@pytest.mark.parametrize("params", COMBOS)
def test_revenue_and_order_totals_agree_across_modules(client, params):
    overview = _data(client, "/api/overview/kpis", params)
    revenue = _data(client, "/api/revenue/summary", params)
    finance = _data(client, "/api/finance/summary", params)
    breakdown = _data(client, "/api/finance/profitability-breakdown", params)
    marketing = _data(client, "/api/marketing/summary", params)
    customers = _data(client, "/api/customers/summary", params)

    revenue_total = _kpi(overview, "total_revenue")
    orders_total = _kpi(overview, "total_orders")

    assert revenue_total == pytest.approx(revenue["total_revenue"], abs=0.01)
    assert orders_total == revenue["total_orders"]
    assert revenue_total == pytest.approx(finance["revenue"], abs=0.01)
    assert revenue_total == pytest.approx(breakdown["revenue"], abs=0.01)
    assert revenue_total == pytest.approx(marketing["totals"]["total_revenue"], abs=0.01)
    assert orders_total == marketing["totals"]["total_orders"]
    assert revenue_total == pytest.approx(customers["revenue"], abs=0.01)
    assert orders_total == customers["orders"]


@pytest.mark.parametrize("params", COMBOS)
def test_filters_are_echoed_and_applied_by_every_module(client, params):
    for path in MODULES:
        response = client.get(path, params=params)
        assert response.status_code == 200, (path, params, response.text[:300])
        body = response.json()
        if "filters" in body:
            applied = body["filters"]
            if "start_date" in params:
                assert applied["start_date"] == params["start_date"], path
            if "end_date" in params:
                assert applied["end_date"] == params["end_date"], path
            if "city_id" in params:
                assert applied["city_id"] == params["city_id"], path
            if "category" in params:
                assert applied["category"] == params["category"], path
            if "order_status" in params:
                assert applied["order_status"] == params["order_status"], path

    if params.get("category"):
        products = _data(client, "/api/products/top", {**params, "limit": 200})
        assert all(row["category"] == params["category"] for row in products["products"])


@pytest.mark.parametrize(
    "params",
    [
        {"city_id": 4, "start_date": "2026-01-01", "end_date": "2026-12-31"},
        {"category": "Burgers", "order_status": "all"},
        {"city_id": 1, "order_status": "pending"},
    ],
)
def test_market_city_performance_matches_overview(client, params):
    overview = _data(client, "/api/overview/city-performance", params)
    market = _data(client, "/api/market/city-opportunity", params)
    by_city = {row["city"]: row for row in overview["cities"]}
    for row in market["scored_cities"]:
        if row["city"] in by_city and row["revenue"] is not None:
            assert row["revenue"] == pytest.approx(by_city[row["city"]]["revenue"], abs=0.01)
            assert row["orders"] == by_city[row["city"]]["orders"]


def test_product_category_revenue_matches_category_endpoint_with_filters(client):
    params = {"city_id": 2, "category": "Burgers", "start_date": "2025-12-04", "end_date": "2026-12-04"}
    summary = _data(client, "/api/products/summary", params)["kpis"]
    categories = _data(client, "/api/overview/category-performance", params)["categories"]
    assert len(categories) == 1
    assert categories[0]["category"] == "Burgers"
    assert summary["total_product_revenue"] == pytest.approx(categories[0]["revenue"], abs=0.01)


def test_report_preview_uses_global_filter_combination(client):
    headers = _session_headers(client, "admin", "test-admin-pass-123")
    params = {
        "report_type": "executive",
        "format": "json",
        "start_date": "2026-01-01",
        "end_date": "2026-06-30",
        "city_id": 4,
        "category": "Burgers",
        "order_status": "completed",
    }
    response = client.post("/api/reports/preview", params=params, headers=headers)
    assert response.status_code == 200, response.text[:300]
    body = response.json()
    preview = body["data"]
    applied = preview["filters"]
    assert applied["start_date"] == "2026-01-01"
    assert applied["end_date"] == "2026-06-30"
    assert applied["city_id"] == 4
    assert applied["category"] == "Burgers"
    assert applied["order_status"] == "completed"

    overview = _data(client, "/api/overview/kpis", params)
    preview_kpis = {row["label"]: row for row in preview["kpis"]}
    assert preview_kpis["Total Revenue"]["value"] == pytest.approx(
        _kpi(overview, "total_revenue"), abs=0.01
    )
    assert preview_kpis["Total Orders"]["value"] == _kpi(overview, "total_orders")


def test_unknown_filter_values_are_rejected_safely(client):
    assert client.get("/api/overview/kpis", params={"category": "Nope"}).status_code == 400
    assert client.get("/api/revenue/summary", params={"order_status": "nope"}).status_code == 400
    assert client.get("/api/market/overview", params={"city_id": 999}).status_code == 404
    assert client.get("/api/market/city-opportunity", params={"category": "Nope"}).status_code == 400


@pytest.mark.parametrize("path", MODULES)
def test_empty_date_range_returns_safe_empty_result(client, path):
    response = client.get(path, params={"start_date": "2030-01-01", "end_date": "2030-01-31"})
    assert response.status_code == 200, (path, response.text[:300])
    body = response.json()
    assert body["success"] is True
    assert body["data"] is not None


@pytest.mark.parametrize(
    "params",
    [
        {"start_date": "2030-01-01"},
        {"end_date": "2020-01-01"},
    ],
)
def test_single_bound_outside_dataset_returns_empty_result(client, params):
    for path in (
        "/api/overview/kpis",
        "/api/revenue/summary",
        "/api/market/city-opportunity",
    ):
        response = client.get(path, params=params)
        assert response.status_code == 200, (path, response.text[:300])
    revenue = _data(client, "/api/revenue/summary", params)
    assert revenue["total_revenue"] == 0.0
    assert revenue["total_orders"] == 0


def test_empty_date_range_finance_and_market_are_zero_or_empty(client):
    params = {"start_date": "2030-01-01", "end_date": "2030-01-31"}
    revenue = _data(client, "/api/revenue/summary", params)
    assert revenue["total_revenue"] == 0.0
    assert revenue["total_orders"] == 0
    customers = _data(client, "/api/customers/summary", params)
    assert customers["active_customers"] == 0
    assert customers["orders"] == 0
    market = _data(client, "/api/market/city-opportunity", params)
    assert all((row["orders"] or 0) == 0 for row in market["scored_cities"])


ALL_READ_ENDPOINTS = MODULES + [
    "/api/revenue/daily",
    "/api/revenue/weekly",
    "/api/revenue/growth",
    "/api/revenue/by-city",
    "/api/revenue/by-category",
    "/api/revenue/by-category/trend",
    "/api/revenue/by-weekday",
    "/api/revenue/by-hour",
    "/api/revenue/insights",
    "/api/products",
    "/api/products/performance",
    "/api/products/top",
    "/api/products/categories",
    "/api/products/profitability",
    "/api/products/classification",
    "/api/products/low-performing",
    "/api/marketing/campaigns",
    "/api/marketing/discount-analysis",
    "/api/marketing/campaign-performance",
    "/api/marketing/roi",
    "/api/marketing/customer-segments",
    "/api/customers",
    "/api/customers/segments",
    "/api/customers/top",
    "/api/customers/retention",
    "/api/customers/cohorts",
    "/api/customers/clv",
    "/api/customers/churn-risk",
    "/api/customers/recommendations",
    "/api/finance/monthly-expenses",
    "/api/finance/expenses-by-category",
    "/api/finance/city-profitability",
    "/api/finance/insights",
    "/api/market/cities",
]


def test_every_read_endpoint_handles_combined_filters(client):
    params = {
        "start_date": "2026-01-01",
        "end_date": "2026-06-30",
        "city_id": 1,
        "category": "Burgers",
        "order_status": "pending",
    }
    for path in ALL_READ_ENDPOINTS:
        response = client.get(path, params=params)
        assert response.status_code == 200, (path, response.text[:300])
        assert response.json()["success"] is True, path


def test_every_read_endpoint_handles_empty_window(client):
    params = {"start_date": "2030-01-01", "end_date": "2030-01-31"}
    for path in ALL_READ_ENDPOINTS:
        response = client.get(path, params=params)
        assert response.status_code == 200, (path, response.text[:300])
        assert response.json()["success"] is True, path


def test_all_report_types_preview_with_filters(client):
    headers = _session_headers(client, "admin", "test-admin-pass-123")
    params = {
        "format": "json",
        "start_date": "2026-01-01",
        "end_date": "2026-06-30",
        "city_id": 1,
        "order_status": "all",
    }
    for report_type in [
        "executive",
        "revenue",
        "customer",
        "product",
        "marketing",
        "financial",
        "market_expansion",
        "recommendations",
    ]:
        response = client.post("/api/reports/preview", params={**params, "report_type": report_type}, headers=headers)
        assert response.status_code == 200, (report_type, response.text[:300])
        body = response.json()
        assert body["success"] is True, report_type
        assert body["data"]["filters"]["order_status"] == "all", report_type
        assert body["data"]["filters"]["city_id"] == 1, report_type


def test_revenue_export_respects_filters(client):
    params = {"city_id": 4, "category": "Burgers", "order_status": "completed"}
    response = client.get("/api/revenue/export", params=params)
    assert response.status_code == 200
    text = response.text
    summary = _data(client, "/api/revenue/summary", params)
    assert str(summary["total_revenue"]) in text
