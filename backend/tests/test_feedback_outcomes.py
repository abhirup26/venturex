"""Tests for recommendation feedback and outcome tracking.

Feedback is opinion; outcomes are measurements. Neither may train or modify a
model.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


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
    assert csrf
    return {"X-CSRF-Token": csrf}


def _first_recommendation_id(client: TestClient) -> str:
    # Recommendations are generated from the demo data on demand.
    client.post("/api/recommendations/generate", headers=_headers(client))
    response = client.get("/api/recommendations?limit=1", headers=_headers(client))
    assert response.status_code == 200, response.text
    recs = response.json()["data"]["recommendations"]
    assert recs, "expected at least one recommendation in the demo data"
    return recs[0]["id"]


def test_feedback_and_outcome_round_trip(client):
    rid = _first_recommendation_id(client)
    headers = _headers(client)

    fb = client.post(
        f"/api/recommendations/{rid}/feedback",
        json={"rating": 4, "useful": True, "comment": "Helpful and specific"},
        headers=headers,
    )
    assert fb.status_code == 200, fb.text
    body = fb.json()["data"]
    assert body["feedback"]["rating"] == 4
    assert body["feedback"]["useful"] is True
    assert body["feedback"]["comment"] == "Helpful and specific"
    assert body["summary"]["responses"] >= 1
    assert body["summary"]["useful"] >= 1
    assert "does not train" in body["summary"]["note"].lower() or "not model training data" in body["summary"]["note"]

    oc = client.post(
        f"/api/recommendations/{rid}/outcome",
        json={
            "metric_name": "revenue",
            "actual_value": 1000.0,
            "baseline_value": 900.0,
            "unit": "INR",
        },
        headers=headers,
    )
    assert oc.status_code == 200, oc.text
    outcome = oc.json()["data"]["outcome"]
    assert outcome["metric_name"] == "revenue"
    assert outcome["actual_value"] == 1000.0
    assert oc.json()["data"]["summary"]["has_measurement"] is True


def test_tracking_combines_feedback_and_outcomes(client):
    rid = _first_recommendation_id(client)
    headers = _headers(client)
    client.post(
        f"/api/recommendations/{rid}/feedback",
        json={"useful": True},
        headers=headers,
    )
    client.post(
        f"/api/recommendations/{rid}/outcome",
        json={"metric_name": "orders", "actual_value": 12},
        headers=headers,
    )
    response = client.get(f"/api/recommendations/{rid}/tracking", headers=headers)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["feedback"]
    assert data["outcomes"]
    assert "Feedback is opinion" in data["note"] or "opinion" in data["note"].lower()


def test_invalid_rating_is_rejected(client):
    rid = _first_recommendation_id(client)
    response = client.post(
        f"/api/recommendations/{rid}/feedback",
        json={"rating": 9},
        headers=_headers(client),
    )
    assert response.status_code == 422


def test_empty_feedback_is_rejected(client):
    rid = _first_recommendation_id(client)
    response = client.post(
        f"/api/recommendations/{rid}/feedback",
        json={},
        headers=_headers(client),
    )
    assert response.status_code == 422


def test_unknown_recommendation_returns_404(client):
    response = client.post(
        "/api/recommendations/does-not-exist/feedback",
        json={"useful": True},
        headers=_headers(client),
    )
    assert response.status_code == 404


def test_feedback_does_not_change_model(client):
    """Posting feedback must not alter a model file or its metrics."""
    rid = _first_recommendation_id(client)
    headers = _headers(client)
    before = client.get("/api/ml/models", headers=headers).json()["data"]
    client.post(f"/api/recommendations/{rid}/feedback", json={"rating": 1, "irrelevant": True}, headers=headers)
    after = client.get("/api/ml/models", headers=headers).json()["data"]
    # Model metadata (names and quality gates) must be unchanged.
    for name in before:
        assert before[name].get("metadata", {}).get("quality_gate") == after[name].get("metadata", {}).get("quality_gate")
