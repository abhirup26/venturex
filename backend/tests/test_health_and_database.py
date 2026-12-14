"""Database connection / health checks and schema presence."""

from app.core.config import settings
from app.database.session import check_database
from tests.conftest import scalar


def test_health_reports_connected_database(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["status"] == "ok"
    assert body["database"] == "connected"


def test_database_file_and_connection():
    assert settings.sqlite_file_path.exists()
    assert check_database() is None


def test_part_2_tables_are_present(sqlite_db):
    tables = {
        row["name"]
        for row in sqlite_db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    }
    expected = {
        "city",
        "customer",
        "product",
        "orders",
        "order_item",
        "payment",
        "discount",
        "discount_usage",
        "delivery",
        "expense",
        "competitor",
        "marketing_campaign",
        "campaign_usage",
    }
    assert expected.issubset(tables)


def test_database_is_not_empty(sqlite_db):
    assert scalar(sqlite_db, "SELECT COUNT(*) FROM orders") > 0
    assert scalar(sqlite_db, "SELECT COUNT(*) FROM customer") > 0
    assert scalar(sqlite_db, "SELECT COUNT(*) FROM product") > 0


def test_openapi_and_docs_are_available(client):
    docs = client.get("/docs")
    assert docs.status_code == 200
    schema = client.get("/openapi.json").json()
    paths = schema["paths"]
    for path in [
        "/api/overview/kpis",
        "/api/revenue/summary",
        "/api/customers/summary",
        "/api/products/performance",
        "/api/marketing/campaigns",
        "/api/finance/summary",
        "/api/cities/performance",
    ]:
        assert path in paths
