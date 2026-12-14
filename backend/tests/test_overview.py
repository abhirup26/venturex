"""Overview endpoints and their reconciliation with direct SQL."""

from tests.conftest import scalar


def test_kpis_match_direct_sql(client, sqlite_db):
    body = client.get("/api/overview/kpis").json()
    assert body["success"] is True
    kpis = {item["id"]: item for item in body["data"]["kpis"]}

    expected_revenue = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(SUM(order_value), 2) FROM orders "
            "WHERE status = 'completed' AND is_return = 0",
        )
    )
    expected_orders = int(
        scalar(
            sqlite_db,
            "SELECT COUNT(*) FROM orders WHERE status = 'completed' AND is_return = 0",
        )
    )

    assert kpis["total_revenue"]["value"] == expected_revenue
    assert kpis["total_orders"]["value"] == expected_orders
    assert kpis["avg_order_value"]["value"] == round(expected_revenue / expected_orders, 2)
    assert kpis["gross_profit"]["value"] < expected_revenue
    assert kpis["gross_margin"]["available"] is True


def test_kpis_exclude_cancelled_and_returned_orders(client, sqlite_db):
    revenue = client.get("/api/revenue/summary").json()["data"]["total_revenue"]
    cancelled = float(
        scalar(
            sqlite_db,
            "SELECT COALESCE(SUM(order_value), 0) FROM orders "
            "WHERE status = 'cancelled' AND is_return = 0",
        )
    )
    returned = float(
        scalar(sqlite_db, "SELECT COALESCE(SUM(order_value), 0) FROM orders WHERE is_return = 1")
    )
    assert cancelled > 0 and returned > 0
    assert revenue < revenue + cancelled
    assert revenue == float(
        scalar(
            sqlite_db,
            "SELECT ROUND(SUM(order_value), 2) FROM orders "
            "WHERE status = 'completed' AND is_return = 0",
        )
    )


def test_revenue_trend_periods(client):
    body = client.get("/api/overview/revenue-trend?granularity=month").json()
    assert body["success"] is True
    points = body["data"]["points"]
    assert len(points) >= 12
    assert all("revenue" in point and "orders" in point for point in points)
    assert points == sorted(points, key=lambda point: point["period"])


def test_city_performance_shares_sum_to_100(client):
    body = client.get("/api/overview/city-performance").json()
    cities = body["data"]["cities"]
    assert len(cities) == 10
    share = sum(city["share_of_revenue_pct"] for city in cities)
    assert abs(share - 100) < 0.5
    assert all(city["gross_margin_pct"] is not None for city in cities)


def test_category_performance_matches_item_revenue(client, sqlite_db):
    body = client.get("/api/overview/category-performance").json()
    categories = body["data"]["categories"]
    total = round(sum(category["revenue"] for category in categories), 2)
    expected = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(SUM(oi.line_value), 2) FROM order_item oi "
            "JOIN orders o ON o.order_id = oi.order_id "
            "WHERE o.status = 'completed' AND o.is_return = 0",
        )
    )
    assert total == expected
    assert len(categories) == 11


def test_growth_and_retention_always_have_a_comparable_window(client):
    data = client.get("/api/overview/kpis").json()["data"]
    kpis = {item["id"]: item for item in data["kpis"]}
    comparison = data["comparison"]

    assert comparison["basis"] in {"previous_equal_window", "window_halves"}
    assert comparison["previous_revenue"] > 0
    assert kpis["revenue_growth"]["available"] is True
    assert kpis["retention_rate"]["available"] is True
