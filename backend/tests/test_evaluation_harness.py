"""Evaluation tests: score the deterministic advisor against fixed scenarios.

These use the shared test client and a logged-in session. The harness scoring
logic lives in app/evaluation/harness.py and is also runnable standalone.
"""

from __future__ import annotations

from app.evaluation.harness import default_scenarios, run_suite
from tests.conftest import _session_headers


def _make_ask(client):
    # Use a dedicated client so we do not leave cookies/session state on the
    # shared test client that other tests rely on.
    from fastapi.testclient import TestClient

    isolated = TestClient(client.app)
    headers = _session_headers(isolated, "admin", "test-admin-pass-123")

    def ask(question: str) -> dict:
        response = isolated.post("/api/ai/ask", json={"question": question}, headers=headers)
        if response.status_code != 200:
            return {"status": "error", "detail": response.text[:300]}
        body = response.json()
        return body.get("data") or body

    return ask


def _isolated_client(client):
    """Return a fresh TestClient bound to the same app, with its own cookies."""
    from fastapi.testclient import TestClient

    return TestClient(client.app)


def _ask_isolated(client, question: str) -> dict:
    """Ask on a throwaway client so the shared client stays clean."""
    from tests.conftest import _session_headers

    isolated = _isolated_client(client)
    headers = _session_headers(isolated, "admin", "test-admin-pass-123")
    response = isolated.post("/api/ai/ask", json={"question": question}, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_evaluation_scenarios_pass(client, sqlite_db):
    # Generate recommendations-backed context isn't needed for advisor asks,
    # but ensure the demo data is present so the deterministic advisor has
    # facts to reason about.
    assert sqlite_db is not None
    report = run_suite(_make_ask(client), default_scenarios())
    failures = [r for r in report["results"] if not r["passed"]]
    assert not failures, "\n" + "\n".join(
        f"- {r['name']}: {r['detail']} checks={r['checks']}" for r in failures
    )


def test_harness_reports_metrics(client, sqlite_db):
    report = run_suite(_make_ask(client), default_scenarios())
    assert report["total"] == len(default_scenarios())
    assert 0.0 <= report["pass_rate"] <= 1.0
    assert isinstance(report["results"], list)
    assert "generated_by" in report

def test_explicit_window_outside_data_is_insufficient_not_default(client, sqlite_db):
    """A date window with no orders must not be answered with default data."""
    data = _ask_isolated(client, "What were the sales between 2020-01-01 and 2020-12-31?")
    assert data["status"] == "insufficient_data"
    assert data["period"] == {"start": "2020-01-01", "end": "2020-12-31"}


def test_default_window_is_answered_with_data(client, sqlite_db):
    """Without a date window the advisor answers from the dataset range."""
    data = _ask_isolated(client, "What was total revenue and how many orders were there?")
    assert data["status"] == "answered"
    assert data["period"]["start"] <= data["period"]["end"]
