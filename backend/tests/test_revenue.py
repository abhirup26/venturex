"""Revenue calculations, filters and reconciliation."""

from tests.conftest import scalar


def test_summary_matches_database(client, sqlite_db):
    data = client.get("/api/revenue/summary").json()["data"]

    expected_revenue = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(SUM(order_value), 2) FROM orders WHERE status = 'completed' AND is_return = 0",
        )
    )
    expected_cogs = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(SUM(oi.line_cost), 2) FROM order_item oi "
            "JOIN orders o ON o.order_id = oi.order_id "
            "WHERE o.status = 'completed' AND o.is_return = 0",
        )
    )

    assert data["total_revenue"] == expected_revenue
    assert data["gross_profit"] == round(expected_revenue - expected_cogs, 2)
    assert data["avg_order_value"] == round(expected_revenue / data["total_orders"], 2)


def test_monthly_totals_reconcile_with_summary(client):
    summary = client.get("/api/revenue/summary").json()["data"]
    monthly = client.get("/api/revenue/monthly").json()["data"]
    assert monthly["totals"]["revenue"] == summary["total_revenue"]
    assert monthly["totals"]["orders"] == summary["total_orders"]

    daily = client.get("/api/revenue/daily").json()["data"]
    assert daily["totals"]["revenue"] == summary["total_revenue"]
    assert daily["totals"]["orders"] == summary["total_orders"]


def test_by_city_matches_sql(client, sqlite_db):
    cities = client.get("/api/revenue/by-city").json()["data"]["cities"]
    for city in cities:
        expected = float(
            scalar(
                sqlite_db,
                "SELECT ROUND(COALESCE(SUM(order_value), 0), 2) FROM orders "
                "WHERE status = 'completed' AND is_return = 0 AND city_id = ?",
                (city["city_id"],),
            )
        )
        assert city["revenue"] == expected
        assert city["share_of_revenue_pct"] is not None


def test_by_category_matches_sql(client, sqlite_db):
    categories = client.get("/api/revenue/by-category").json()["data"]["categories"]
    assert len(categories) == 11
    for category in categories:
        expected = float(
            scalar(
                sqlite_db,
                "SELECT ROUND(COALESCE(SUM(oi.line_value), 0), 2) FROM order_item oi "
                "JOIN orders o ON o.order_id = oi.order_id "
                "JOIN product p ON p.product_id = oi.product_id "
                "WHERE o.status = 'completed' AND o.is_return = 0 AND p.category = ?",
                (category["category"],),
            )
        )
        assert category["revenue"] == expected


def test_date_filter_matches_sql(client, sqlite_db):
    params = "start_date=2026-01-01&end_date=2026-03-31"
    data = client.get(f"/api/revenue/summary?{params}").json()
    expected = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(COALESCE(SUM(order_value), 0), 2) FROM orders "
            "WHERE status = 'completed' AND is_return = 0 "
            "AND date(order_date) BETWEEN '2026-01-01' AND '2026-03-31'",
        )
    )
    assert data["data"]["total_revenue"] == expected
    assert data["filters"]["start_date"] == "2026-01-01"
    assert data["filters"]["end_date"] == "2026-03-31"


def test_city_filter_matches_sql(client, sqlite_db):
    data = client.get("/api/revenue/summary?city_id=1").json()
    expected = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(COALESCE(SUM(order_value), 0), 2) FROM orders "
            "WHERE status = 'completed' AND is_return = 0 AND city_id = 1",
        )
    )
    assert data["data"]["total_revenue"] == expected
    assert data["filters"]["city"] == "Hyderabad"


def test_category_filter_restricts_orders(client, sqlite_db):
    data = client.get("/api/revenue/summary?category=Burgers").json()
    expected = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(COALESCE(SUM(o.order_value), 0), 2) FROM orders o "
            "WHERE o.status = 'completed' AND o.is_return = 0 AND o.order_id IN ("
            "  SELECT oi.order_id FROM order_item oi JOIN product p ON p.product_id = oi.product_id "
            "  WHERE p.category = 'Burgers')",
        )
    )
    assert data["data"]["total_revenue"] == expected
    assert data["filters"]["category"] == "Burgers"


def test_segment_filter_matches_sql(client, sqlite_db):
    data = client.get("/api/revenue/summary?segment=Champions").json()
    expected = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(COALESCE(SUM(o.order_value), 0), 2) FROM orders o "
            "JOIN customer c ON c.customer_id = o.customer_id "
            "WHERE o.status = 'completed' AND o.is_return = 0 AND c.segment = 'Champions'",
        )
    )
    assert data["data"]["total_revenue"] == expected


def test_order_status_filter_pending(client, sqlite_db):
    data = client.get("/api/revenue/summary?order_status=pending").json()
    expected = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(COALESCE(SUM(order_value), 0), 2) FROM orders "
            "WHERE status = 'pending' AND is_return = 0",
        )
    )
    assert data["data"]["total_revenue"] == expected


def test_empty_date_range_returns_zeros(client):
    body = client.get("/api/revenue/summary?start_date=2030-01-01&end_date=2030-01-31").json()
    assert body["success"] is True
    assert body["data"]["total_revenue"] == 0.0
    assert body["data"]["total_orders"] == 0
    assert body["data"]["avg_order_value"] is None
    assert body["data"]["revenue_growth_pct"] is None

    monthly = client.get("/api/revenue/monthly?start_date=2030-01-01&end_date=2030-01-31").json()
    assert monthly["data"]["months"] == [
        {"period": "2030-01", "revenue": 0.0, "orders": 0, "avg_order_value": None}
    ]


def test_summary_names_the_comparison_basis_it_used(client):
    data = client.get("/api/revenue/summary").json()["data"]
    basis = data["comparison_basis"]
    assert basis in {"previous_equal_window", "window_halves"}
    assert data["previous_period"]["basis"] == basis

    definition = data["definitions"]["revenue_growth_pct"]
    if basis == "window_halves":
        assert data["previous_period"]["label"] == "First half of the selected period"
        assert "previous" not in definition
        assert "first-half" in definition
    else:
        assert data["previous_period"]["label"] == "Equal-length window before the selected period"
        assert "equal-length window" in definition


def test_summary_compares_with_the_prior_window_when_one_exists(client):
    data = client.get(
        "/api/revenue/summary?start_date=2026-06-01&end_date=2026-11-30"
    ).json()["data"]
    assert data["comparison_basis"] == "previous_equal_window"
    assert data["previous_period"]["end"] == "2026-05-31"
    assert data["revenue_growth_pct"] is not None
