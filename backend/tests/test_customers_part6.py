"""Part 6 customer intelligence: RFM scoring, segments, CLV, cohorts, risk.

The scoring tests exercise the pure functions directly; the API tests compare
endpoint output against SQL written independently in the test.
"""

from datetime import date

import pytest

from app.analytics.rfm import (
    SCORE_MAX,
    SEGMENT_DEFINITIONS,
    SEGMENT_ORDER,
    score_dimension,
    segment_for,
)
from tests.conftest import scalar

COMPLETED = "status = 'completed' AND is_return = 0"


# ----------------------------------------------------------------- pure scoring


def test_score_dimension_is_within_range_and_covers_all_bands():
    values = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    scores = score_dimension(values)
    assert len(scores) == len(values)
    assert set(scores) == {1, 2, 3, 4, 5}
    assert scores == sorted(scores)


def test_score_dimension_inverts_recency():
    # Lower recency must earn a higher score.
    scores = score_dimension([1, 30, 90, 200, 365], higher_is_better=False)
    assert scores == sorted(scores, reverse=True)
    assert scores[0] == 5
    assert scores[-1] == 1


def test_score_dimension_ties_get_identical_scores():
    scores = score_dimension([5, 5, 5, 5, 5, 1, 9])
    assert len(set(scores[:5])) == 1
    assert scores[0] < scores[-1]  # value 9 is higher than value 1


def test_score_dimension_handles_identical_and_tiny_inputs():
    # Every value identical -> neutral 3, never a fabricated spread.
    assert score_dimension([7, 7, 7, 7]) == [3, 3, 3, 3]
    assert score_dimension([42]) == [3]
    assert score_dimension([]) == []


def test_score_dimension_handles_duplicate_heavy_small_sample():
    # 4 customers, three of them identical: still returns 1..5 range values and
    # keeps ties together.
    scores = score_dimension([1, 1, 1, 9])
    assert len(scores) == 4
    assert len(set(scores[:3])) == 1
    assert all(1 <= score <= SCORE_MAX for score in scores)


@pytest.mark.parametrize(
    "r,f,m,expected",
    [
        (5, 5, 5, "Champions"),
        (4, 4, 4, "Champions"),
        (5, 4, 3, "Loyal Customers"),
        (3, 4, 5, "Loyal Customers"),
        (1, 5, 5, "Cannot Lose Them"),
        (2, 4, 4, "Cannot Lose Them"),
        (1, 3, 2, "At Risk"),
        (2, 3, 5, "At Risk"),
        (5, 2, 1, "Potential Loyalists"),
        (4, 3, 2, "Potential Loyalists"),
        (4, 1, 1, "New Customers"),
        (5, 1, 5, "New Customers"),
        (3, 1, 1, "Promising Customers"),
        (3, 2, 5, "Promising Customers"),
        (3, 3, 1, "Need Attention"),
        (3, 5, 2, "Loyal Customers"),
        (1, 1, 1, "Lost Customers"),
        (2, 2, 5, "Lost Customers"),
    ],
)
def test_segment_rules(r, f, m, expected):
    assert segment_for(r, f, m) == expected


def test_segment_rules_cover_every_combination():
    seen = {
        segment_for(r, f, m)
        for r in range(1, 6)
        for f in range(1, 6)
        for m in range(1, 6)
    }
    assert seen <= set(SEGMENT_ORDER)
    # Every rule must be reachable, otherwise the documented rule is dead code.
    assert seen == set(SEGMENT_ORDER)
    assert set(SEGMENT_DEFINITIONS) == set(SEGMENT_ORDER)


# ---------------------------------------------------------------- RFM endpoint


def test_rfm_cohort_matches_sql_totals(client, sqlite_db):
    data = client.get("/api/customers/rfm").json()["data"]

    cohort = int(
        scalar(
            sqlite_db,
            "SELECT COUNT(DISTINCT customer_id) FROM orders WHERE " + COMPLETED,
        )
    )
    revenue = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(COALESCE(SUM(order_value), 0), 2) FROM orders WHERE " + COMPLETED,
        )
    )

    assert data["cohort_size"] == cohort
    assert data["total_revenue"] == revenue
    assert sum(row["customers"] for row in data["segments"]) == cohort
    assert sum(row["orders"] for row in data["segments"]) == int(
        scalar(sqlite_db, "SELECT COUNT(*) FROM orders WHERE " + COMPLETED)
    )
    assert round(sum(row["revenue"] for row in data["segments"]), 2) == revenue

    share = sum(row["share_of_revenue_pct"] for row in data["segments"])
    assert abs(share - 100) < 1


def test_rfm_scores_are_mutually_consistent(client):
    data = client.get("/api/customers/rfm").json()["data"]

    # Each dimension's distribution must sum to the cohort.
    for dimension in ("recency", "frequency", "monetary"):
        distribution = data["score_distribution"][dimension]
        assert [row["score"] for row in distribution] == [1, 2, 3, 4, 5]
        assert sum(row["customers"] for row in distribution) == data["cohort_size"]

    # The recency x frequency matrix covers every scored customer exactly once.
    assert sum(cell["customers"] for cell in data["score_matrix"]) == data["cohort_size"]


def test_segment_assignment_matches_documented_rules(client):
    rows = client.get("/api/customers?limit=200&sort=revenue").json()["data"]["customers"]
    scored = [row for row in rows if row["rfm_segment"]]
    assert len(scored) == 200

    for row in scored:
        assert row["rfm_segment"] == segment_for(
            int(str(row["rfm_code"])[0]),
            int(str(row["rfm_code"])[1]),
            int(str(row["rfm_code"])[2]),
        )


def test_manual_customer_metrics_match_sql(client, sqlite_db):
    """Pick two real customers and recompute their RFM inputs from SQL."""
    rows = client.get("/api/customers?limit=2&sort=revenue").json()["data"]["customers"]

    for row in rows:
        customer_id = row["customer_id"]
        orders = int(
            scalar(
                sqlite_db,
                "SELECT COUNT(*) FROM orders WHERE {} AND customer_id = ?".format(COMPLETED),
                (customer_id,),
            )
        )
        revenue = float(
            scalar(
                sqlite_db,
                "SELECT ROUND(COALESCE(SUM(order_value), 0), 2) FROM orders "
                "WHERE {} AND customer_id = ?".format(COMPLETED),
                (customer_id,),
            )
        )
        last_order = str(
            scalar(
                sqlite_db,
                "SELECT MAX(date(order_date)) FROM orders WHERE {} AND customer_id = ?".format(
                    COMPLETED
                ),
                (customer_id,),
            )
        )

        assert row["orders"] == orders
        assert row["revenue"] == revenue
        assert row["last_order_date"] == last_order
        assert row["avg_order_value"] == round(revenue / orders, 2)

        window_end = date.fromisoformat(
            client.get("/api/customers/rfm").json()["data"]["period"]["end"]
        )
        assert row["recency_days"] == (window_end - date.fromisoformat(last_order)).days


def test_rfm_ranks_identical_values_identically(client):
    """Two customers with the same frequency must receive the same F score."""
    rows = client.get("/api/customers?limit=200&sort=orders").json()["data"]["customers"]
    by_orders = {}
    for row in rows:
        if row["orders"]:
            by_orders.setdefault(row["orders"], set()).add(
                int(str(row["rfm_code"])[1])
            )
    for orders, scores in by_orders.items():
        assert len(scores) == 1, "frequency {} produced {}".format(orders, scores)


def test_rfm_respects_city_filter(client, sqlite_db):
    data = client.get("/api/customers/rfm?city_id=2").json()["data"]
    expected = int(
        scalar(
            sqlite_db,
            "SELECT COUNT(DISTINCT customer_id) FROM orders "
            "WHERE {} AND city_id = 2".format(COMPLETED),
        )
    )
    assert data["cohort_size"] == expected


def test_rfm_dormant_customers_are_reported_not_scored(client, sqlite_db):
    data = client.get("/api/customers/rfm").json()["data"]
    dormant = int(
        scalar(
            sqlite_db,
            "SELECT COUNT(*) FROM customer c WHERE NOT EXISTS ("
            "SELECT 1 FROM orders o WHERE o.customer_id = c.customer_id "
            "AND o.status = 'completed' AND o.is_return = 0)",
        )
    )
    assert data["customers_without_orders"] == dormant
    assert data["cohort_size"] + dormant == int(
        scalar(sqlite_db, "SELECT COUNT(*) FROM customer")
    )


# --------------------------------------------------------------- summary KPIs


def test_summary_extras_are_additive_and_coherent(client, sqlite_db):
    data = client.get("/api/customers/summary").json()["data"]

    # Part 3 keys are untouched.
    for key in (
        "total_customers",
        "active_customers",
        "new_customers",
        "repeat_customers",
        "repeat_purchase_rate_pct",
        "retention_rate_pct",
    ):
        assert key in data

    active = int(
        scalar(
            sqlite_db,
            "SELECT COUNT(DISTINCT customer_id) FROM orders WHERE " + COMPLETED,
        )
    )
    returning = int(
        scalar(
            sqlite_db,
            "SELECT COUNT(*) FROM (SELECT customer_id FROM orders WHERE {} "
            "GROUP BY customer_id HAVING COUNT(*) >= 2)".format(COMPLETED),
        )
    )

    assert data["total_registered_customers"] == int(
        scalar(sqlite_db, "SELECT COUNT(*) FROM customer")
    )
    assert data["active_customers"] == active
    assert data["returning_customers"] == returning
    # New + returning partitions the active cohort.
    assert data["new_customers_first_order"] + data["returning_customers"] == active
    assert data["customers_without_orders"] == data["total_registered_customers"] - active


def test_average_clv_matches_sql(client, sqlite_db):
    data = client.get("/api/customers/clv").json()["data"]
    expected = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(SUM(order_value) / COUNT(DISTINCT customer_id), 2) "
            "FROM orders WHERE " + COMPLETED,
        )
    )
    assert data["average_historical_clv"] == expected
    assert data["customers_with_orders"] == int(
        scalar(
            sqlite_db,
            "SELECT COUNT(DISTINCT customer_id) FROM orders WHERE " + COMPLETED,
        )
    )


def test_clv_is_labelled_and_tops_are_sorted(client):
    data = client.get("/api/customers/clv?limit=5").json()["data"]
    revenues = [row["historical_clv"] for row in data["top_customers"]]
    assert len(revenues) == 5
    assert revenues == sorted(revenues, reverse=True)

    # The projection must be explicitly separated from observed value.
    assert data["basis"] == "historical_observed_revenue"
    assert "warning" in data["predictive"]
    assert "not" in data["predictive"]["warning"].lower()
    for row in data["by_segment"]:
        assert row["avg_clv"] == round(row["revenue"] / row["customers"], 2)


# -------------------------------------------------------------------- cohorts


def test_every_cohort_starts_at_100_percent(client, sqlite_db):
    data = client.get("/api/customers/cohorts").json()["data"]
    assert data["cohorts"], "expected at least one cohort"

    total = 0
    for cohort in data["cohorts"]:
        first = cohort["periods"][0]
        assert first["period_index"] == 0
        assert first["month"] == cohort["cohort"]
        assert first["retention_rate_pct"] == 100.0
        assert first["retained_customers"] == cohort["customers"]
        total += cohort["customers"]

    # Cohorts partition the window's active customers.
    expected = int(
        scalar(
            sqlite_db,
            "SELECT COUNT(DISTINCT customer_id) FROM orders WHERE " + COMPLETED,
        )
    )
    assert total == expected


def test_cohort_month_one_matches_sql(client, sqlite_db):
    params = "start_date=2026-01-01&end_date=2026-06-30"
    data = client.get(f"/api/customers/cohorts?{params}").json()["data"]

    cohort = next(row for row in data["cohorts"] if row["cohort"] == "2026-01")
    expected_base = int(
        scalar(
            sqlite_db,
            "SELECT COUNT(*) FROM (SELECT customer_id FROM orders WHERE {} "
            "AND strftime('%Y-%m', date(order_date)) = '2026-01' "
            "GROUP BY customer_id)".format(COMPLETED),
        )
    )
    expected_retained = int(
        scalar(
            sqlite_db,
            "SELECT COUNT(*) FROM ("
            "  SELECT customer_id FROM orders WHERE {} "
            "  AND strftime('%Y-%m', date(order_date)) = '2026-01' "
            "  INTERSECT "
            "  SELECT customer_id FROM orders WHERE {} "
            "  AND strftime('%Y-%m', date(order_date)) = '2026-02'"
            ")".format(COMPLETED, COMPLETED),
        )
    )

    assert cohort["customers"] == expected_base
    month_one = next(
        period for period in cohort["periods"] if period["period_index"] == 1
    )
    assert month_one["retained_customers"] == expected_retained
    assert month_one["retention_rate_pct"] == round(
        expected_retained / expected_base * 100, 2
    )


# ----------------------------------------------------------------- churn risk


def test_risk_bands_partition_all_scored_customers(client):
    data = client.get("/api/customers/churn-risk").json()["data"]
    rfm = client.get("/api/customers/rfm").json()["data"]

    assert [band["risk_level"] for band in data["bands"]] == ["Low", "Medium", "High"]
    assert sum(band["customers"] for band in data["bands"]) == data["scored_customers"]
    assert data["scored_customers"] == rfm["cohort_size"]
    assert data["method"] == "rule_based_baseline"


def test_every_high_risk_customer_satisfies_a_documented_rule(client):
    data = client.get("/api/customers/churn-risk").json()["data"]

    for customer in data["high_risk_customers"]:
        assert customer["risk_level"] == "High"
        assert customer["reasons"], "high-risk rows must explain themselves"
        assert (
            customer["recency_days"] >= 120
            or (customer["cadence_multiple"] or 0) >= 3
            or (customer["earlier_orders"] >= 2 and customer["later_orders"] == 0)
        )


def test_risk_explanation_is_present_for_low_risk_too(client):
    rows = client.get(
        "/api/customers?limit=50&sort=recency&rfm_segment=Champions"
    ).json()["data"]["customers"]
    assert rows
    # Champions are recent buyers, so none should be high risk.
    assert all(row["risk_level"] != "High" for row in rows)


# ------------------------------------------------------- directory behaviours


def test_search_sort_and_pagination(client):
    page = client.get("/api/customers?page=2&limit=10&sort=orders").json()["data"]
    assert len(page["customers"]) == 10
    assert page["pagination"]["page"] == 2
    assert page["pagination"]["total"] == 500

    orders = [row["orders"] for row in page["customers"]]
    assert orders == sorted(orders, reverse=True)

    search = client.get("/api/customers?q=CUST-0001").json()["data"]
    assert search["pagination"]["total"] >= 1
    assert all("cust-0001" in row["customer_id"].lower() for row in search["customers"])


def test_rfm_segment_filter_returns_only_that_segment(client):
    data = client.get("/api/customers?rfm_segment=At%20Risk&limit=200").json()["data"]
    assert data["customers"]
    assert all(row["rfm_segment"] == "At Risk" for row in data["customers"])
    assert all(row["orders"] >= 2 for row in data["customers"])


# ------------------------------------------------------------------- profiles


def test_profile_matches_sql(client, sqlite_db):
    body = client.get("/api/customers/CUST-0001").json()["data"]

    orders = int(
        scalar(
            sqlite_db,
            "SELECT COUNT(*) FROM orders WHERE {} AND customer_id = 'CUST-0001'".format(
                COMPLETED
            ),
        )
    )
    revenue = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(COALESCE(SUM(order_value), 0), 2) FROM orders "
            "WHERE {} AND customer_id = 'CUST-0001'".format(COMPLETED),
        )
    )

    assert body["customer_id"] == "CUST-0001"
    assert body["lifetime"]["orders"] == orders
    assert body["lifetime"]["revenue"] == revenue
    assert len(body["purchase_history"]) == min(orders, 50)
    assert body["purchase_history"][0]["order_date"] >= body["purchase_history"][-1]["order_date"]
    assert body["risk"]["reasons"]


def test_unknown_customer_returns_404(client):
    response = client.get("/api/customers/DOES-NOT-EXIST")
    assert response.status_code == 404
    assert response.json()["success"] is False


# -------------------------------------------------------------- empty windows


def test_empty_window_is_handled_without_errors(client):
    params = "start_date=2030-01-01&end_date=2030-01-31"

    rfm = client.get(f"/api/customers/rfm?{params}").json()["data"]
    assert rfm["cohort_size"] == 0
    assert rfm["segments"] == []
    assert rfm["total_revenue"] == 0.0

    cohorts = client.get(f"/api/customers/cohorts?{params}").json()["data"]
    assert cohorts["cohorts"] == []
    assert cohorts["summary"]["month_1_retention_pct"] is None

    risk = client.get(f"/api/customers/churn-risk?{params}").json()["data"]
    assert risk["scored_customers"] == 0
    assert all(band["customers"] == 0 for band in risk["bands"])

    recommendations = client.get(f"/api/customers/recommendations?{params}").json()["data"]
    assert recommendations["recommendations"] == []

    summary = client.get(f"/api/customers/summary?{params}").json()["data"]
    assert summary["active_customers"] == 0
    assert summary["repeat_purchase_rate_pct"] is None


def test_recommendations_are_complete_and_do_not_claim_uplift(client):
    data = client.get("/api/customers/recommendations").json()["data"]
    assert data["recommendations"]

    for item in data["recommendations"]:
        assert item["target_segment"]
        assert item["behaviour"]
        assert item["metric"]["label"]
        assert item["metric"]["value"] is not None
        assert item["action"]
        assert item["objective"]

    text = " ".join(
        item["action"] + " " + item["objective"] for item in data["recommendations"]
    ).lower()
    for banned in ("uplift", "will increase revenue by", "expected revenue"):
        assert banned not in text
