"""Phase 12 production-readiness tests: config validation, proxy trust,
session hardening, password hashing, sensitive rate limits and settings data."""

from __future__ import annotations

import hashlib
import sqlite3
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, settings
from app.services import auth_service, backup_service
from tests.conftest import TEST_ADMIN_PASSWORD, login_session


def _fake_request(peer: str, headers: dict | None = None):
    raw_headers = {key.lower(): value for key, value in (headers or {}).items()}
    return SimpleNamespace(client=SimpleNamespace(host=peer), headers=raw_headers)


def test_untrusted_peer_cannot_spoof_forwarded_ip(monkeypatch):
    monkeypatch.setattr(settings, "trust_proxy_headers", True)
    monkeypatch.setattr(settings, "trusted_proxy_cidrs", "127.0.0.1/32,172.16.0.0/12")
    spoofed = _fake_request("203.0.113.9", {"X-Real-IP": "198.51.100.1", "X-Forwarded-For": "198.51.100.2"})
    assert auth_service.client_ip(spoofed) == "203.0.113.9"

    trusted = _fake_request("172.18.0.3", {"X-Real-IP": "198.51.100.5"})
    assert auth_service.client_ip(trusted) == "198.51.100.5"

    invalid_header = _fake_request("127.0.0.1", {"X-Real-IP": "not-an-ip"})
    assert auth_service.client_ip(invalid_header) == "127.0.0.1"


def test_forwarded_ip_is_ignored_when_proxy_trust_is_off(monkeypatch):
    monkeypatch.setattr(settings, "trust_proxy_headers", False)
    request = _fake_request("127.0.0.1", {"X-Real-IP": "198.51.100.1"})
    assert auth_service.client_ip(request) == "127.0.0.1"


def test_production_config_rejects_insecure_settings(monkeypatch):
    monkeypatch.delenv("VENTUREX_COOKIE_SECRET", raising=False)
    insecure = Settings(
        _env_file=None,
        app_env="production",
        cookie_secret="",
        cookie_secure=False,
        enforce_auth=True,
    )
    with pytest.raises(RuntimeError) as excinfo:
        insecure.validate_runtime()
    message = str(excinfo.value)
    assert "VENTUREX_COOKIE_SECRET" in message
    assert "VENTUREX_COOKIE_SECURE" in message

    short_secret = Settings(
        _env_file=None,
        app_env="production",
        cookie_secret="too-short",
        cookie_secure=True,
    )
    with pytest.raises(RuntimeError):
        short_secret.validate_runtime()

    disabled_auth = Settings(
        _env_file=None,
        app_env="production",
        cookie_secret="a" * 64,
        cookie_secure=True,
        enforce_auth=False,
    )
    with pytest.raises(RuntimeError):
        disabled_auth.validate_runtime()

    secure = Settings(
        _env_file=None,
        app_env="production",
        cookie_secret="a" * 64,
        cookie_secure=True,
        enforce_auth=True,
        bootstrap_admin_password="a-strong-admin-pass",
    )
    assert secure.validate_runtime() == []
    assert secure.is_production is True


def test_development_warns_about_missing_cookie_secret(monkeypatch):
    monkeypatch.delenv("VENTUREX_COOKIE_SECRET", raising=False)
    dev = Settings(_env_file=None, cookie_secret="", enforce_auth=True)
    warnings = dev.validate_runtime()
    assert warnings and "VENTUREX_COOKIE_SECRET" in warnings[0]
    assert dev.is_production is False


def test_password_hash_uses_strong_pbkdf2_and_accepts_legacy_hashes():
    hashed, salt = auth_service.hash_password("correct horse battery staple")
    assert hashed.startswith("pbkdf2_sha256$600000$")
    assert auth_service.verify_password("correct horse battery staple", hashed, salt)
    assert not auth_service.verify_password("wrong", hashed, salt)
    assert auth_service.needs_rehash(hashed) is False

    legacy_digest = hashlib.pbkdf2_hmac("sha256", b"legacy-pass", salt.encode(), 100000).hex()
    assert auth_service.verify_password("legacy-pass", legacy_digest, salt)
    assert auth_service.needs_rehash(legacy_digest) is True
    assert auth_service.verify_password("x", "pbkdf2_sha256$bad$value", salt) is False
    assert auth_service.verify_password("x", "pbkdf2_sha256$0$value", salt) is False


def test_login_replaces_existing_session(client: TestClient):
    register = client.post(
        "/api/auth/register",
        json={
            "username": "fixation_user",
            "email": "fixation_user@example.com",
            "password": "password123",
            "role": "analyst",
        },
    )
    assert register.status_code in (200, 409)
    first = client.post(
        "/api/auth/login", json={"username": "fixation_user", "password": "password123"}
    )
    assert first.status_code == 200
    old_session = first.cookies.get(settings.cookie_name)
    old_csrf = first.cookies.get(settings.csrf_cookie_name)
    assert old_session

    # Present the old cookie during login: the server must rotate the session.
    second = client.post(
        "/api/auth/login",
        json={"username": "fixation_user", "password": "password123"},
        cookies={settings.cookie_name: old_session, settings.csrf_cookie_name: old_csrf},
    )
    assert second.status_code == 200
    new_session = second.cookies.get(settings.cookie_name)
    assert new_session and new_session != old_session
    client.cookies.clear()

    stale = client.get("/api/auth/me", headers={"Cookie": f"{settings.cookie_name}={old_session}"})
    assert stale.status_code == 200
    assert stale.json()["data"]["user"] is None
    fresh = client.get("/api/auth/me", headers={"Cookie": f"{settings.cookie_name}={new_session}"})
    assert fresh.json()["data"]["user"]["username"] == "fixation_user"


def test_expired_session_is_rejected_and_removed(client: TestClient):
    db_path = sqlite3.connect(settings.sqlite_file_path)
    db_path.row_factory = sqlite3.Row
    user_row = db_path.execute("SELECT id FROM app_user WHERE username = 'admin'").fetchone()
    db_path.close()

    from datetime import datetime, timedelta, timezone
    from sqlalchemy.orm import Session

    from app.database.sa_models import User, UserSession
    from app.database.session import engine

    expired_token = "expired-session-token-for-test"
    token_hash = hashlib.sha256(expired_token.encode()).hexdigest()
    with Session(engine) as db:
        user = db.query(User).filter(User.username == "admin").one()
        db.add(
            UserSession(
                user_id=user.id,
                token_hash=token_hash,
                expires_at=(datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(),
                created_at=(datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
            )
        )
        db.commit()

    response = client.get("/api/auth/me", headers={"Cookie": f"{settings.cookie_name}={expired_token}"})
    assert response.status_code == 200
    assert response.json()["data"]["user"] is None
    with Session(engine) as db:
        remaining = db.query(UserSession).filter(UserSession.token_hash == token_hash).count()
        assert remaining == 0


def test_password_reset_rejects_bad_token_and_revokes_sessions(client: TestClient):
    client.post(
        "/api/auth/register",
        json={
            "username": "reset_secure_user",
            "email": "reset_secure_user@example.com",
            "password": "password123",
            "role": "analyst",
        },
    )
    first_login = client.post(
        "/api/auth/login", json={"username": "reset_secure_user", "password": "password123"}
    )
    session_token = first_login.cookies.get(settings.cookie_name)
    client.cookies.clear()

    bad = client.post(
        "/api/auth/password-reset/confirm",
        json={"token": "not-a-real-token", "new_password": "anotherpassword123"},
    )
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "invalid_reset_token"

    requested = client.post(
        "/api/auth/password-reset/request", json={"username": "reset_secure_user"}
    )
    token = requested.json()["data"]["reset_token"]
    confirmed = client.post(
        "/api/auth/password-reset/confirm",
        json={"token": token, "new_password": "anotherpassword123"},
    )
    assert confirmed.status_code == 200, confirmed.text
    # The old session no longer works after a reset.
    stale = client.get("/api/auth/me", headers={"Cookie": f"{settings.cookie_name}={session_token}"})
    assert stale.json()["data"]["user"] is None
    # The token cannot be reused.
    reuse = client.post(
        "/api/auth/password-reset/confirm",
        json={"token": token, "new_password": "thirdpassword123"},
    )
    assert reuse.status_code == 400


def test_sensitive_operations_have_their_own_rate_limit(client: TestClient, monkeypatch):
    ip = "198.51.100.99"
    monkeypatch.setattr(auth_service, "client_ip", lambda request: ip)
    monkeypatch.setattr(settings, "sensitive_rate_limit_max_requests", 2)
    monkeypatch.setattr(settings, "sensitive_rate_limit_window_seconds", 60)
    headers = login_session(client, "admin", TEST_ADMIN_PASSWORD)

    assert client.get("/api/admin/backups", headers=headers).status_code == 200
    assert client.get("/api/admin/backups", headers=headers).status_code == 200
    blocked = client.get("/api/admin/backups", headers=headers)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"
    # The general bucket for this IP is untouched by the sensitive bucket.
    assert client.get("/api/health").status_code == 200

    connection = sqlite3.connect(settings.sqlite_file_path)
    count = connection.execute(
        "SELECT COUNT(*) FROM rate_limit_event WHERE bucket_key = ?", (f"sensitive:{ip}",)
    ).fetchone()[0]
    connection.execute("DELETE FROM rate_limit_event WHERE bucket_key = ?", (f"sensitive:{ip}",))
    connection.commit()
    connection.close()
    assert count == 2


def test_restore_upload_limit_differs_from_normal_body_limit(client: TestClient):
    too_big = str(11 * 1024 * 1024)
    normal = client.post(
        "/api/health",
        headers={"Content-Length": too_big, "Content-Type": "application/json"},
        content=b"",
    )
    assert normal.status_code == 413
    assert normal.json()["error"]["code"] == "request_too_large"

    # The restore path accepts bodies above 10 MB; without auth it stops at 401.
    headers = login_session(client, "admin", TEST_ADMIN_PASSWORD)
    restore_headers = {**headers, "Content-Length": str(12 * 1024 * 1024)}
    restore = client.post("/api/admin/restore?confirm=true", headers=restore_headers)
    assert restore.status_code in (400, 422, 401)
    assert restore.status_code != 413


def test_settings_report_real_database_and_session_security(client: TestClient):
    response = client.get("/api/settings")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["data_management"]["database"] == "SQLite"
    assert data["data_management"]["backup_available"] is True
    assert "SQLite online backup" in data["data_management"]["backup_method"]
    assert data["data_management"]["legacy_json_export_available"] is False
    assert data["account_security"]["available"] is True
    assert data["account_security"]["cookie_secure"] is False
    assert "SQLite" in data["data_management"]["note"]


def test_sqlite_backup_list_includes_format_metadata(client: TestClient):
    headers = login_session(client, "admin", TEST_ADMIN_PASSWORD)
    created = client.post("/api/admin/backup", headers=headers)
    assert created.status_code == 200, created.text
    payload = created.json()["data"]
    assert payload["format"] == "sqlite"
    assert payload["metadata"]["integrity"] == "ok"
    listed = client.get("/api/admin/backups", headers=headers)
    assert listed.status_code == 200
    items = listed.json()["data"]["items"]
    match = next(item for item in items if item["name"] == payload["name"])
    assert match["format"] == "sqlite-online-backup"
    assert match["created_at"]

    # JSON export is PostgreSQL-only and must be refused on SQLite.
    refused = client.post("/api/admin/backup?format=json", headers=headers)
    assert refused.status_code == 400
    assert refused.json()["error"]["code"] == "invalid_parameter"


def test_pg_dump_validation_rejects_empty_file(tmp_path):
    empty = tmp_path / "empty.dump"
    empty.write_bytes(b"")
    with pytest.raises(ValueError, match="empty"):
        backup_service.validate_pg_dump_file(empty)


def test_session_endpoints_are_public_and_report_state(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "enforce_auth", True)
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["data"]["user"] is None
    # An anonymous logout has no session to revoke and must not report success.
    anonymous_logout = client.post("/api/auth/logout")
    assert anonymous_logout.status_code == 401, anonymous_logout.text
    assert anonymous_logout.json()["error"]["code"] == "unauthorized"
    # A protected endpoint still requires a session.
    assert client.get("/api/settings").status_code == 401


def test_logout_with_a_real_session_succeeds_and_revokes_it(client: TestClient, _ensure_test_admin):
    """A signed-in user can still sign out, and the session stops working."""
    headers = login_session(client, "admin", TEST_ADMIN_PASSWORD)
    logout = client.post("/api/auth/logout", headers=headers)
    assert logout.status_code == 200, logout.text
    assert logout.json()["data"]["logged_out"] is True
    cleared = " ".join(logout.headers.get_list("set-cookie")).lower()
    assert "max-age=0" in cleared
    # The old token no longer resolves to a user. /auth/me reports the
    # session state instead of failing, so it is the correct check here.
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200, me.text
    assert me.json()["data"]["user"] is None
