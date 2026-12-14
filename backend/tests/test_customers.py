"""Customer metrics: activity, repeat purchase, segments and retention."""

from tests.conftest import scalar


def test_customer_summary_matches_sql(client, sqlite_db):
    data = client.get("/api/customers/summary").json()["data"]

    total = int(scalar(sqlite_db, "SELECT COUNT(*) FROM customer"))
    active = int(
        scalar(
            sqlite_db,
            "SELECT COUNT(DISTINCT customer_id) FROM orders "
            "WHERE status = 'completed' AND is_return = 0",
        )
    )
    repeat = int(
        scalar(
            sqlite_db,
            "SELECT COUNT(*) FROM (SELECT customer_id FROM orders "
            "WHERE status = 'completed' AND is_return = 0 "
            "GROUP BY customer_id HAVING COUNT(*) > 1)",
        )
    )

    assert data["total_customers"] == total
    assert data["active_customers"] == active
    assert data["repeat_customers"] == repeat
    assert data["repeat_purchase_rate_pct"] == round(repeat / active * 100, 2)


def test_customer_summary_respects_city_filter(client, sqlite_db):
    data = client.get("/api/customers/summary?city_id=2").json()["data"]
    expected = int(scalar(sqlite_db, "SELECT COUNT(*) FROM customer WHERE city_id = 2"))
    assert data["total_customers"] == expected


def test_customer_list_pagination_and_activity(client):
    body = client.get("/api/customers?page=1&limit=5").json()["data"]
    assert len(body["customers"]) == 5
    assert body["pagination"]["total"] == 500
    assert body["pagination"]["pages"] == 100
    revenues = [customer["revenue"] for customer in body["customers"]]
    assert revenues == sorted(revenues, reverse=True)


def test_customer_search(client):
    body = client.get("/api/customers?q=cust-0001").json()["data"]
    assert body["pagination"]["total"] >= 1
    assert all("cust-0001" in customer["email"] for customer in body["customers"])


def test_segments_cover_all_customers(client, sqlite_db):
    data = client.get("/api/customers/segments").json()["data"]
    segments = data["segments"]
    assert len(segments) == 6
    assert sum(segment["customers"] for segment in segments) == int(
        scalar(sqlite_db, "SELECT COUNT(*) FROM customer")
    )
    share = sum(segment["share_of_revenue_pct"] or 0 for segment in segments)
    assert abs(share - 100) < 1


def test_top_customers_sorted_by_revenue(client):
    data = client.get("/api/customers/top?limit=5").json()["data"]
    customers = data["top_customers"]
    assert len(customers) == 5
    revenues = [customer["revenue"] for customer in customers]
    assert revenues == sorted(revenues, reverse=True)
    assert all(customer["orders"] >= 1 for customer in customers)


def test_retention_monthly_values_match_sql(client, sqlite_db):
    data = client.get(
        "/api/customers/retention?start_date=2026-01-01&end_date=2026-03-31"
    ).json()["data"]
    monthly = {row["month"]: row for row in data["monthly"]}
    assert "2026-01" in monthly

    active_jan = int(
        scalar(
            sqlite_db,
            "SELECT COUNT(DISTINCT customer_id) FROM orders "
            "WHERE status = 'completed' AND is_return = 0 "
            "AND strftime('%Y-%m', date(order_date)) = '2026-01'",
        )
    )
    retained = int(
        scalar(
            sqlite_db,
            "SELECT COUNT(*) FROM ("
            "  SELECT customer_id FROM orders WHERE status = 'completed' AND is_return = 0 "
            "  AND strftime('%Y-%m', date(order_date)) = '2026-01' "
            "  INTERSECT "
            "  SELECT customer_id FROM orders WHERE status = 'completed' AND is_return = 0 "
            "  AND strftime('%Y-%m', date(order_date)) = '2026-02'"
            ")",
        )
    )
    assert monthly["2026-01"]["active_customers"] == active_jan
    assert monthly["2026-01"]["retained_next_month"] == retained
    assert data["current_active_customers"] > 0


def test_retention_falls_back_to_window_halves(client):
    data = client.get("/api/customers/retention").json()["data"]
    assert data["basis"] == "window_halves"
    assert data["retention_rate_pct"] is not None
    assert data["previous_active_customers"] > 0


def test_summary_reports_the_retention_basis_and_its_definition(client):
    data = client.get("/api/customers/summary").json()["data"]
    basis = data["retention_basis"]
    assert basis in {"previous_equal_window", "window_halves"}
    assert data["retention_rate_pct"] is not None

    definition = data["definitions"]["retention_rate_pct"]
    if basis == "window_halves":
        assert "halves" in definition
        assert data["retention_note"].startswith("Customers active in the first half")
    else:
        assert "previous window" in definition
