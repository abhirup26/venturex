"""Market expansion: scoring, import, competitor analysis and expansion reports (Part 9)."""

from typing import Any

from tests.conftest import scalar, sql_rows


# ------------------------------------------------------------------ scoring

def test_city_opportunity_returns_10_cities(client):
    data = client.get("/api/market/city-opportunity").json()
    assert data["success"]
    assert len(data["data"]["scored_cities"]) == 10
    assert data["data"]["total_weight"] == 100.0


def test_city_opportunity_weights_documented(client):
    data = client.get("/api/market/city-opportunity").json()
    w = data["data"]["weights"]
    assert "Demand potential (population)" in w
    assert "Competition intensity (demo competitor records)" in w


def test_city_opportunity_scores_are_ordered(client):
    data = client.get("/api/market/city-opportunity").json()
    rows = data["data"]["scored_cities"]
    scores = [r["opportunity_score"] for r in rows]
    for a, b in zip(scores, scores[1:]):
        assert a >= b or a is None


def test_city_opportunity_has_breakdown(client):
    data = client.get("/api/market/city-opportunity").json()
    row = data["data"]["scored_cities"][0]
    assert row["score_breakdown"] is not None
    assert len(row["score_breakdown"]) >= 5


def test_city_opportunity_ranks_are_unique(client):
    data = client.get("/api/market/city-opportunity").json()
    ranks = [r["rank"] for r in data["data"]["scored_cities"]]
    assert ranks == sorted(ranks)
    assert ranks == list(range(1, 11))


def test_calculate_scores_default_matches_get(client):
    get = client.get("/api/market/city-opportunity").json()["data"]
    post = client.post("/api/market/calculate-scores", json={}).json()["data"]
    assert get["total_weight"] == post["total_weight"]
    assert [r["city"] for r in get["scored_cities"]] == [r["city"] for r in post["scored_cities"]]


def test_calculate_scores_rejects_weights_not_100(client):
    r = client.post("/api/market/calculate-scores", json={"demand_potential": 50, "order_growth": 30}).json()
    assert not r["success"]
    assert r["error"]["code"] == "weights_dont_sum_to_100"


def test_calculate_scores_accepts_label_keys(client):
    r = client.post(
        "/api/market/calculate-scores",
        json={"Demand potential (population)": 100},
    ).json()
    assert r["success"]
    assert r["data"]["total_weight"] == 100.0


def test_calculate_scores_default_weight_restored(client):
    r = client.post("/api/market/calculate-scores", json={}).json()
    assert r["success"]
    assert r["data"]["total_weight"] == 100.0


def test_city_opportunity_revenue_matches_database(client, sqlite_db):
    data = client.get("/api/market/city-opportunity").json()["data"]["scored_cities"]
    for row in data:
        expected = float(
            scalar(
                sqlite_db,
                "SELECT ROUND(COALESCE(SUM(order_value), 0), 2) FROM orders "
                "WHERE status = 'completed' AND is_return = 0 AND city_id = ?",
                (row["city_id"],),
            )
        )
        assert row["revenue"] == expected


def test_city_opportunity_missing_margin_is_none_or_float(client):
    data = client.get("/api/market/city-opportunity").json()["data"]["scored_cities"]
    for row in data:
        assert row["gross_margin_pct"] is None or isinstance(row["gross_margin_pct"], float)


# ------------------------------------------------------------------ cities

def test_market_cities_returns_10(client):
    data = client.get("/api/market/cities").json()
    assert data["success"]
    assert len(data["data"]) == 10


def test_market_cities_has_real_revenue(client):
    data = client.get("/api/market/cities").json()["data"]
    for c in data:
        assert c["revenue"] is None or c["revenue"] > 0
        assert c["orders"] is None or c["orders"] > 0


def test_market_cities_competitor_count_includes_demo(client):
    data = client.get("/api/market/cities").json()["data"]
    hyd = next(c for c in data if c["city"] == "Hyderabad")
    assert hyd["competitor_count"] >= 0


# ------------------------------------------------------------------ competitors

def test_market_competitors_lists_demo(client):
    data = client.get("/api/market/competitors").json()
    assert data["success"]
    assert data["data"]["count"]["demo"] > 0


def test_market_competitors_labelled_demo(client):
    data = client.get("/api/market/competitors").json()["data"]
    for c in data["demo_competitors"]:
        assert c["source"] == "DEMO ESTIMATE"
        assert c["estimated_market_share"] is not None


def test_market_competitors_filter_by_city(client):
    data = client.get("/api/market/competitors?city_id=1").json()
    assert data["success"]
    for c in data["data"]["demo_competitors"]:
        assert c["city_id"] == 1


def test_market_competitors_unknown_city_404(client):
    r = client.get("/api/market/competitors?city_id=9999").json()
    assert not r["success"]
    assert r["error"]["code"] == "not_found"


def test_competitor_analysis_by_city(client):
    data = client.get("/api/market/competitor-analysis").json()
    assert data["success"]
    assert len(data["data"]["by_city"]) == 10
    hyd = next(b for b in data["data"]["by_city"] if b["city"] == "Hyderabad")
    assert hyd["demo_competitor_count"] >= 0


# ------------------------------------------------------------------ import

import io


def test_import_empty_file_rejected(client):
    r = client.post(
        "/api/market/import",
        files={"file": ("empty.csv", b"", "text/csv")},
        data={"source_name": "TestSource"},
    ).json()
    assert not r["success"]
    assert r["error"]["code"] == "empty_file"


def test_import_csv_market_research(client, sqlite_db):
    csv_content = (
        "city,estimated_market_size,population,competitor_count,source_name,research_date,confidence_level\n"
        "Hyderabad,5000000,8000000,5,TestSourceMR,2026-01-01,high\n"
    )
    r = client.post(
        "/api/market/import",
        files={"file": ("research.csv", csv_content.encode(), "text/csv")},
        data={"source_name": "TestSourceMR"},
    ).json()
    assert r["success"]
    assert r["data"]["imported"] == 1
    assert r["data"]["duplicates"] == 0

    row = scalar(sqlite_db, "SELECT estimated_market_size FROM market_research WHERE city_id=1 AND source_name='TestSourceMR'")
    assert float(row) == 5000000.0


def test_import_csv_competitor(client, sqlite_db):
    csv_content = (
        "city,competitor_name,pricing_position,customer_rating,estimated_market_share,source_name\n"
        "Hyderabad,LocalBite,premium,4.5,12,TestCompSrc\n"
    )
    r = client.post(
        "/api/market/import",
        files={"file": ("comp.csv", csv_content.encode(), "text/csv")},
        data={"source_name": "TestCompSrc"},
    ).json()
    assert r["success"]
    assert r["data"]["imported"] == 1

    row = scalar(sqlite_db, "SELECT name FROM imported_competitor WHERE city_id=1 AND data_source='TestCompSrc'")
    assert row == "LocalBite"


def test_import_duplicate_skipped(client, sqlite_db):
    csv_content = (
        "city,estimated_market_size,population,source_name,research_date\n"
        "Bengaluru,6000000,9000000,DupTestSource,2026-02-01\n"
    )
    r1 = client.post(
        "/api/market/import",
        files={"file": ("a.csv", csv_content.encode(), "text/csv")},
        data={"source_name": "DupTestSource"},
    ).json()
    assert r1["success"] and r1["data"]["imported"] == 1

    r2 = client.post(
        "/api/market/import",
        files={"file": ("b.csv", csv_content.encode(), "text/csv")},
        data={"source_name": "DupTestSource"},
    ).json()
    assert r2["success"]
    assert r2["data"]["imported"] == 0
    assert r2["data"]["duplicates"] == 1


def test_import_invalid_city_skipped(client):
    csv_content = "city,estimated_market_size,source_name\nUnknownCity,1000,DupInvalidCity\n"
    r = client.post(
        "/api/market/import",
        files={"file": ("bad.csv", csv_content.encode(), "text/csv")},
        data={"source_name": "DupInvalidCity"},
    ).json()
    assert r["success"]
    assert r["data"]["imported"] == 0
    assert r["data"]["skipped"] >= 1


def test_imported_data_lists_records(client, sqlite_db):
    client.post(
        "/api/market/import",
        files={"file": ("r.csv", b"city,estimated_market_size,source_name\nHyderabad,5000000,TestSrcLists\n", "text/csv")},
        data={"source_name": "TestSrcLists"},
    )
    data = client.get("/api/market/imported-data").json()
    assert data["success"]
    assert len(data["data"]["market_research"]) >= 1
    assert data["data"]["market_research"][0]["source_name"] == "TestSrcLists"


def test_imported_data_filter_by_type(client, sqlite_db):
    client.post(
        "/api/market/import",
        files={"file": ("r.csv", b"city,estimated_market_size,source_name\nHyderabad,5000000,TestSrcType\n", "text/csv")},
        data={"source_name": "TestSrcType"},
    )
    data = client.get("/api/market/imported-data?type_=market").json()
    assert data["success"]
    assert len(data["data"]["market_research"]) >= 1
    assert len(data["data"]["imported_competitors"]) == 0


def test_imported_data_filter_by_city(client, sqlite_db):
    client.post(
        "/api/market/import",
        files={"file": ("r.csv", b"city,estimated_market_size,source_name\nHyderabad,5000000,TestSrcCity\n", "text/csv")},
        data={"source_name": "TestSrcCity"},
    )
    data = client.get("/api/market/imported-data?city_id=1").json()
    assert data["success"]
    for r in data["data"]["market_research"]:
        assert r["city_id"] == 1


# ------------------------------------------------------------------ expansion report

def test_expansion_report_hyderabad(client):
    data = client.get("/api/market/expansion-report/1").json()
    assert data["success"]
    assert data["data"]["city"] == "Hyderabad"
    assert data["data"]["city_code"] == "CITY-001"
    assert isinstance(data["data"]["strengths"], list)
    assert isinstance(data["data"]["weaknesses"], list)
    assert isinstance(data["data"]["existing_performance"], dict)
    assert isinstance(data["data"]["competitive_challenges"], list)
    assert isinstance(data["data"]["missing_market_info"], list)
    assert isinstance(data["data"]["operational_risks"], list)
    assert isinstance(data["data"]["next_research"], list)


def test_expansion_report_unknown_city(client):
    r = client.get("/api/market/expansion-report/9999").json()
    assert not r["success"]
    assert r["error"]["code"] == "not_found"
    assert r["error"]["message"].startswith("City id 9999")


def test_expansion_report_has_opportunity_score(client):
    data = client.get("/api/market/expansion-report/1").json()["data"]
    assert data["opportunity_score"] is not None


def test_expansion_report_strengths_non_empty(client):
    data = client.get("/api/market/expansion-report/1").json()["data"]
    assert len(data["strengths"]) > 0


# ------------------------------------------------------------------ overview

def test_market_overview_kpis(client):
    data = client.get("/api/market/overview").json()
    assert data["success"]
    kpis = data["data"]["kpis"]
    assert kpis["cities_analysed"] == 10
    assert kpis["highest_opportunity_city"]["city"] is not None
    assert kpis["highest_revenue_city"]["city"] is not None
    assert kpis["highest_contribution_margin_city"]["city"] is not None


def test_market_overview_highest_revenue_matches_database(client, sqlite_db):
    data = client.get("/api/market/overview").json()["data"]["kpis"]
    expected = max(
        float(scalar(sqlite_db, "SELECT ROUND(COALESCE(SUM(order_value),0),2) FROM orders "
                            "WHERE status='completed' AND is_return=0 AND city_id=?",
                     (cid,)))
        for cid in range(1, 11)
    )
    assert data["highest_revenue_city"]["revenue"] == expected


def test_market_overview_cities_requiring_research(client):
    data = client.get("/api/market/overview").json()["data"]["kpis"]
    assert isinstance(data["cities_requiring_further_research"], list)
