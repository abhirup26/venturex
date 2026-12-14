"""Invalid input handling and the shared response envelope."""

def test_invalid_date_format(client):
    response = client.get("/api/revenue/summary?start_date=2026-13-01")
    assert response.status_code == 400
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "invalid_parameter"
    assert "start_date" in body["error"]["message"]


def test_start_after_end_is_rejected(client):
    response = client.get("/api/revenue/summary?start_date=2026-06-01&end_date=2026-01-01")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_parameter"


def test_unknown_city_returns_404(client):
    response = client.get("/api/revenue/summary?city_id=999")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "not_found"
    assert body["error"]["details"]["available"]


def test_unknown_category_and_segment(client):
    assert client.get("/api/products?category=Nope").status_code == 400
    assert client.get("/api/customers?segment=Nope").status_code == 400


def test_invalid_order_status_and_granularity(client):
    assert client.get("/api/revenue/summary?order_status=refunded").status_code == 400
    assert (
        client.get("/api/overview/revenue-trend?granularity=quarterly").status_code == 400
    )


def test_invalid_pagination_is_422(client):
    response = client.get("/api/customers?page=0")
    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "invalid_request"


def test_unknown_route_returns_envelope(client):
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    assert response.json()["success"] is False


def test_filters_are_echoed(client):
    body = client.get(
        "/api/overview/kpis?city_id=1&category=Burgers&order_status=completed"
    ).json()
    filters = body["filters"]
    assert filters["city_id"] == 1
    assert filters["city"] == "Hyderabad"
    assert filters["category"] == "Burgers"
    assert filters["order_status"] == "completed"
    assert body["meta"]["currency"] == "INR"


def test_empty_dataset_returns_null_metrics(client):
    body = client.get(
        "/api/overview/kpis?start_date=2030-01-01&end_date=2030-01-31"
    ).json()
    assert body["success"] is True
    kpis = {item["id"]: item for item in body["data"]["kpis"]}
    assert kpis["total_revenue"]["value"] == 0.0
    assert kpis["avg_order_value"]["value"] is None
    assert kpis["avg_order_value"]["available"] is False
