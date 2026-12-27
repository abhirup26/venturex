"""Phase 4 predictive intelligence tests."""

import math


def test_ml_endpoints_return_success(client):
    paths = [
        "/api/ml/sales-forecast?horizon=7",
        "/api/ml/churn?limit=5",
        "/api/ml/purchase-probability?limit=5",
        "/api/ml/demand?horizon=5",
        "/api/ml/models",
    ]
    for path in paths:
        response = client.get(path)
        assert response.status_code == 200, (path, response.text)
        payload = response.json()
        assert payload["success"] is True
        assert payload["data"] is not None
        if path.startswith("/api/ml/demand"):
            assert payload["data"].get("status") in {"ready", "baseline", "not_ready"}
        elif path != "/api/ml/models":
            assert payload["data"].get("status") == "ready"


def test_sales_forecast_values(client):
    data = client.get("/api/ml/sales-forecast?horizon=7").json()["data"]
    assert data["model"] in {"naive", "moving_average", "seasonal_naive", "ses", "holt"}
    assert len(data["forecasts"]) == 7
    for forecast in data["forecasts"]:
        assert forecast["predicted_revenue"] >= 0
        assert forecast["lower_bound"] <= forecast["upper_bound"]
    assert data["metrics"]["mae"] >= 0


def test_churn_probabilities_valid(client):
    data = client.get("/api/ml/churn?limit=10").json()["data"]
    for prediction in data["predictions"]:
        assert 0 <= prediction["churn_probability"] <= 1
        assert prediction["risk_category"] in {"Low", "Medium", "High"}


def test_purchase_probabilities_valid(client):
    data = client.get("/api/ml/purchase-probability?limit=10").json()["data"]
    for prediction in data["predictions"]:
        assert 0 <= prediction["purchase_probability"] <= 1


def test_demand_forecast_values(client):
    data = client.get("/api/ml/demand?horizon=5").json()["data"]
    assert data["status"] in {"ready", "baseline"}
    if data["predictions"]:
        for product in data["predictions"]:
            assert len(product["forecast"]) == 5
            for point in product["forecast"]:
                assert point["predicted_quantity"] >= 0


def test_model_performance_metrics(client):
    data = client.get("/api/ml/models").json()["data"]
    for name in ("sales_forecast", "churn", "purchase"):
        assert name in data
        assert data[name]["available"] is True
        assert data[name]["metadata"]["status"] == "ready"
    assert "demand" in data
    assert data["demand"]["available"] is True
    assert "metadata" in data["demand"]


def test_predictive_recommendations(client):
    response = client.get("/api/ml/recommendations")
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert isinstance(data["recommendations"], list)
    for recommendation in data["recommendations"]:
        assert recommendation["issue"]
        assert recommendation["action"]
        assert recommendation["priority"]
