"""Product catalogue, category performance and low-performer detection."""

from tests.conftest import scalar


def test_product_catalogue_pagination(client, sqlite_db):
    body = client.get("/api/products?page=1&limit=10").json()["data"]
    assert len(body["products"]) == 10
    assert body["pagination"]["total"] == int(scalar(sqlite_db, "SELECT COUNT(*) FROM product"))


def test_product_performance_is_sorted(client):
    data = client.get("/api/products/performance?limit=5").json()["data"]
    revenues = [product["revenue"] for product in data["products"]]
    assert revenues == sorted(revenues, reverse=True)
    assert all(product["gross_margin_pct"] is not None for product in data["products"])


def test_categories_match_sql(client, sqlite_db):
    data = client.get("/api/products/categories").json()["data"]
    categories = data["categories"]
    assert len(categories) == 11
    total = round(sum(category["revenue"] for category in categories), 2)
    expected = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(COALESCE(SUM(oi.line_value), 0), 2) FROM order_item oi "
            "JOIN orders o ON o.order_id = oi.order_id "
            "WHERE o.status = 'completed' AND o.is_return = 0",
        )
    )
    assert total == expected


def test_low_performing_products_have_reasons(client):
    data = client.get("/api/products/low-performing?limit=10").json()["data"]
    for product in data["products"]:
        assert product["reasons"]
    assert data["criteria"]["margin_threshold_pct"] == 20


def test_product_category_filter(client):
    data = client.get("/api/products?category=Pizzas&limit=50").json()["data"]
    assert data["products"]
    assert all(product["category"] == "Pizzas" for product in data["products"])
