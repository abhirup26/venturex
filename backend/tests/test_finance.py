"""Finance summary, profitability and the operating-expense coverage rule."""

from tests.conftest import scalar


def test_finance_summary_calculations(client, sqlite_db):
    data = client.get("/api/finance/summary").json()["data"]

    revenue = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(COALESCE(SUM(order_value), 0), 2) FROM orders "
            "WHERE status = 'completed' AND is_return = 0",
        )
    )
    cogs = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(COALESCE(SUM(oi.line_cost), 0), 2) FROM order_item oi "
            "JOIN orders o ON o.order_id = oi.order_id "
            "WHERE o.status = 'completed' AND o.is_return = 0",
        )
    )
    delivery = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(COALESCE(SUM(d.delivery_cost), 0), 2) FROM delivery d "
            "JOIN orders o ON o.order_id = d.order_id "
            "WHERE o.status = 'completed' AND o.is_return = 0",
        )
    )

    assert data["revenue"] == revenue
    assert data["cogs"] == cogs
    assert data["gross_profit"] == round(revenue - cogs, 2)
    assert data["gross_margin_pct"] == round((revenue - cogs) / revenue * 100, 2)
    assert data["delivery_cost"] == delivery
    assert data["contribution_profit"] == round(revenue - cogs - delivery, 2)


def test_default_window_reports_null_expenses_not_zero(client):
    """Expenses cover 2024; orders cover 2025-12 to 2026-12. No overlap => null."""
    data = client.get("/api/finance/summary").json()["data"]

    assert data["expense_data_status"] == "unavailable"
    assert data["expense_coverage_pct"] == 0.0
    assert data["operating_expenses"] is None
    assert data["fixed_expenses"] is None
    assert data["variable_expenses"] is None
    assert data["net_profit"] is None
    assert data["net_margin_pct"] is None
    assert data["net_profit_available"] is False
    assert data["expenses_by_category"] == []
    assert any("No operating-expense records overlap" in warning for warning in data["warnings"])


def test_expense_coverage_dates_are_exposed(client):
    coverage = client.get("/api/finance/summary").json()["data"]["expense_coverage"]
    assert coverage["expenses_available_from"] == "2024-01-28"
    assert coverage["expenses_available_to"] == "2024-12-28"
    assert coverage["overlap_start"] is None
    assert coverage["covered_days"] == 0


def test_expense_covered_window_computes_net_profit(client, sqlite_db):
    params = "start_date=2024-01-28&end_date=2024-12-28"
    data = client.get(f"/api/finance/summary?{params}").json()["data"]

    expected = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(COALESCE(SUM(amount), 0), 2) FROM expense "
            "WHERE date(expense_date) BETWEEN '2024-01-28' AND '2024-12-28'",
        )
    )
    assert data["expense_data_status"] == "complete"
    assert data["operating_expenses"] == expected
    assert data["revenue"] == 0.0
    assert data["gross_profit"] == 0.0
    assert data["gross_margin_pct"] is None
    assert data["net_profit"] == round(-expected, 2)
    assert data["warnings"] == []


def test_partially_covered_window_is_flagged(client, sqlite_db):
    params = "start_date=2024-06-01&end_date=2026-06-30"
    data = client.get(f"/api/finance/summary?{params}").json()["data"]

    expected = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(COALESCE(SUM(amount), 0), 2) FROM expense "
            "WHERE date(expense_date) BETWEEN '2024-06-01' AND '2024-12-28'",
        )
    )
    assert data["expense_data_status"] == "partial"
    assert 0 < data["expense_coverage_pct"] < 100
    assert data["operating_expenses"] == expected
    assert data["net_profit"] == round(data["gross_profit"] - expected, 2)
    assert any("cover only" in warning for warning in data["warnings"])


def test_monthly_expenses_without_coverage_are_null(client):
    data = client.get("/api/finance/monthly-expenses").json()["data"]
    assert data["expense_data_status"] == "unavailable"
    assert data["total_expenses"] is None
    assert data["months"] == []
    assert data["warnings"]


def test_monthly_expenses_match_sql(client, sqlite_db):
    data = client.get(
        "/api/finance/monthly-expenses?start_date=2024-01-28&end_date=2024-12-28"
    ).json()["data"]
    assert data["expense_data_status"] == "complete"
    assert len(data["months"]) == 12
    expected = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(COALESCE(SUM(amount), 0), 2) FROM expense "
            "WHERE date(expense_date) BETWEEN '2024-01-28' AND '2024-12-28'",
        )
    )
    assert data["total_expenses"] == expected
    for month in data["months"]:
        assert month["total"] == round(month["fixed"] + month["variable"], 2)


def test_profitability_default_window_has_null_net(client):
    data = client.get("/api/finance/profitability").json()["data"]
    summary = client.get("/api/finance/summary").json()["data"]

    assert data["expense_data_status"] == "unavailable"
    assert data["totals"]["revenue"] == summary["revenue"]
    assert data["totals"]["net_profit"] is None
    assert data["totals"]["months_with_expense_data"] == 0
    for month in data["months"]:
        assert month["expense_data_available"] is False
        assert month["operating_expenses"] is None
        assert month["net_profit"] is None
        assert month["gross_profit"] == round(month["revenue"] - month["cogs"], 2)


def test_profitability_with_coverage_matches_summary(client):
    params = "start_date=2024-01-28&end_date=2024-12-28"
    data = client.get(f"/api/finance/profitability?{params}").json()["data"]
    summary = client.get(f"/api/finance/summary?{params}").json()["data"]

    assert data["expense_data_status"] == "complete"
    assert data["totals"]["operating_expenses"] == summary["operating_expenses"]
    assert data["totals"]["net_profit"] == summary["net_profit"]
    assert data["totals"]["months_with_expense_data"] == 12
    for month in data["months"]:
        assert month["net_profit"] == round(
            month["gross_profit"] - month["operating_expenses"], 2
        )
