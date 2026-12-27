import io
from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import TEST_ADMIN_PASSWORD, login_session


def test_register_login_me(client: TestClient):
    response = client.post(
        "/api/auth/register",
        json={"username": "authuser", "email": "auth@example.com", "password": "password123", "role": "analyst"},
    )
    assert response.status_code == 200, response.text
    login = client.post("/api/auth/login", json={"username": "authuser", "password": "password123"})
    assert login.status_code == 200
    body = login.json()["data"]
    # The session token is delivered only in an HttpOnly cookie, never in JSON.
    assert "token" not in body
    assert body["user"]["username"] == "authuser"
    set_cookie = login.headers.get("set-cookie", "")
    assert "venturex_session=" in set_cookie
    assert "httponly" in set_cookie.lower()
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["data"]["user"]["username"] == "authuser"
    client.cookies.clear()


def test_unauthenticated_product_cost_access(client: TestClient):
    response = client.get("/api/product-costs")
    assert response.status_code == 401


def test_analyst_cannot_create_product_cost(client: TestClient):
    client.post(
        "/api/auth/register",
        json={"username": "analystuser", "email": "analyst@example.com", "password": "password123", "role": "analyst"},
    )
    headers = login_session(client, "analystuser")
    response = client.post(
        "/api/product-costs",
        headers=headers,
        json={"product_id": "P1", "purchase_cost": 1},
    )
    assert response.status_code == 403


def test_admin_backup_and_restore(client: TestClient):
    headers = login_session(client, "admin", TEST_ADMIN_PASSWORD)
    backup = client.post("/api/admin/backup", headers=headers)
    assert backup.status_code == 200
    backup_file = backup.json()["data"]["backup_file"]
    assert Path(backup_file).exists()

    db_bytes = Path(backup_file).read_bytes()
    files = {"file": ("venturex.db", io.BytesIO(db_bytes), "application/octet-stream")}
    # Restore without confirmation is rejected.
    no_confirm = client.post("/api/admin/restore", headers=headers, files=files)
    assert no_confirm.status_code in (400, 422)
    assert no_confirm.json()["error"]["code"] == "confirmation_required"

    # Confirmed restore with a valid SQLite backup succeeds.
    files = {"file": ("venturex.db", io.BytesIO(db_bytes), "application/octet-stream")}
    confirmed = client.post("/api/admin/restore?confirm=true", headers=headers, files=files)
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["data"]["restored"] is True


def test_password_reset_flow(client: TestClient):
    client.post(
        "/api/auth/register",
        json={"username": "resetuser", "email": "reset@example.com", "password": "password123", "role": "analyst"},
    )
    request = client.post("/api/auth/password-reset/request", json={"username": "resetuser"})
    assert request.status_code == 200
    token = request.json()["data"]["reset_token"]
    confirm = client.post("/api/auth/password-reset/confirm", json={"token": token, "new_password": "newpassword123"})
    assert confirm.status_code == 200
    assert confirm.json()["data"]["reset"] is True
    login = client.post("/api/auth/login", json={"username": "resetuser", "password": "newpassword123"})
    assert login.status_code == 200
    assert "user" in login.json()["data"]
    client.cookies.clear()


def test_audit_log_filters(client: TestClient):
    headers = login_session(client, "admin", TEST_ADMIN_PASSWORD)
    client.post("/api/admin/backup", headers=headers)
    filtered = client.get("/api/admin/audit-logs?action=backup_created", headers=headers)
    assert filtered.status_code == 200
    assert all(item["action"] == "backup_created" for item in filtered.json()["data"]["items"])
    searched = client.get("/api/admin/audit-logs?search=backup", headers=headers)
    assert searched.status_code == 200
    assert len(searched.json()["data"]["items"]) >= 1


def test_cross_user_product_cost_access(client: TestClient):
    # Public registration cannot grant a manager role, so an admin grants it.
    client.post(
        "/api/auth/register",
        json={"username": "managerone", "email": "managerone@example.com", "password": "password123", "role": "analyst"},
    )
    admin_headers = login_session(client, "admin", TEST_ADMIN_PASSWORD)
    users = client.get("/api/auth/users", headers=admin_headers)
    assert users.status_code == 200
    target_id = next(item["id"] for item in users.json()["data"]["items"] if item["username"] == "managerone")
    upgraded = client.put(
        f"/api/auth/users/{target_id}/role",
        headers=admin_headers,
        json={"role": "business_manager"},
    )
    assert upgraded.status_code == 200, upgraded.text

    manager_headers = login_session(client, "managerone")
    # A manager may write, so an unknown product must fail as 404 (not 403).
    missing = client.post("/api/product-costs", headers=manager_headers, json={"product_id": "NO-SUCH-PRODUCT", "purchase_cost": 5})
    assert missing.status_code == 404, missing.text

    client.post(
        "/api/auth/register",
        json={"username": "viewertwo", "email": "viewertwo@example.com", "password": "password123", "role": "viewer"},
    )
    viewer_headers = login_session(client, "viewertwo")
    denied = client.post("/api/product-costs", headers=viewer_headers, json={"product_id": "P2", "purchase_cost": 1})
    assert denied.status_code == 403
