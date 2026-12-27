"""Regression tests for the Phase 0 stabilisation fixes.

Covers the frontend/backend contract mismatches and the hidden rule failures:
market scoring POST, all 29 recommendation rules, recommendation statuses and
notes, report preview contract/sections, market import results, and finance
calculators with filters.
"""

import inspect

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


REPORT_TYPES = [
    "executive",
    "revenue",
    "customer",
    "product",
    "marketing",
    "financial",
    "market_expansion",
    "recommendations",
]


# --------------------------------------------------------------- market scoring


def test_market_calculate_scores_post_contract(client):
    weights = {
        "demand_potential": 20,
        "order_growth": 18,
        "revenue_potential": 15,
        "average_order_value": 12,
        "contribution_margin": 15,
        "competition_intensity": 10,
        "delivery_cost": 10,
    }
    response = client.post("/api/market/calculate-scores", json=weights)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total_weight"] == 100.0
    assert len(data["scored_cities"]) == 10
    assert all(row["opportunity_score"] is not None for row in data["scored_cities"])


def test_market_calculate_scores_rejects_bad_weights(client):
    response = client.post("/api/market/calculate-scores", json={"demand_potential": 50})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "weights_dont_sum_to_100"


def test_market_scoring_respects_city_and_date_filters(client):
    city_response = client.post("/api/market/calculate-scores?city_id=4", json={})
    assert city_response.status_code == 200
    cities = city_response.json()["data"]["scored_cities"]
    assert len(cities) == 1
    assert cities[0]["city_id"] == 4

    full = client.post("/api/market/calculate-scores", json={}).json()["data"]["scored_cities"]
    dated = client.post(
        "/api/market/calculate-scores",
        params={"start_date": "2026-01-01", "end_date": "2026-06-30"},
        json={},
    )
    assert dated.status_code == 200
    dated_cities = dated.json()["data"]["scored_cities"]
    full_revenue = sum(row["revenue"] or 0 for row in full)
    dated_revenue = sum(row["revenue"] or 0 for row in dated_cities)
    assert dated_revenue < full_revenue


def test_legacy_expansion_routes_return_real_data(client):
    for path in ("/api/expansion/cities", "/api/expansion/score", "/api/expansion/recommendations"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.json().get("demo") is False


# ----------------------------------------------------------- recommendation rules


def test_all_29_recommendation_rules_run_and_build(client):
    from app.database.session import SessionLocal
    from app.services import recommendation_service as rs
    from app.services.filters import Filters
    from app.services.scope import data_range

    assert len(rs.RULES) == 29
    with SessionLocal() as db:
        filters = Filters()
        effective = filters.with_dates(*data_range(db, filters))
        city_perf = rs._city_perf(db, effective)
        for name, rule_fn, category in rs.RULES:
            takes_city_perf = len(inspect.signature(rule_fn).parameters) >= 3
            matches = (
                rule_fn(db, effective, city_perf)
                if takes_city_perf
                else rule_fn(db, effective)
            )
            for raw in matches[:1]:
                raw["_rule_name"] = name
                raw["_category"] = category
                rec = rs._build_recommendation(db, raw, effective)
                assert rec["title"]
                assert rec["explanation"] is not None


def test_generate_returns_full_list_with_labels(client):
    response = client.post("/api/recommendations/generate")
    assert response.status_code == 200
    generated = response.json()["data"]["recommendations"]
    assert len(generated) > 6  # more than the 6 rules that worked before Phase 0

    listed = client.get("/api/recommendations?limit=500")
    assert listed.status_code == 200
    rows = listed.json()["data"]["recommendations"]
    assert rows
    assert all(row["confidence_label"] for row in rows)
    assert all(row["impact_label"] for row in rows)
    assert all(row["urgency_label"] for row in rows)
    assert all(row["rule_count"] for row in rows)


def test_recommendation_status_and_notes_round_trip(client):
    assert client.post("/api/recommendations/generate").status_code == 200
    rows = client.get("/api/recommendations?limit=500").json()["data"]["recommendations"]
    rid = rows[0]["id"]
    original = rows[0]["status"]

    try:
        for status in ("Not Started", "Accepted", "In Progress", "Completed"):
            r = client.patch(f"/api/recommendations/{rid}/status", json={"status": status})
            assert r.status_code == 200, r.text
            assert r.json()["data"]["recommendation"]["status"] == status

        bad = client.patch(f"/api/recommendations/{rid}/status", json={"status": "Bogus"})
        assert bad.status_code == 400

        empty_assign = client.patch(
            f"/api/recommendations/{rid}/assign", json={"owner": "   "}
        )
        assert empty_assign.status_code == 400

        assign = client.patch(
            f"/api/recommendations/{rid}/assign",
            json={"owner": "Asha", "target_date": "2026-07-01"},
        )
        assert assign.status_code == 200
        rec = assign.json()["data"]["recommendation"]
        assert rec["owner"] == "Asha"
        assert rec["target_completion_date"] == "2026-07-01"

        assert client.post(
            f"/api/recommendations/{rid}/notes", json={"author": "Asha", "note": " "}
        ).status_code == 400
        note_response = client.post(
            f"/api/recommendations/{rid}/notes",
            json={"author": "Asha", "note": "Phase 0 regression note"},
        )
        assert note_response.status_code == 200

        listed = next(
            row
            for row in client.get("/api/recommendations?limit=500").json()["data"]["recommendations"]
            if row["id"] == rid
        )
        assert "Phase 0 regression note" in {n["note"] for n in listed["notes"]}
        detail = client.get(f"/api/recommendations/{rid}").json()["data"]
        assert "Phase 0 regression note" in {n["note"] for n in detail["notes"]}
    finally:
        client.patch(f"/api/recommendations/{rid}/status", json={"status": original})


# --------------------------------------------------------------------- reports


@pytest.mark.parametrize("report_type", REPORT_TYPES)
def test_preview_works_for_every_report_type(client, report_type):
    response = client.post(
        "/api/reports/preview",
        params={"report_type": report_type, "format": "json"},
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["sections"]
    assert data["kpis"]
    if report_type != "financial":
        assert data["warnings"] == []


def test_executive_report_has_previously_missing_sections(client):
    response = client.post(
        "/api/reports/preview",
        params={"report_type": "executive", "format": "json", "city_id": 4, "category": "Burgers"},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    titles = {section["title"] for section in data["sections"]}
    assert "Market Expansion Overview" in titles
    assert "Key Business Recommendations" in titles
    assert data["filters"]["city_id"] == 4
    assert data["filters"]["category"] == "Burgers"


def test_market_expansion_and_recommendation_reports_have_content(client):
    market = client.post(
        "/api/reports/preview",
        params={"report_type": "market_expansion", "format": "json"},
    ).json()["data"]
    assert market["warnings"] == []
    titles = {section["title"] for section in market["sections"]}
    assert "City Opportunity Ranking" in titles
    assert "Competitive Intelligence" in titles

    recs = client.post(
        "/api/reports/preview",
        params={"report_type": "recommendations", "format": "json"},
    ).json()["data"]
    assert recs["warnings"] == []
    assert any(section["rows"] for section in recs["sections"])


# ------------------------------------------------------------------ market import


def test_market_import_reports_real_counts_and_row_errors(client, sqlite_db):
    source = "PHASE0_TEST_SOURCE"
    sqlite_db.execute("DELETE FROM market_research WHERE source_name = ?", (source,))
    sqlite_db.commit()
    try:
        csv_body = (
            "city,estimated_market_size,population,competitor_count,source_name,research_date,confidence_level\n"
            f"Pune,1234567,4500000,7,{source},2031-05-05,High\n"
            f"Atlantis,999,1000,1,{source},2031-05-05,Low\n"
        )
        files = {"file": ("phase0.csv", csv_body, "text/csv")}
        response = client.post("/api/market/import", files=files, data={"source_name": source})
        assert response.status_code == 200
        result = response.json()["data"]
        assert result["imported"] == 1
        assert result["skipped"] == 1
        assert len(result["errors"]) == 1
        assert "Atlantis" in result["errors"][0]

        stored = sqlite_db.execute(
            "SELECT COUNT(*) FROM market_research WHERE source_name = ?", (source,)
        ).fetchone()[0]
        assert stored == 1

        duplicate = client.post("/api/market/import", files=files, data={"source_name": source})
        assert duplicate.status_code == 200
        dup_result = duplicate.json()["data"]
        assert dup_result["imported"] == 0
        assert dup_result["duplicates"] == 1

        bad_files = {"file": ("bad.csv", "foo,bar\n1,2\n", "text/csv")}
        bad = client.post("/api/market/import", files=bad_files, data={"source_name": source})
        assert bad.status_code == 422
    finally:
        sqlite_db.execute("DELETE FROM market_research WHERE source_name = ?", (source,))
        sqlite_db.commit()


# ------------------------------------------------------------ finance filters


def test_break_even_and_scenario_respect_city_filter(client, sqlite_db):
    city_id = 4
    expected_city_revenue = sqlite_db.execute(
        "SELECT COALESCE(SUM(order_value), 0) FROM orders "
        "WHERE city_id = ? AND status = 'completed' AND is_return = 0",
        (city_id,),
    ).fetchone()[0]
    expected_all_revenue = sqlite_db.execute(
        "SELECT COALESCE(SUM(order_value), 0) FROM orders "
        "WHERE status = 'completed' AND is_return = 0"
    ).fetchone()[0]

    params = {
        "average_order_value": 614.64,
        "variable_cost_per_order": 328.0,
        "fixed_costs": 200000,
        "expected_monthly_orders": 1500,
    }
    all_be = client.get("/api/finance/break-even", params={**params, "city_id": city_id})
    assert all_be.status_code == 200
    data = all_be.json()["data"]
    assert data["baseline"]["actual_revenue"] == pytest.approx(expected_city_revenue, abs=1)
    assert data["baseline"]["actual_revenue"] != pytest.approx(expected_all_revenue, abs=1)

    all_cities = client.get("/api/finance/break-even", params=params).json()["data"]
    assert all_cities["baseline"]["actual_revenue"] == pytest.approx(expected_all_revenue, abs=1)

    body = {
        "selling_price_pct": 1.0,
        "order_volume_pct": 1.0,
        "delivery_cost_pct": 1.0,
        "discount_pct": 1.0,
        "operating_expense_pct": 1.0,
    }
    scenario = client.post("/api/finance/scenario", params={"city_id": city_id}, json=body)
    assert scenario.status_code == 200
    scenario_data = scenario.json()["data"]
    assert scenario_data["baseline"]["revenue"] == pytest.approx(expected_city_revenue, abs=1)
    assert scenario_data["period"]["start"]

    scenario_all = client.post("/api/finance/scenario", json=body).json()["data"]
    assert scenario_all["baseline"]["revenue"] == pytest.approx(expected_all_revenue, abs=1)
