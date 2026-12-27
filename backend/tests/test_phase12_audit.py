"""Phase 12 regression tests for security, validation and integration fixes."""

from typing import Optional

from fastapi.testclient import TestClient

from app.core.config import settings
from tests.conftest import TEST_ADMIN_PASSWORD, login_session


def _register(client: TestClient, username: str, role: str = "analyst", email: Optional[str] = None):
    return client.post(
        "/api/auth/register",
        json={
            "username": username,
            "email": email or f"{username}@example.com",
            "password": "password123",
            "role": role,
        },
    )


def _admin_headers(client: TestClient) -> dict:
    return login_session(client, "admin", TEST_ADMIN_PASSWORD)


def test_duplicate_registration_returns_409(client: TestClient):
    first = _register(client, "phase12_dup")
    assert first.status_code == 200, first.text
    duplicate_username = _register(client, "phase12_dup", email="phase12_dup2@example.com")
    assert duplicate_username.status_code == 409
    duplicate_email = _register(client, "phase12_dup3", email="phase12_dup@example.com")
    assert duplicate_email.status_code == 409
    assert duplicate_email.json()["success"] is False


def test_invalid_login_returns_401(client: TestClient):
    response = client.post(
        "/api/auth/login",
        json={"username": "phase12_unknown", "password": "wrong-password"},
    )
    assert response.status_code == 401
    assert response.json()["success"] is False
    assert response.json()["error"]["code"] == "invalid_credentials"


def test_password_change_requires_authentication(client: TestClient):
    response = client.post(
        "/api/auth/password-change",
        json={"current_password": "password123", "new_password": "newpassword123"},
    )
    assert response.status_code == 401


def test_enforced_auth_blocks_privileged_self_registration_and_viewer_writes(
    client: TestClient, monkeypatch
):
    monkeypatch.setattr(settings, "enforce_auth", True)

    privileged = _register(client, "phase12_escalate", role="admin")
    assert privileged.status_code == 403

    viewer = _register(client, "phase12_viewer", role="viewer")
    assert viewer.status_code == 200, viewer.text
    assert viewer.json()["data"]["role"] == "viewer"

    headers = login_session(client, "phase12_viewer")

    read = client.get("/api/settings", headers=headers)
    assert read.status_code == 200

    write = client.put(
        "/api/settings",
        headers=headers,
        json={"business_profile": {"business_name": "Blocked"}},
    )
    assert write.status_code == 403
    assert write.json()["error"]["code"] == "forbidden"

    # Safe calculation endpoints stay available to viewers.
    simulated = client.post(
        "/api/enterprise/simulate",
        headers=headers,
        json={"price_change_pct": 5},
    )
    assert simulated.status_code == 200, simulated.text

    unauthenticated = client.get("/api/settings")
    assert unauthenticated.status_code == 401

    reset_request = client.post(
        "/api/auth/password-reset/request", json={"username": "phase12_viewer"}
    )
    assert reset_request.status_code == 200
    assert "reset_token" not in reset_request.json()["data"]


def test_market_import_rejects_unsupported_file_type(client: TestClient):
    response = client.post(
        "/api/market/import/preview",
        files={"file": ("notes.txt", b"city,population\nHyderabad,100", "text/plain")},
        data={"source_name": "Phase12BadFile"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unsupported_file_type"


def test_frontend_role_matrix_matches_backend_enforcement(client: TestClient, monkeypatch):
    """The front end hides controls by role; the API must refuse the same writes.

    The roles below mirror FRONTEND_ROLES / ADMIN_ROLES in the React app.
    """
    monkeypatch.setattr(settings, "enforce_auth", True)

    # Public registration stays limited to viewer and analyst.
    for role in ["viewer", "analyst"]:
        created = _register(client, f"phase12_role_{role}", role=role)
        assert created.status_code in (200, 409), created.text

    def headers_for(role: str) -> dict:
        return login_session(client, f"phase12_role_{role}")

    viewer_headers = headers_for("viewer")
    assert client.post(
        "/api/scheduler/schedules",
        headers=viewer_headers,
        json={"name": "Blocked schedule", "frequency": "daily", "report_type": "executive"},
    ).status_code == 403

    # Admin-only routes must be refused for private accounts below admin.
    for role in ["viewer", "analyst"]:
        headers = headers_for(role)
        for path in [
            "/api/admin/audit-logs",
            "/api/admin/backups",
            "/api/auth/users",
        ]:
            response = client.get(path, headers=headers)
            assert response.status_code == 403, (role, path, response.text)

    # Admin-only writes must be refused for non-admins.
    for role in ["viewer", "analyst"]:
        headers = headers_for(role)
        assert client.post(
            "/api/scheduler/schedules",
            headers=headers,
            json={"name": "Blocked schedule", "frequency": "daily", "report_type": "executive"},
        ).status_code == 403
        assert client.post("/api/admin/backup", headers=headers).status_code == 403

    # Analysts may read and run safe preview/calculation helpers.
    analyst_headers = headers_for("analyst")
    assert client.get("/api/settings", headers=analyst_headers).status_code == 200
    scored = client.post(
        "/api/market/calculate-scores",
        headers=analyst_headers,
        json={"weights": {"population": 0.5, "demand": 0.3, "revenue": 0.2}},
    )
    assert scored.status_code in (200, 422), scored.text

    # The configured super admin keeps access on the same endpoints.
    admin_headers = _admin_headers(client)
    assert client.get("/api/admin/audit-logs", headers=admin_headers).status_code == 200
    assert client.get("/api/auth/users", headers=admin_headers).status_code == 200


def test_permission_matrix_all_five_roles(client: TestClient, monkeypatch):
    """Every role runs the real permission matrix against the real API.

    Accounts are created by the super admin, then the same sessions are used
    after authentication enforcement is switched on. /api/auth/me must return
    the capability map that the server enforces.
    """
    from app.services import permission_policy

    roles = ["viewer", "analyst", "business_manager", "admin", "super_admin"]
    admin_headers = _admin_headers(client)
    for role in roles:
        created = client.post(
            "/api/auth/users",
            headers=admin_headers,
            json={
                "username": f"phase12_matrix_{role}",
                "email": f"phase12_matrix_{role}@example.com",
                "password": "password123",
                "role": role,
            },
        )
        assert created.status_code in (200, 409), created.text

    headers = {role: login_session(client, f"phase12_matrix_{role}") for role in roles}

    monkeypatch.setattr(settings, "enforce_auth", True)
    admin_headers = _admin_headers(client)

    admin_like = {"admin", "super_admin"}
    manager_like = {"business_manager", "admin", "super_admin"}
    analyst_like = {"analyst", "business_manager", "admin", "super_admin"}

    # The browser reads its capability and page rules from /auth/me.
    for role in roles:
        me = client.get("/api/auth/me", headers=headers[role])
        assert me.status_code == 200, (role, me.text)
        data = me.json()["data"]
        expected = permission_policy.permissions_for_role(role)
        assert data["user"]["permissions"] == expected
        assert data["permissions"] == expected
        assert data["page_access"] == permission_policy.page_access_map()
        assert data["user"]["permissions"]["users.manage"] is (role in admin_like)
        assert data["user"]["permissions"]["settings.write"] is (role in manager_like)
        assert data["user"]["permissions"]["product_costs.read"] is (role in analyst_like)

    # Workspace settings write: managers and above.
    settings_payload = client.get("/api/settings", headers=admin_headers).json()["data"]["settings"]
    original_name = settings_payload["business_profile"]["business_name"]
    for role in roles:
        payload = {**settings_payload, "business_profile": {**settings_payload["business_profile"], "business_name": f"Matrix {role}"}}
        response = client.put("/api/settings", headers=headers[role], json=payload)
        expected_status = 200 if role in manager_like else 403
        assert response.status_code == expected_status, (role, response.text)
    client.put(
        "/api/settings",
        headers=admin_headers,
        json={**settings_payload, "business_profile": {**settings_payload["business_profile"], "business_name": original_name}},
    )

    # Report deletion: admins only. Allowed roles pass the guard and get 404.
    for role in roles:
        response = client.delete("/api/reports/phase12-missing-report", headers=headers[role])
        expected_status = 404 if role in admin_like else 403
        assert response.status_code == expected_status, (role, response.text)

    # Scheduler, audit log and user management: admins only.
    for path in ("/api/scheduler/schedules", "/api/admin/audit-logs", "/api/auth/users"):
        for role in roles:
            response = client.get(path, headers=headers[role])
            expected_status = 200 if role in admin_like else 403
            assert response.status_code == expected_status, (role, path, response.text)

    # Product costs: analysts read, managers write, admins delete.
    for role in roles:
        response = client.get("/api/product-costs", headers=headers[role])
        assert response.status_code == (200 if role in analyst_like else 403), (role, response.text)

    import os
    import sqlite3

    db_path = os.environ["VENTUREX_DATABASE_URL"].replace("sqlite:///", "")
    connection = sqlite3.connect(db_path)
    product_id = connection.execute("SELECT product_id FROM product ORDER BY id LIMIT 1").fetchone()[0]
    connection.close()

    created_ids = []
    for role in roles:
        response = client.post(
            "/api/product-costs",
            headers=headers[role],
            json={"product_id": product_id, "purchase_cost": 2},
        )
        assert response.status_code == (200 if role in manager_like else 403), (role, response.text)
        if role in manager_like:
            payload = response.json()["data"]
            assert "id" in payload, (role, response.text)
            created_ids.append(payload["id"])

    for role in roles:
        response = client.delete(f"/api/product-costs/{created_ids[0]}", headers=headers[role])
        assert response.status_code == (200 if role in admin_like else 403), (role, response.text)
        if response.status_code == 200:
            created_ids.pop(0)
            if not created_ids:
                break

    # AI assistant is open to every signed-in role, including viewer.
    for role in roles:
        response = client.post("/api/ai/ask", headers=headers[role], json={"question": "What is total revenue?"})
        assert response.status_code == 200, (role, response.text)

    # Viewers cannot upload market data; previews stay allowed.
    upload = client.post(
        "/api/market/import",
        headers=headers["viewer"],
        files={"file": ("market.csv", b"city,population\nHyderabad,100\n", "text/csv")},
        data={"source_name": "Phase12Viewer"},
    )
    assert upload.status_code == 403

    # Without a session cookie every protected endpoint refuses the call.
    assert client.get("/api/settings").status_code == 401
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["data"]["user"] is None
