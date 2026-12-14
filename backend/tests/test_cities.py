"""City directory, performance and comparison."""

from tests.conftest import scalar


def test_city_directory(client, sqlite_db):
    data = client.get("/api/cities").json()["data"]
    assert data["count"] == int(scalar(sqlite_db, "SELECT COUNT(*) FROM city"))
    assert all(city["population_estimate"] > 0 for city in data["cities"])


def test_city_performance_matches_sql(client, sqlite_db):
    data = client.get("/api/cities/performance").json()["data"]
    cities = data["cities"]
    assert len(cities) == 10

    for city in cities[:3]:
        expected_revenue = float(
            scalar(
                sqlite_db,
                "SELECT ROUND(COALESCE(SUM(order_value), 0), 2) FROM orders "
                "WHERE status = 'completed' AND is_return = 0 AND city_id = ?",
                (city["city_id"],),
            )
        )
        assert city["revenue"] == expected_revenue
        assert city["gross_profit"] == round(city["revenue"] - city["cogs"], 2)


def test_city_cancellation_rate(client, sqlite_db):
    data = client.get("/api/cities/performance").json()["data"]
    city = data["cities"][0]
    total = int(
        scalar(
            sqlite_db,
            "SELECT COUNT(*) FROM orders WHERE city_id = ?",
            (city["city_id"],),
        )
    )
    cancelled = int(
        scalar(
            sqlite_db,
            "SELECT COUNT(*) FROM orders WHERE city_id = ? AND status = 'cancelled'",
            (city["city_id"],),
        )
    )
    assert city["cancelled_orders"] == cancelled
    assert city["cancellation_rate_pct"] == round(cancelled / total * 100, 2)


def test_city_comparison_ranks(client):
    data = client.get("/api/cities/comparison").json()["data"]
    rankings = data["rankings"]
    assert len(rankings) == 10
    assert sorted(row["rank_revenue"] for row in rankings) == list(range(1, 11))
    # Growth has no comparable previous window in this dataset, so it is unranked.
    assert all(row["rank_growth"] is None for row in rankings)
    top = min(rankings, key=lambda row: row["rank_revenue"])
    assert top["revenue"] == max(row["revenue"] for row in rankings)


def test_city_filter_narrows_performance(client):
    data = client.get("/api/cities/performance?city_id=3").json()["data"]
    assert len(data["cities"]) == 1
    assert data["cities"][0]["city_id"] == 3
