"""Regenerating recommendations must not erase the user's triage work.

Pressing Generate used to overwrite ``status``, ``owner``,
``target_completion_date`` and ``notes`` on every existing recommendation, so a
re-run silently reset work done by the user. These tests pin the fixed
behaviour: generated business content is refreshed, user-owned fields are kept.
"""


def _first_recommendation(client):
    response = client.get("/api/recommendations?limit=100")
    assert response.status_code == 200
    rows = response.json()["data"]["recommendations"]
    assert rows, "the generator must produce at least one recommendation"
    return rows[0]


def test_regenerate_keeps_status_owner_target_date_and_notes(client):
    # 1. Generate so at least one stored recommendation exists.
    assert client.post("/api/recommendations/generate").status_code == 200

    row = _first_recommendation(client)
    recommendation_id = row["id"]
    original_status = row["status"]

    try:
        # 2. The user triages the recommendation.
        status_response = client.patch(
            f"/api/recommendations/{recommendation_id}/status",
            json={"status": "Accepted"},
        )
        assert status_response.status_code == 200

        assign_response = client.patch(
            f"/api/recommendations/{recommendation_id}/assign",
            json={"owner": "Priya Sharma", "target_date": "2026-06-30"},
        )
        assert assign_response.status_code == 200

        note_response = client.post(
            f"/api/recommendations/{recommendation_id}/notes",
            json={"author": "Priya Sharma", "note": "Reviewed and accepted."},
        )
        assert note_response.status_code == 200

        # 3. Regenerate: the business content is rebuilt for every rule.
        assert client.post("/api/recommendations/generate").status_code == 200

        # 4. The user's fields must survive the regeneration.
        detail = client.get(f"/api/recommendations/{recommendation_id}")
        assert detail.status_code == 200
        stored = detail.json()["data"]

        assert stored["status"] == "Accepted"
        assert stored["owner"] == "Priya Sharma"
        assert stored["target_completion_date"] == "2026-06-30"
        assert "Reviewed and accepted." in {note["note"] for note in stored["notes"]}

        # 5. The regenerated list must report the stored status, not "Pending".
        listed = next(
            item
            for item in client.get("/api/recommendations?limit=100").json()["data"]["recommendations"]
            if item["id"] == recommendation_id
        )
        assert listed["status"] == "Accepted"
    finally:
        # Leave the shared demo database as it was found.
        client.patch(
            f"/api/recommendations/{recommendation_id}/status",
            json={"status": original_status},
        )
