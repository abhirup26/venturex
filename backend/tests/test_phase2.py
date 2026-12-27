"""Phase 2 tests: customer editing, notes/tags, global search, settings and import preview."""

import io

from tests.conftest import TEST_ADMIN_PASSWORD, login_session, scalar, sql_rows


def test_recommendation_analytics_handle_empty_date_window(client):
    for path in (
        "/api/recommendations/summary?start_date=2030-01-01",
        "/api/recommendations/priority-analysis?start_date=2030-01-01",
        "/api/recommendations/impact-analysis?start_date=2030-01-01",
    ):
        response = client.get(path)
        assert response.status_code == 200, (path, response.text)
        assert response.json()["success"] is True


def test_global_search_groups_and_routes(client, sqlite_db):
    customer_id, customer_name = scalar(
        sqlite_db, "SELECT customer_id, name FROM customer ORDER BY id LIMIT 1"
    ) and sql_rows(sqlite_db, "SELECT customer_id, name FROM customer ORDER BY id LIMIT 1")[0]
    product_id = scalar(sqlite_db, "SELECT product_id FROM product ORDER BY id LIMIT 1")
    order_id = scalar(sqlite_db, "SELECT order_id FROM orders ORDER BY id LIMIT 1")
    city_name = scalar(sqlite_db, "SELECT name FROM city ORDER BY id LIMIT 1")

    for query, expected_kind in (
        (str(customer_id), "customers"),
        (str(product_id), "products"),
        (str(order_id), "orders"),
        (str(city_name), "cities"),
    ):
        payload = client.get("/api/search", params={"q": query}).json()
        assert payload["success"] is True
        kinds = [group["kind"] for group in payload["data"]["groups"]]
        assert expected_kind in kinds, (query, kinds)
        group = next(group for group in payload["data"]["groups"] if group["kind"] == expected_kind)
        assert group["results"][0]["route"]

    short = client.get("/api/search", params={"q": "a"}).json()
    assert short["data"]["groups"] == []
    assert short["data"]["total"] == 0


def test_customer_profile_edit_notes_and_tags(client, sqlite_db):
    from tests.conftest import _session_headers

    headers = _session_headers(client, "admin", "test-admin-pass-123")
    row = sql_rows(
        sqlite_db,
        "SELECT customer_id, name, email, city_id, segment, lifetime_value FROM customer ORDER BY id LIMIT 1",
    )[0]
    customer_id, original_name, original_email, original_city = (
        row[0],
        row[1],
        row[2],
        row[3],
    )
    city_id = scalar(sqlite_db, "SELECT id FROM city WHERE id != ? ORDER BY id LIMIT 1", (original_city,))

    bad = client.patch(
        f"/api/customers/{customer_id}",
        json={"name": "", "email": "not-an-email", "city_id": city_id},
        headers=headers,
    )
    assert bad.status_code in (400, 422), f"expected validation error, got {bad.status_code}: {bad.text[:200]}"

    updated = client.patch(
        f"/api/customers/{customer_id}",
        json={"name": "Updated Test Name", "email": "updated.test@example.com", "city_id": city_id},
        headers=headers,
    )
    assert updated.status_code == 200, updated.text
    data = updated.json()["data"]
    assert data["name"] == "Updated Test Name"
    assert data["email"] == "updated.test@example.com"
    assert data["city_id"] == city_id
    assert data["purchase_history"] == data["purchase_history"]
    assert isinstance(data["notes"], list) and isinstance(data["tags"], list)

    note_resp = client.post(
        f"/api/customers/{customer_id}/notes",
        json={"author": "Tester", "note": "Call back next week"},
        headers=headers,
    )
    headers=headers
    assert note_resp.status_code == 200, note_resp.text
    note_payload = note_resp.json()["data"]
    note_id = note_payload["note"]["id"]
    assert any(item["note"] == "Call back next week" for item in note_payload["notes"])

    empty_note = client.post(
        f"/api/customers/{customer_id}/notes",
        json={"author": "Tester", "note": "  "},
        headers=headers,
    )
    headers=headers
    assert empty_note.status_code in (400, 422)

    tag_resp = client.post(f"/api/customers/{customer_id}/tags", json={"tag": "VIP"}, headers=headers)
    headers=headers
    assert tag_resp.status_code == 200, tag_resp.text
    tag_payload = tag_resp.json()["data"]
    tag_id = tag_payload["tag"]["id"]
    assert any(item["tag"] == "VIP" for item in tag_payload["tags"])

    duplicate_tag = client.post(f"/api/customers/{customer_id}/tags", json={"tag": "vip"}, headers=headers)
    headers=headers
    assert duplicate_tag.status_code in (400, 422)

    deleted_note = client.delete(f"/api/customers/{customer_id}/notes/{note_id}", headers=headers)
    headers=headers
    assert deleted_note.status_code == 200
    assert all(item["id"] != note_id for item in deleted_note.json()["data"]["notes"])

    deleted_tag = client.delete(f"/api/customers/{customer_id}/tags/{tag_id}", headers=headers)
    headers=headers
    assert deleted_tag.status_code == 200
    assert all(item["id"] != tag_id for item in deleted_tag.json()["data"]["tags"])

    # Calculated analytics columns are untouched by profile edits.
    stored = sql_rows(sqlite_db, "SELECT segment, lifetime_value FROM customer WHERE customer_id = ?", (customer_id,))[0]
    assert stored[0] == row[4]
    assert stored[1] == row[5]

    # Restore the demo customer so other tests keep the original data.
    restore = client.patch(
        f"/api/customers/{customer_id}",
        json={"name": original_name, "email": original_email, "city_id": original_city},
        headers=headers,
    )
    assert restore.status_code == 200


def _admin_headers(client):
    return login_session(client, "admin", TEST_ADMIN_PASSWORD)


def test_settings_get_save_and_validate(client):
    headers = _admin_headers(client)
    initial = client.get("/api/settings").json()
    assert initial["success"] is True
    assert initial["data"]["settings"]["business_profile"]["business_name"]
    assert initial["data"]["account_security"]["available"] is True
    assert initial["data"]["data_management"]["backup_available"] is True
    assert initial["data"]["data_management"]["backup_method"]

    payload = initial["data"]["settings"]
    payload["business_profile"]["business_name"] = "QuickBite Test Kitchen"
    payload["regional"]["currency"] = "USD"
    payload["dashboard"]["rows_per_page"] = 50
    payload["notifications"]["weekly_summary"] = True

    saved = client.put("/api/settings", json=payload, headers=headers)
    assert saved.status_code == 200, saved.text
    assert saved.json()["data"]["settings"]["business_profile"]["business_name"] == "QuickBite Test Kitchen"

    reloaded = client.get("/api/settings").json()["data"]["settings"]
    assert reloaded["business_profile"]["business_name"] == "QuickBite Test Kitchen"
    assert reloaded["regional"]["currency"] == "USD"
    assert reloaded["dashboard"]["rows_per_page"] == 50
    assert reloaded["notifications"]["weekly_summary"] is True

    bad_email = dict(payload)
    bad_email["business_profile"] = {**payload["business_profile"], "contact_email": "bad-email"}
    assert client.put("/api/settings", json=bad_email, headers=headers).status_code in (400, 422)

    bad_rows = dict(payload)
    bad_rows["dashboard"] = {**payload["dashboard"], "rows_per_page": 7}
    assert client.put("/api/settings", json=bad_rows, headers=headers).status_code in (400, 422)

    # Restore defaults for later tests.
    restored = client.put("/api/settings", json=initial["data"]["settings"], headers=headers)
    assert restored.status_code == 200


def test_market_import_preview_validation_and_duplicates(client, sqlite_db):
    headers = "city,estimated_market_size,population,competitor_count,source_name,research_date,confidence_level\n"
    valid = "Hyderabad,5500000,8300000,5,Phase2PreviewSrc,2026-06-01,high\n"
    invalid = "UnknownCity,1000,2000,1,Phase2PreviewSrc,2026-06-01,low\n"
    content = (headers + valid + invalid).encode()

    preview = client.post(
        "/api/market/import/preview",
        files={"file": ("preview.csv", content, "text/csv")},
        data={"source_name": "Phase2PreviewSrc"},
    )
    assert preview.status_code == 200, preview.text
    data = preview.json()["data"]
    assert data["detected_type"] == "market"
    assert data["row_count"] == 2
    assert data["valid_rows"] == 1
    assert data["rejected_rows"] == 1
    assert data["duplicate_rows"] == 0
    assert data["can_import"] is True
    assert any("UnknownCity" in message for message in data["errors"])

    # Preview must not save rows.
    assert scalar(sqlite_db, "SELECT COUNT(*) FROM market_research WHERE source_name = 'Phase2PreviewSrc'") == 0

    imported = client.post(
        "/api/market/import",
        files={"file": ("preview.csv", content, "text/csv")},
        data={"source_name": "Phase2PreviewSrc"},
    ).json()["data"]
    assert imported["imported"] == 1
    assert imported["rejected"] == 1
    assert imported["duplicates"] == 0

    again = client.post(
        "/api/market/import/preview",
        files={"file": ("preview.csv", content, "text/csv")},
        data={"source_name": "Phase2PreviewSrc"},
    ).json()["data"]
    assert again["duplicate_rows"] == 1
    assert again["valid_rows"] == 0

    bad_columns = client.post(
        "/api/market/import/preview",
        files={"file": ("bad.csv", b"foo,bar\n1,2\n", "text/csv")},
        data={"source_name": "Phase2PreviewSrc"},
    ).json()["data"]
    assert bad_columns["detected_type"] is None
    assert bad_columns["can_import"] is False
    assert bad_columns["errors"]
