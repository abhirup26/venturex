"""Phase 12 remediation tests: cookies/CSRF, persistent rate limits,
API status codes, backup validation, schema integrity and migrations."""

import os
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import settings
from app.database.sa_models import Base
from app.services import backup_service
from tests.conftest import TEST_ADMIN_PASSWORD, login_session


def _cookie_headers(client: TestClient, username: str, password: str) -> dict:
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    session = response.cookies.get(settings.cookie_name)
    csrf = response.cookies.get(settings.csrf_cookie_name)
    client.cookies.clear()
    return {
        "Cookie": f"{settings.cookie_name}={session}; {settings.csrf_cookie_name}={csrf}",
        "csrf": csrf,
    }


def test_login_sets_httponly_cookie_and_no_token_in_body(client: TestClient):
    response = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": TEST_ADMIN_PASSWORD},
    )
    assert response.status_code == 200
    body = response.json()["data"]
    assert "token" not in body
    assert "user" in body
    cookies = response.headers.get_list("set-cookie")
    session_cookie = next(c for c in cookies if c.startswith(f"{settings.cookie_name}="))
    csrf_cookie = next(c for c in cookies if c.startswith(f"{settings.csrf_cookie_name}="))
    assert "httponly" in session_cookie.lower()
    assert "samesite=lax" in session_cookie.lower()
    assert "path=/" in session_cookie.lower()
    assert "httponly" not in csrf_cookie.lower()
    client.cookies.clear()


def test_secure_cookie_flag_is_set_when_configured(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "cookie_secure", True)
    response = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": TEST_ADMIN_PASSWORD},
    )
    assert response.status_code == 200
    session_cookie = next(
        c for c in response.headers.get_list("set-cookie")
        if c.startswith(f"{settings.cookie_name}=")
    ).lower()
    assert "; secure" in session_cookie
    assert "httponly" in session_cookie
    assert "samesite=lax" in session_cookie
    client.cookies.clear()


def test_cookie_state_change_requires_matching_csrf_header(client: TestClient):
    login = _cookie_headers(client, "admin", TEST_ADMIN_PASSWORD)
    payload = client.get("/api/settings", headers={"Cookie": login["Cookie"]}).json()["data"]["settings"]

    missing = client.put(
        "/api/settings",
        headers={"Cookie": login["Cookie"]},
        json=payload,
    )
    assert missing.status_code == 403
    assert missing.json()["error"]["code"] == "csrf_failed"

    wrong = client.put(
        "/api/settings",
        headers={"Cookie": login["Cookie"], "X-CSRF-Token": "wrong-token"},
        json=payload,
    )
    assert wrong.status_code == 403
    assert wrong.json()["error"]["code"] == "csrf_failed"

    bad_origin = client.put(
        "/api/settings",
        headers={"Cookie": login["Cookie"], "X-CSRF-Token": login["csrf"], "Origin": "https://evil.example"},
        json=payload,
    )
    assert bad_origin.status_code == 403
    assert bad_origin.json()["error"]["code"] == "forbidden_origin"

    allowed = client.put(
        "/api/settings",
        headers={
            "Cookie": login["Cookie"],
            "X-CSRF-Token": login["csrf"],
            "Origin": "http://localhost:5173",
        },
        json=payload,
    )
    assert allowed.status_code == 200, allowed.text


def test_logout_revokes_session_and_clears_cookies(client: TestClient):
    login = _cookie_headers(client, "admin", TEST_ADMIN_PASSWORD)
    logout = client.post(
        "/api/auth/logout",
        headers={"Cookie": login["Cookie"], "X-CSRF-Token": login["csrf"]},
    )
    assert logout.status_code == 200
    cleared = " ".join(logout.headers.get_list("set-cookie")).lower()
    assert "max-age=0" in cleared
    me = client.get("/api/auth/me", headers={"Cookie": login["Cookie"]})
    assert me.json()["data"]["user"] is None


def test_privileged_self_registration_is_refused_even_in_demo_mode(client: TestClient):
    for role in ("business_manager", "admin", "super_admin"):
        response = client.post(
            "/api/auth/register",
            json={
                "username": f"remediate_{role}",
                "email": f"remediate_{role}@example.com",
                "password": "password123",
                "role": role,
            },
        )
        assert response.status_code == 403, (role, response.text)
        assert response.json()["error"]["code"] == "forbidden"


def test_admin_creates_users_and_cannot_create_super_admin(client: TestClient):
    analyst = client.post(
        "/api/auth/register",
        json={"username": "remediate_analyst", "email": "remediate_analyst@example.com", "password": "password123", "role": "analyst"},
    )
    assert analyst.status_code in (200, 409)
    analyst_headers = login_session(client, "remediate_analyst")
    denied = client.post(
        "/api/auth/users",
        headers=analyst_headers,
        json={"username": "remediate_x", "email": "remediate_x@example.com", "password": "password123", "role": "viewer"},
    )
    assert denied.status_code == 403

    super_headers = login_session(client, "admin", TEST_ADMIN_PASSWORD)
    created = client.post(
        "/api/auth/users",
        headers=super_headers,
        json={"username": "remediate_manager", "email": "remediate_manager@example.com", "password": "password123", "role": "business_manager"},
    )
    assert created.status_code in (200, 409), created.text
    if created.status_code == 200:
        assert created.json()["data"]["role"] == "business_manager"
    plain_admin = client.post(
        "/api/auth/users",
        headers=super_headers,
        json={"username": "remediate_admin", "email": "remediate_admin@example.com", "password": "password123", "role": "admin"},
    )
    assert plain_admin.status_code in (200, 409), plain_admin.text
    admin_headers = login_session(client, "remediate_admin")
    super_attempt = client.post(
        "/api/auth/users",
        headers=admin_headers,
        json={"username": "remediate_root", "email": "remediate_root@example.com", "password": "password123", "role": "super_admin"},
    )
    assert super_attempt.status_code in (403, 409), super_attempt.text


def test_rate_limit_persists_across_requests_and_is_recorded(client: TestClient, monkeypatch):
    from app.services import auth_service

    ip = "198.51.100.77"
    monkeypatch.setattr(auth_service, "client_ip", lambda request: ip)
    monkeypatch.setattr(settings, "rate_limit_max_requests", 2)
    monkeypatch.setattr(settings, "rate_limit_window_seconds", 60)
    headers = {"X-Real-IP": ip}

    assert client.get("/api/health", headers=headers).status_code == 200
    assert client.get("/api/health", headers=headers).status_code == 200
    blocked = client.get("/api/health", headers=headers)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"
    assert int(blocked.headers["retry-after"]) >= 1

    db_path = os.environ["VENTUREX_DATABASE_URL"].replace("sqlite:///", "")
    connection = sqlite3.connect(db_path)
    count = connection.execute(
        "SELECT COUNT(*) FROM rate_limit_event WHERE bucket_key = ?", (f"api:{ip}",)
    ).fetchone()[0]
    assert count == 2
    connection.execute("DELETE FROM rate_limit_event WHERE bucket_key = ?", (f"api:{ip}",))
    connection.commit()
    connection.close()


def test_auth_endpoint_rate_limit_blocks_abuse(client: TestClient, monkeypatch):
    from app.services import auth_service

    ip = "198.51.100.88"
    monkeypatch.setattr(auth_service, "client_ip", lambda request: ip)
    monkeypatch.setattr(settings, "auth_rate_limit_max_requests", 2)
    monkeypatch.setattr(settings, "auth_rate_limit_window_seconds", 900)
    headers = {"X-Real-IP": ip}
    for _ in range(2):
        response = client.post(
            "/api/auth/login",
            headers=headers,
            json={"username": "no_such_user", "password": "wrong-password"},
        )
        assert response.status_code == 401
    limited = client.post(
        "/api/auth/login",
        headers=headers,
        json={"username": "no_such_user", "password": "wrong-password"},
    )
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "rate_limited"

    db_path = os.environ["VENTUREX_DATABASE_URL"].replace("sqlite:///", "")
    connection = sqlite3.connect(db_path)
    connection.execute("DELETE FROM rate_limit_event WHERE bucket_key = ?", (f"auth:{ip}",))
    connection.commit()
    connection.close()


def test_login_rate_limit_blocks_even_a_correct_password_until_the_window_expires(
    client: TestClient, monkeypatch
):
    """The auth budget is enforced before the credentials are checked.

    A failed-login counter in the login route records attempts, but the
    middleware rejects the request before that route runs. So once the budget
    is used up, even the correct password is refused with 429 until the window
    slides. This is the current, documented behaviour and the reason the limit
    must be generous enough for real operators.
    """
    from app.services import auth_service

    ip = "203.0.113.250"
    monkeypatch.setattr(auth_service, "client_ip", lambda request: ip)
    monkeypatch.setattr(settings, "auth_rate_limit_max_requests", 2)
    monkeypatch.setattr(settings, "auth_rate_limit_window_seconds", 900)

    for _ in range(2):
        response = client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "wrong-password"},
        )
        assert response.status_code == 401, response.text

    blocked = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": TEST_ADMIN_PASSWORD},
    )
    assert blocked.status_code == 429, blocked.text
    assert blocked.json()["error"]["code"] == "rate_limited"


def test_product_cost_status_codes_and_validation(client: TestClient):
    headers = login_session(client, "admin", TEST_ADMIN_PASSWORD)

    missing_product = client.post(
        "/api/product-costs",
        headers=headers,
        json={"product_id": "NOT-A-REAL-PRODUCT", "purchase_cost": 1},
    )
    assert missing_product.status_code == 404
    body = missing_product.json()
    assert body["success"] is False and body["data"] is None
    assert body["error"]["code"] == "not_found"

    blank_product = client.post("/api/product-costs", headers=headers, json={"product_id": "   ", "purchase_cost": 1})
    assert blank_product.status_code == 422
    assert blank_product.json()["error"]["code"] == "invalid_request"

    bad_date = client.post(
        "/api/product-costs",
        headers=headers,
        json={"product_id": "PROD-001", "purchase_cost": 1, "effective_from": "not-a-date"},
    )
    assert bad_date.status_code == 422

    missing_update = client.put("/api/product-costs/999999", headers=headers, json={"purchase_cost": 1})
    assert missing_update.status_code == 404
    assert missing_update.json()["error"]["code"] == "not_found"

    missing_delete = client.delete("/api/product-costs/999999", headers=headers)
    assert missing_delete.status_code == 404


def test_scheduler_missing_schedule_returns_404(client: TestClient):
    headers = login_session(client, "admin", TEST_ADMIN_PASSWORD)
    assert client.patch("/api/scheduler/schedules/999999", headers=headers, params={"enabled": False}).status_code == 404
    assert client.post("/api/scheduler/schedules/999999/run", headers=headers).status_code == 404


def test_backup_restore_validation_and_round_trip(client: TestClient):
    headers = login_session(client, "admin", TEST_ADMIN_PASSWORD)

    no_confirm = client.post(
        "/api/admin/restore",
        headers=headers,
        files={"file": ("bad.db", b"not a database", "application/octet-stream")},
    )
    assert no_confirm.status_code == 400
    assert no_confirm.json()["error"]["code"] == "confirmation_required"

    invalid = client.post(
        "/api/admin/restore?confirm=true",
        headers=headers,
        files={"file": ("bad.db", b"this is not sqlite", "application/octet-stream")},
    )
    assert invalid.status_code == 400
    assert invalid.json()["error"]["code"] == "invalid_backup"

    empty_db = sqlite3.connect(":memory:")
    # A valid SQLite file without the VentureX tables must also be refused.
    temp_db = Path(os.environ["VENTUREX_REPORTS_DIR"]) / "foreign.db"
    foreign = sqlite3.connect(str(temp_db))
    foreign.execute("CREATE TABLE unrelated (id INTEGER PRIMARY KEY)")
    foreign.commit()
    foreign.close()
    foreign_upload = client.post(
        "/api/admin/restore?confirm=true",
        headers=headers,
        files={"file": ("foreign.db", temp_db.read_bytes(), "application/octet-stream")},
    )
    assert foreign_upload.status_code == 400
    assert "missing required tables" in foreign_upload.json()["error"]["message"]
    empty_db.close()

    # The live database still works after rejected restores.
    assert client.get("/api/settings", headers=headers).status_code == 200

    backup = client.post("/api/admin/backup", headers=headers)
    assert backup.status_code == 200
    backup_file = Path(backup.json()["data"]["backup_file"])
    report = backup_service.validate_sqlite_file(backup_file)
    assert report["integrity"] == "ok"

    restored = client.post(
        "/api/admin/restore?confirm=true",
        headers=headers,
        files={"file": (backup_file.name, backup_file.read_bytes(), "application/octet-stream")},
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["data"]["restored"] is True
    assert Path(restored.json()["data"]["safety_backup"]).exists()
    assert client.get("/api/settings", headers=headers).status_code == 200


def test_sqlite_schema_integrity_and_rate_limit_table(client: TestClient):
    db_path = os.environ["VENTUREX_DATABASE_URL"].replace("sqlite:///", "")
    connection = sqlite3.connect(db_path)
    try:
        rows = connection.execute("PRAGMA integrity_check").fetchall()
        assert rows == [("ok",)]
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        expected = set(Base.metadata.tables.keys())
        assert expected <= tables, sorted(expected - tables)
        # Every model column exists in the real database table.
        for table_name in ("app_user", "user_session", "rate_limit_event", "report_schedule"):
            columns = {row[1] for row in connection.execute(f"PRAGMA table_info({table_name})").fetchall()}
            model_columns = set(Base.metadata.tables[table_name].columns.keys())
            assert model_columns == columns, table_name
    finally:
        connection.close()


def test_alembic_upgrade_and_downgrade_round_trip(tmp_path):
    from alembic import command
    from alembic.config import Config

    backend_root = Path(__file__).resolve().parents[1]
    db_file = tmp_path / "alembic_roundtrip.db"
    config = Config(str(backend_root / "alembic.ini"))
    config.set_main_option("script_location", str(backend_root / "alembic"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{db_file}")

    command.upgrade(config, "head")
    connection = sqlite3.connect(str(db_file))
    tables = {
        row[0]
        for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    }
    connection.close()
    assert {"city", "app_user", "rate_limit_event", "alembic_version"} <= tables

    command.downgrade(config, "base")
    connection = sqlite3.connect(str(db_file))
    remaining = {
        row[0]
        for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    }
    connection.close()
    assert remaining <= {"alembic_version"}


def test_unknown_route_and_method_use_error_envelope(client: TestClient):
    not_found = client.get("/api/does-not-exist")
    assert not_found.status_code == 404
    body = not_found.json()
    assert body["success"] is False and body["data"] is None
    assert body["error"]["code"] == "not_found"
    assert body["error"]["message"]

    wrong_method = client.delete("/api/health")
    assert wrong_method.status_code == 405
    assert wrong_method.json()["error"]["code"] == "method_not_allowed"
