"""Production hardening checks: cache/compression headers and schema indexes."""

from pathlib import Path

from alembic.script import ScriptDirectory
from alembic.config import Config
from fastapi.responses import HTMLResponse
from fastapi.testclient import TestClient

from app.database import sa_models
from app.main import FRONTEND_CSP, app
from tests.conftest import TEST_ADMIN_PASSWORD, login_session


def test_security_and_request_headers(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert response.headers["X-Request-ID"]
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Content-Security-Policy"] == "default-src 'none'; frame-ancestors 'none'"


def test_frontend_html_has_content_security_policy(client: TestClient):
    path = "/__test_frontend_csp"

    async def html():
        return HTMLResponse("<!doctype html><html><body>ok</body></html>")

    app.add_api_route(path, html, methods=["GET"], include_in_schema=False)
    try:
        response = client.get(path)
        assert response.status_code == 200
        assert response.headers["Content-Security-Policy"] == FRONTEND_CSP
    finally:
        app.router.routes = [
            route for route in app.router.routes if getattr(route, "path", None) != path
        ]


def test_last_super_admin_cannot_be_demoted(client: TestClient):
    from sqlalchemy.orm import Session

    from app.database.sa_models import User
    from app.database.session import engine

    headers = login_session(client, "admin", TEST_ADMIN_PASSWORD)
    users = client.get("/api/auth/users", headers=headers).json()["data"]["items"]
    target = next(user for user in users if user["username"] == "admin")

    # Other tests create extra super admins. Make the target the only active one
    # for this check, then restore the original flags.
    with Session(engine) as db:
        others = db.query(User).filter(
            User.role == "super_admin", User.id != target["id"], User.is_active == 1
        ).all()
        other_ids = [user.id for user in others]
        for user in others:
            user.is_active = 0
        db.commit()

    try:
        response = client.put(
            f"/api/auth/users/{target['id']}/role",
            headers=headers,
            json={"role": "viewer"},
        )
        assert response.status_code == 403, response.text
        assert response.json()["error"]["code"] == "forbidden"
        refreshed = client.get("/api/auth/users", headers=headers).json()["data"]["items"]
        still_super = next(user for user in refreshed if user["username"] == "admin")
        assert still_super["role"] == "super_admin"
    finally:
        with Session(engine) as db:
            for user in db.query(User).filter(User.id.in_(other_ids)).all():
                user.is_active = 1
            db.commit()


def test_large_api_response_is_gzip_compressed(client: TestClient):
    response = client.get("/api/products", headers={"Accept-Encoding": "gzip"})
    assert response.status_code == 200, response.text
    assert response.json()["success"] is True
    assert response.headers.get("content-encoding") == "gzip"


def test_migrations_have_single_head_and_core_indexes(client: TestClient):
    backend_root = Path(__file__).resolve().parents[1]
    config = Config(str(backend_root / "alembic.ini"))
    config.set_main_option("script_location", str(backend_root / "alembic"))
    script = ScriptDirectory.from_config(config)
    heads = script.get_heads()
    assert heads == ["f2b3c4d5e6a7"], heads

    revisions = {revision.revision for revision in script.walk_revisions()}
    assert "f2b3c4d5e6a7" in revisions


def test_core_model_indexes_are_declared():
    expected = {
        "orders": {"ix_orders_order_date", "ix_orders_status", "ix_orders_city_id", "ix_orders_customer_id"},
        "order_item": {"ix_order_item_order_id", "ix_order_item_product_id"},
        "customer": {"ix_customer_city_id"},
        "product": {"ix_product_category"},
        "expense": {"ix_expense_date"},
    }
    for table_name, names in expected.items():
        table = sa_models.Base.metadata.tables[table_name]
        declared = {index.name for index in table.indexes}
        assert names <= declared, (table_name, declared)
