"""Production hardening checks: cache/compression headers and schema indexes."""

from pathlib import Path

from alembic.script import ScriptDirectory
from alembic.config import Config
from fastapi.testclient import TestClient

from app.database import sa_models


def test_security_and_request_headers(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert response.headers["X-Request-ID"]
    assert response.headers["Cache-Control"] == "no-store"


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
