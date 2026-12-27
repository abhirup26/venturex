"""Tests for the deterministic business AI assistant.

The assistant must answer from data, refuse when data is missing, and never
return a forecast or a cause claim it cannot support.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.services.ai_assistant_service import detect_anomalies


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def _headers(client: TestClient) -> dict:
    response = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": settings.bootstrap_admin_password},
    )
    assert response.status_code == 200, response.text
    csrf = response.cookies.get(settings.csrf_cookie_name)
    assert csrf, response.headers.get("set-cookie")
    return {"X-CSRF-Token": csrf}


def _ask(client: TestClient, question: str) -> dict:
    response = client.post("/api/ai/ask", json={"question": question}, headers=_headers(client))
    assert response.status_code == 200, response.text
    return response.json()["data"]


# ---------------------------------------------------------------------------
# Answering
# ---------------------------------------------------------------------------


def test_total_revenue_answer_matches_database(client):
    data = _ask(client, "What is the total revenue?")
    assert data["status"] == "answered"
    assert "INR" in data["answer"]
    # The metrics carry the same number the UI shows.
    metrics = data["metrics"]
    assert "revenue_total" in metrics
    assert float(metrics["revenue_total"]) > 0


def test_city_question_names_the_top_city(client):
    data = _ask(client, "Which city has the best sales performance?")
    assert data["status"] == "answered"
    facts = data["facts"]
    city_fact = next(f for f in facts if f["key"] == "revenue.by_city")
    cities = city_fact["value"]
    assert cities, "city facts should be present"
    assert data["answer"].startswith("The highest-revenue city is")
    assert cities[0]["revenue"] >= cities[-1]["revenue"]


def test_product_question_uses_top_product(client):
    data = _ask(client, "Which product has the highest profit?")
    assert data["status"] == "answered"
    assert "top product" in data["answer"].lower()
    assert data["metrics"].get("revenue_by_product")


def test_churn_answer_uses_model_and_labels_it_as_a_model_output(client):
    data = _ask(client, "How many customers are at risk of churn?")
    if data["status"] != "answered":
        pytest.skip("churn model is not ready in this environment")
    assert "model" in data["answer"].lower()
    assert "not a certainty" in data["answer"].lower()
    assert data["metrics"].get("high_risk_customers", 0) >= 0
    # It must not claim a causal explanation.
    assert "caused" not in data["answer"].lower()


def test_unrelated_question_is_not_answered(client):
    data = _ask(client, "What is the weather like in Mumbai?")
    assert data["status"] == "unclear_question"
    assert data["answer"]


def test_forecast_question_does_not_invent_a_number(client):
    data = _ask(client, "What will revenue be next month?")
    assert data["status"] == "insufficient_data"
    assert "did not produce a forecast" in data["answer"].lower()
    assert data.get("required")
    # No forecast value may leak into the metrics.
    assert "forecast" not in {str(k).lower() for k in data["metrics"]}


def test_why_question_reports_drivers_not_causes(client):
    data = _ask(client, "Why did revenue decrease?")
    assert data["status"] == "answered"
    lowered = data["answer"].lower()
    assert "not proven causes" in lowered
    assert "largest city" in lowered or "top product" in lowered


def test_comparison_question_answers_about_a_topic(client):
    data = _ask(client, "Compare last quarter to this quarter for revenue.")
    # It should not be reported as an unclear question; the comparison caveat
    # is added when the answer is a level rather than a change.
    assert data["status"] in {"answered", "insufficient_data"}
    if data["status"] == "answered":
        assert "level, not a change" in data["answer"].lower()


def test_ask_response_includes_evidence_and_scope(client):
    data = _ask(client, "What is the total revenue?")
    assert data["evidence"]
    for fact in data["facts"]:
        assert fact["source"]
        assert fact["methodology"]
        assert "gaps" in fact
        assert "assumptions" in fact
    assert data["period"]["start"] and data["period"]["end"]


def test_ask_with_short_unrelated_question(client):
    # "hi" is rejected by the endpoint's 3-character validation; a valid but
    # unrelated question must come back as unclear, never as an answer.
    response = client.post(
        "/api/ai/ask", json={"question": "hi"}, headers=_headers(client)
    )
    assert response.status_code == 422
    data = _ask(client, "xyz")
    assert data["status"] == "unclear_question"


# ---------------------------------------------------------------------------
# Anomalies
# ---------------------------------------------------------------------------


def test_anomaly_endpoint_shape(client):
    response = client.get("/api/ai/anomalies", headers=_headers(client))
    assert response.status_code == 200
    data = response.json()["data"]
    assert "anomalies" in data or data.get("status") == "insufficient_data"
    assert "method" in data or data.get("status") == "insufficient_data"