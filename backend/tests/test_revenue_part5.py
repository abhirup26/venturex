"""Part 5 advanced revenue analytics: weekly, growth, time intelligence and export."""

from datetime import date, timedelta

from tests.conftest import scalar


def _completed_revenue(sqlite_db, where: str = "", params: tuple = ()) -> float:
    return float(
        scalar(
            sqlite_db,
            "SELECT ROUND(COALESCE(SUM(order_value), 0), 2) FROM orders "
            "WHERE status = 'completed' AND is_return = 0 " + where,
            params,
        )
    )


def test_summary_extended_kpis_match_sql(client, sqlite_db):
    data = client.get("/api/revenue/summary").json()["data"]

    customers = int(
        scalar(
            sqlite_db,
            "SELECT COUNT(DISTINCT customer_id) FROM orders "
            "WHERE status = 'completed' AND is_return = 0",
        )
    )
    cities = int(
        scalar(
            sqlite_db,
            "SELECT COUNT(DISTINCT city_id) FROM orders "
            "WHERE status = 'completed' AND is_return = 0",
        )
    )
    month, month_revenue = sqlite_db.execute(
        "SELECT substr(order_date, 1, 7) AS month, ROUND(SUM(order_value), 2) "
        "FROM orders WHERE status = 'completed' AND is_return = 0 "
        "GROUP BY month ORDER BY SUM(order_value) DESC LIMIT 1"
    ).fetchone()

    assert data["unique_customers"] == customers
    assert data["active_cities"] == cities
    assert data["revenue_per_customer"] == round(data["total_revenue"] / customers, 2)
    assert data["revenue_per_city"] == round(data["total_revenue"] / cities, 2)
    assert data["highest_revenue_month"] == {
        "month": month,
        "revenue": float(month_revenue),
    }
    assert data["highest_revenue_category"]["category"] == "North Indian"

    category_revenue = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(SUM(oi.line_value), 2) FROM order_item oi "
            "JOIN orders o ON o.order_id = oi.order_id "
            "JOIN product p ON p.product_id = oi.product_id "
            "WHERE o.status = 'completed' AND o.is_return = 0 "
            "GROUP BY p.category ORDER BY SUM(oi.line_value) DESC LIMIT 1",
        )
    )
    assert data["highest_revenue_category"]["revenue"] == category_revenue


def test_revenue_basis_distinguishes_discounts_and_returns(client, sqlite_db):
    basis = client.get("/api/revenue/summary").json()["data"]["revenue_basis"]

    expected_returns = int(
        scalar(
            sqlite_db,
            "SELECT COUNT(*) FROM orders WHERE is_return = 1",
        )
    )
    expected_return_value = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(COALESCE(SUM(order_value), 0), 2) FROM orders WHERE is_return = 1",
        )
    )
    assert basis["excluded_returns"]["orders"] == expected_returns
    assert basis["excluded_returns"]["order_value"] == expected_return_value
    assert basis["net_revenue"] + basis["discounts"] == basis["gross_sales"]


def test_weekly_totals_reconcile_and_are_monday_start(client, sqlite_db):
    summary = client.get("/api/revenue/summary").json()["data"]
    data = client.get("/api/revenue/weekly").json()["data"]

    assert len(data["weeks"]) == 53
    assert data["totals"]["revenue"] == summary["total_revenue"]
    assert data["totals"]["orders"] == summary["total_orders"]

    # The seed spans the 12 months up to "today", so derive the expected first
    # Monday from the data instead of hardcoding a calendar date.
    first_order = date.fromisoformat(
        str(scalar(sqlite_db, "SELECT MIN(substr(order_date, 1, 10)) FROM orders"))
    )
    expected_first_monday = first_order - timedelta(days=first_order.weekday())
    assert data["weeks"][0]["week_start"] == expected_first_monday.isoformat()
    assert all(
        date.fromisoformat(week["week_start"]).weekday() == 0
        for week in data["weeks"]
    )
    assert data["weeks"][0]["partial_week"] is True
    assert data["strongest_week"]["revenue"] == max(
        week["revenue"] for week in data["weeks"]
    )


def test_growth_mom_and_yoy_are_null_when_comparison_missing(client, sqlite_db):
    data = client.get("/api/revenue/growth").json()["data"]
    first = data["months"][0]
    assert first["month"] == "2025-12"
    assert first["previous_month_revenue"] is None
    assert first["mom_growth_pct"] is None
    assert first["yoy_growth_pct"] is None

    november = next(month for month in data["months"] if month["month"] == "2026-11")
    expected_previous = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(COALESCE(SUM(order_value), 0), 2) FROM orders "
            "WHERE status = 'completed' AND is_return = 0 "
            "AND substr(order_date, 1, 7) = '2026-10'",
        )
    )
    expected_growth = round(
        (november["revenue"] - expected_previous) / expected_previous * 100, 2
    )
    assert november["previous_month_revenue"] == expected_previous
    assert november["mom_growth_pct"] == expected_growth
    assert november["partial_month"] is False

    december = data["months"][-1]
    assert december["partial_month"] is True


def test_growth_summary_zero_base_is_unavailable(client):
    data = client.get(
        "/api/revenue/growth?start_date=2030-01-01&end_date=2030-01-31"
    ).json()["data"]
    assert data["summary"]["current"]["revenue"] == 0.0
    assert data["summary"]["previous_period"]["growth_pct"] is None
    assert data["summary"]["previous_year"]["growth_pct"] is None
    assert data["months"][0]["mom_growth_pct"] is None


def test_city_growth_uses_previous_equal_length_window(client, sqlite_db):
    params = "start_date=2026-06-01&end_date=2026-08-31"
    data = client.get(f"/api/revenue/by-city?{params}").json()["data"]
    city = next(row for row in data["cities"] if row["city_id"] == 1)

    current = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(COALESCE(SUM(order_value), 0), 2) FROM orders "
            "WHERE status = 'completed' AND is_return = 0 AND city_id = 1 "
            "AND date(order_date) BETWEEN '2026-06-01' AND '2026-08-31'",
        )
    )
    previous = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(COALESCE(SUM(order_value), 0), 2) FROM orders "
            "WHERE status = 'completed' AND is_return = 0 AND city_id = 1 "
            "AND date(order_date) BETWEEN '2026-03-01' AND '2026-05-31'",
        )
    )
    assert city["revenue"] == current
    assert city["previous_revenue"] == previous
    assert city["revenue_growth_pct"] == round(
        (current - previous) / previous * 100, 2
    )
    assert data["previous_period"] == {"start": "2026-03-01", "end": "2026-05-31"}
    assert data["highlights"]["fastest_growing_city"] is not None
    assert data["cities"][0]["rank"] == 1

    default_city = client.get("/api/revenue/by-city").json()["data"]["cities"][0]
    assert default_city["revenue_growth_pct"] is None


def test_category_metrics_and_monthly_trend(client, sqlite_db):
    data = client.get("/api/revenue/by-category").json()["data"]
    first = data["categories"][0]
    assert first["avg_selling_value"] == round(first["revenue"] / first["units"], 2)
    assert data["totals"]["revenue"] == sum(
        row["revenue"] for row in data["categories"]
    )
    assert first["share_change_pct_points"] is None  # no prior period revenue

    trend = client.get("/api/revenue/by-category/trend").json()["data"]
    assert len(trend["months"]) == 13
    assert len(trend["categories"]) == 11
    assert all(len(row["months"]) == 13 for row in trend["categories"])

    for month in trend["months"]:
        expected = float(
            scalar(
                sqlite_db,
                "SELECT ROUND(COALESCE(SUM(oi.line_value), 0), 2) FROM order_item oi "
                "JOIN orders o ON o.order_id = oi.order_id "
                "JOIN product p ON p.product_id = oi.product_id "
                "WHERE o.status = 'completed' AND o.is_return = 0 "
                "AND substr(o.order_date, 1, 7) = ?",
                (month,),
            )
        )
        actual = round(
            sum(
                next(point["revenue"] for point in row["months"] if point["month"] == month)
                for row in trend["categories"]
            ),
            2,
        )
        assert actual == expected


def test_weekday_totals_reconcile(client):
    summary = client.get("/api/revenue/summary").json()["data"]
    data = client.get("/api/revenue/by-weekday").json()["data"]

    assert len(data["weekdays"]) == 7
    assert [row["weekday"] for row in data["weekdays"]] == [
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    ]
    assert round(sum(row["revenue"] for row in data["weekdays"]), 2) == summary[
        "total_revenue"
    ]
    assert data["best_weekday"]["revenue"] == max(
        row["revenue"] for row in data["weekdays"]
    )
    weekend = data["weekend_vs_weekday"]
    assert weekend["weekend"]["revenue"] + weekend["weekday"]["revenue"] == summary[
        "total_revenue"
    ]
    assert weekend["difference_pct"] == round(
        (weekend["weekend"]["avg_revenue_per_day"]
         - weekend["weekday"]["avg_revenue_per_day"])
        / weekend["weekday"]["avg_revenue_per_day"]
        * 100,
        2,
    )


def test_hourly_totals_reconcile_and_peak(client):
    summary = client.get("/api/revenue/summary").json()["data"]
    data = client.get("/api/revenue/by-hour").json()["data"]

    assert len(data["hours"]) == 24
    assert data["hour_coverage_pct"] == 100.0
    assert round(sum(row["revenue"] for row in data["hours"]), 2) == summary[
        "total_revenue"
    ]
    assert data["peak_hour"]["revenue"] == max(row["revenue"] for row in data["hours"])
    assert round(sum(band["revenue"] for band in data["time_bands"]), 2) == summary[
        "total_revenue"
    ]


def test_insights_are_derived_and_complete(client):
    body = client.get("/api/revenue/insights").json()["data"]
    assert len(body["insights"]) >= 4
    for insight in body["insights"]:
        assert insight["observation"]
        assert insight["metric"]["label"]
        assert insight["metric"]["value"] is not None
        assert insight["interpretation"]
        assert insight["action"]

    missing_prior = next(
        insight for insight in body["insights"] if insight["id"] == "city_concentration"
    )
    assert "13.1" in missing_prior["observation"] or "13.10" in missing_prior["observation"]

    params = "start_date=2026-06-01&end_date=2026-08-31"
    with_prior = client.get(f"/api/revenue/insights?{params}").json()["data"]["insights"]
    assert any(insight["id"] == "revenue_vs_orders" for insight in with_prior)


def test_export_csv_contains_sections_and_matches_summary(client):
    summary = client.get("/api/revenue/summary").json()["data"]
    response = client.get("/api/revenue/export")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment; filename=" in response.headers["content-disposition"]
    text = response.text
    assert "VentureX Revenue Analytics Report" in text
    assert "Total revenue (net),{}".format(summary["total_revenue"]) in text
    assert "Month,Revenue,Orders,Average order value" in text
    assert "City,Revenue,Orders,Average order value" in text
    assert "Category,Item revenue,Units,Orders" in text
    assert "Monday" in text
    # The seed is date-relative, so take the peak month from the API and check
    # it appears in the monthly section and once as the highest-month KPI.
    months = client.get("/api/revenue/monthly").json()["data"]["months"]
    peak = max(months, key=lambda month: month["revenue"])
    assert text.count(
        "Highest revenue month,{},{}\r\n".format(peak["period"], peak["revenue"])
    ) == 1
    assert text.count(
        "{},{},{},".format(peak["period"], peak["revenue"], peak["orders"])
    ) == 1


def test_new_endpoints_respect_city_and_category_filters(client, sqlite_db):
    params = "city_id=1&category=Burgers"
    weekly = client.get(f"/api/revenue/weekly?{params}").json()["data"]
    weekday = client.get(f"/api/revenue/by-weekday?{params}").json()["data"]
    hourly = client.get(f"/api/revenue/by-hour?{params}").json()["data"]

    expected = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(COALESCE(SUM(o.order_value), 0), 2) FROM orders o "
            "WHERE o.status = 'completed' AND o.is_return = 0 AND o.city_id = 1 "
            "AND o.order_id IN ("
            "  SELECT oi.order_id FROM order_item oi JOIN product p ON p.product_id = oi.product_id "
            "  WHERE p.category = 'Burgers')",
        )
    )
    assert weekly["totals"]["revenue"] == expected
    assert round(sum(row["revenue"] for row in weekday["weekdays"]), 2) == expected
    assert round(sum(row["revenue"] for row in hourly["hours"]), 2) == expected


def test_empty_period_returns_zero_series_and_export(client):
    params = "start_date=2030-01-01&end_date=2030-01-31"
    weekly = client.get(f"/api/revenue/weekly?{params}").json()["data"]
    assert weekly["totals"]["revenue"] == 0.0
    assert weekly["strongest_week"] is None

    weekday = client.get(f"/api/revenue/by-weekday?{params}").json()["data"]
    assert weekday["best_weekday"] is None
    assert all(row["revenue"] == 0.0 for row in weekday["weekdays"])

    hourly = client.get(f"/api/revenue/by-hour?{params}").json()["data"]
    assert hourly["peak_hour"] is None
    assert hourly["timestamps_available"] is False

    trend = client.get(f"/api/revenue/by-category/trend?{params}").json()["data"]
    assert trend["months"] == ["2030-01"]
    assert trend["categories"] == []

    export = client.get(f"/api/revenue/export?{params}")
    assert export.status_code == 200
    assert "Total revenue (net),0.0" in export.text
