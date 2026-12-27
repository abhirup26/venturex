def test_decision_intelligence_opportunities(client):
    response = client.get("/api/decision-intelligence/opportunities")
    assert response.status_code == 200
    data = response.json()["data"]
    assert "opportunities" in data
    assert isinstance(data["opportunities"], list)
    for item in data["opportunities"]:
        assert "confidence" in item
        assert "evidence" in item
        assert "supporting_data" in item


def test_decision_intelligence_recommendations(client):
    response = client.get("/api/decision-intelligence/recommendations")
    assert response.status_code == 200
    data = response.json()["data"]
    assert "recommendations" in data
    if data["recommendations"]:
        rec = data["recommendations"][0]
        assert "what_is_happening" in rec
        assert "recommended_action" in rec
        assert "priority" in rec
        assert "confidence" in rec
        # Deduplication by title/category.
        keys = [(r["title"], r["category"]) for r in data["recommendations"]]
        assert len(keys) == len(set(keys))


def test_decision_intelligence_what_if(client):
    response = client.post(
        "/api/decision-intelligence/what-if",
        json={
            "price_change_pct": 10,
            "volume_change_pct": 5,
            "marketing_spend_change_pct": 0,
            "operating_expense_change_pct": 0,
            "retention_rate_change_pct": 0,
        },
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert "baseline" in data
    assert "simulated" in data
    assert "change" in data
    assert data["label"].startswith("Simulation")
    assert "baseline_sources" in data


def test_decision_intelligence_what_if_validation(client):
    response = client.post(
        "/api/decision-intelligence/what-if",
        json={"price_change_pct": 1000},
    )
    assert response.status_code == 422
    response = client.post(
        "/api/decision-intelligence/what-if",
        json={"volume_change_pct": -100, "price_change_pct": -90},
    )
    assert response.status_code == 200


def test_decision_intelligence_what_if_hypothetical_inputs(client):
    response = client.post(
        "/api/decision-intelligence/what-if",
        json={
            "marketing_spend_override": 1000,
            "operating_expense_override": 2000,
        },
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["baseline"]["marketing_spend"] == 1000
    assert data["baseline"]["operating_expenses"] == 2000
    assert data["baseline_sources"]["marketing_spend"] == "user assumption"


def test_decision_intelligence_data_quality(client):
    response = client.get("/api/decision-intelligence/data-quality")
    assert response.status_code == 200
    data = response.json()["data"]
    assert "completeness_pct" in data
    assert "available_analytics" in data
    assert "duplicates" in data
    assert "missing_relationships" in data


def test_decision_intelligence_cache_invalidation(client, monkeypatch):
    first = client.get("/api/decision-intelligence/opportunities").json()["data"]
    second = client.get("/api/decision-intelligence/opportunities").json()["data"]
    assert first["count"] == second["count"]
    from app.services import decision_intelligence_service as di

    di.clear_cache()
    third = client.get("/api/decision-intelligence/opportunities").json()["data"]
    assert third["count"] == first["count"]


def test_decision_intelligence_false_positive_prevention(client):
    data = client.get("/api/decision-intelligence/opportunities").json()["data"]
    for item in data["opportunities"]:
        if item["type"] == "Product demand growth":
            assert item["evidence"]["previous_quantity"] >= 5
            assert item["evidence"]["current_quantity"] >= 5
            assert item["evidence"]["growth_pct"] >= 20
