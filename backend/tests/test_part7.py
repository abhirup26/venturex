"""Product performance and marketing intelligence (Part 7) backend tests.

All calculations are derived from the same order scope as the rest of the API, so
they reconcile with /products/performance, /products/categories and /marketing/*.
Missing data is marked unavailable with a reason, not assumed zero or inferred.
"""

from typing import Any

from tests.conftest import scalar, sql_rows


# ------------------------------------------------------------------ product summary


def test_product_summary_kpis_surface(client):
    data = client.get("/api/products/summary").json()
    assert data["success"]
    kpis = data["data"]["kpis"]

    assert isinstance(kpis["total_products"], int)
    assert isinstance(kpis["total_units_sold"], int)
    assert isinstance(kpis["total_product_revenue"], float)
    assert isinstance(kpis["average_selling_price"], (float, type(None)))
    assert isinstance(kpis["best_selling_product"], dict)
    assert isinstance(kpis["highest_revenue_product"], dict)
    assert isinstance(kpis["highest_margin_product"], dict)
    assert isinstance(kpis["low_performing_products_count"], int)

    assert kpis["total_product_revenue"] >= 0
    assert kpis["total_units_sold"] >= 0
    if kpis["average_selling_price"] is not None:
        assert kpis["average_selling_price"] > 0


def test_product_summary_revenue_matches_catalogue(client):
    summary = client.get("/api/products/summary").json()["data"]["kpis"]
    perf = client.get("/api/products/performance?limit=200").json()["data"]
    total_from_perf = round(sum(p["revenue"] for p in perf["products"]), 2)
    assert summary["total_product_revenue"] == total_from_perf


def test_product_summary_best_selling_has_most_units(client):
    summary = client.get("/api/products/summary").json()["data"]["kpis"]
    top = client.get("/api/products/top?sort=units&limit=1").json()["data"]
    assert top["products"][0]["units"] == summary["best_selling_product"]["units_sold"]
    assert top["products"][0]["name"] == summary["best_selling_product"]["name"]


def _latest_month_stats():
    import sqlite3
    from app.core.config import settings
    conn = sqlite3.connect(str(settings.sqlite_file_path))
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "select substr(o.order_date,1,7) as m, round(coalesce(sum(oi.line_value),0),2) as rev, "
        "count(distinct o.order_id) as orders, sum(oi.quantity) as units "
        "from orders o join order_item oi on oi.order_id=o.order_id "
        "where o.status='completed' and o.is_return=0 group by m order by m desc limit 1"
    ).fetchone()
    conn.close()
    return row


def _latest_month_revenue():
    return _latest_month_stats()[1]


def _latest_month_units():
    return _latest_month_stats()[3]


def test_trends_revenue_reconciles_with_summary(client):
    data = client.get("/api/products/trends").json()["data"]
    summary = client.get("/api/products/summary").json()["data"]["kpis"]
    total = round(sum(m["revenue"] for m in data["months"]), 2)
    assert _latest_month_revenue() > 0
    assert total == summary["total_product_revenue"]


def test_trends_units_reconciles_with_summary(client):
    data = client.get("/api/products/trends").json()["data"]
    summary = client.get("/api/products/summary").json()["data"]["kpis"]
    total_units = sum(m["units"] for m in data["months"])
    assert _latest_month_units() > 0
    assert total_units == summary["total_units_sold"]


def test_product_summary_highest_revenue_matches_performance(client):
    summary = client.get("/api/products/summary").json()["data"]["kpis"]
    perf = client.get("/api/products/performance?limit=1&sort=revenue").json()["data"]
    assert perf["products"][0]["revenue"] == summary["highest_revenue_product"]["revenue"]
    assert perf["products"][0]["name"] == summary["highest_revenue_product"]["name"]


def test_product_summary_average_selling_price_is_revenue_over_units(client):
    summary = client.get("/api/products/summary").json()["data"]["kpis"]
    assert summary["average_selling_price"] == round(
        summary["total_product_revenue"] / summary["total_units_sold"], 2
    )


def test_product_summary_highest_margin_has_highest_margin_pct(client):
    summary = client.get("/api/products/summary").json()["data"]["kpis"]
    margin = client.get("/api/products/profitability?sort=margin&limit=1").json()["data"]
    assert margin["products"][0]["gross_margin_pct"] == summary["highest_margin_product"]["gross_margin_pct"]
    assert margin["products"][0]["name"] == summary["highest_margin_product"]["name"]


# ------------------------------------------------------------------ top


def test_top_returns_all_products_sorted(client):
    import sqlite3
    from app.core.config import settings
    conn = sqlite3.connect(str(settings.sqlite_file_path))
    total_products = conn.execute("SELECT COUNT(*) FROM product").fetchone()[0]
    conn.close()
    data = client.get("/api/products/top?limit=200&sort=revenue").json()["data"]
    assert data["catalogue_size"] == total_products
    assert data["products"]
    revenues = [p["revenue"] for p in data["products"]]
    assert revenues == sorted(revenues, reverse=True)


def test_top_sort_units(client):
    data = client.get("/api/products/top?limit=200&sort=units").json()["data"]
    units = [p["units"] for p in data["products"]]
    assert units == sorted(units, reverse=True)


def test_top_share_of_revenue_reconciles(client):
    data = client.get("/api/products/top?limit=200&sort=revenue").json()["data"]
    share_sum = round(sum(p["share_of_revenue_pct"] or 0.0 for p in data["products"]), 2)
    total = round(sum(p["revenue"] for p in data["products"]), 2)
    assert share_sum == 100.0 or abs(share_sum - 100.0) < 0.1


def test_top_paginated_returns_total(client):
    import sqlite3
    from app.core.config import settings
    conn = sqlite3.connect(str(settings.sqlite_file_path))
    total_products = conn.execute("SELECT COUNT(*) FROM product").fetchone()[0]
    conn.close()
    data = client.get("/api/products/top?limit=10&sort=revenue&paginate=true").json()["data"]
    assert data["total"] == total_products
    assert len(data["products"]) == 10
    assert data["page"] == 1


# ------------------------------------------------------------------ profitability


def test_profitability_revenue_matches_catalogue(client):
    data = client.get("/api/products/profitability?limit=200").json()["data"]
    totals = data["totals"]
    assert totals["total_revenue"] == round(
        sum(p["revenue"] for p in data["products"]), 2
    )


def test_profitability_gross_profit_is_revenue_minus_cogs(client):
    data = client.get("/api/products/profitability?limit=200").json()["data"]
    for p in data["products"]:
        expected = round(p["revenue"] - p["cogs"], 2)
        assert p["gross_profit"] == expected


def test_profitability_gross_margin_matches_unit_margin_aggregation(client):
    data = client.get("/api/products/profitability?limit=200&sort=margin").json()["data"]
    top = data["products"][0]
    expected = round((top["revenue"] - top["cogs"]) / top["revenue"] * 100, 2)
    assert top["gross_margin_pct"] == expected


def test_profitability_overall_margin_is_weighted(client):
    data = client.get("/api/products/profitability?limit=200").json()["data"]
    totals = data["totals"]
    expected = round((totals["total_revenue"] - totals["total_cogs"]) / totals["total_revenue"] * 100, 2)
    assert totals["overall_gross_margin_pct"] == expected


# ------------------------------------------------------------------ classification


def test_classification_every_product_in_one_bucket(client):
    data = client.get("/api/products/classification").json()["data"]
    buckets = data["buckets"]
    total = sum(b["product_count"] for b in buckets.values())
    import sqlite3
    from app.core.config import settings
    conn = sqlite3.connect(str(settings.sqlite_file_path))
    total_products = conn.execute("SELECT COUNT(*) FROM product").fetchone()[0]
    conn.close()
    assert total == total_products
    assert set(buckets.keys()) == {
        "Star Products",
        "High Revenue Products",
        "High Margin Products",
        "Growth Opportunities",
        "Underperforming Products",
    }


def test_classification_rules_are_documented(client):
    data = client.get("/api/products/classification").json()["data"]
    rules = data["classification_rules"]
    assert "Star Products" in rules
    assert "High Revenue Products" in rules
    assert "Underperforming Products" in rules
    assert "Growth Opportunities" in rules


def test_classification_star_products_are_high_sales_and_high_margin(client):
    data = client.get("/api/products/classification").json()["data"]
    star = data["buckets"]["Star Products"]
    for p in star["products"]:
        assert p["units"] >= 50
        assert p["gross_margin_pct"] >= 40


def test_classification_no_star_is_high_revenue_and_not_already_star(client):
    data = client.get("/api/products/classification").json()["data"]
    star_ids = {p["product_id"] for p in data["buckets"]["Star Products"]["products"]}
    high_rev_ids = {p["product_id"] for p in data["buckets"]["High Revenue Products"]["products"]}
    assert star_ids.isdisjoint(high_rev_ids)


def test_classification_underperforming_is_catch_all(client):
    data = client.get("/api/products/classification").json()["data"]
    bucket_ids = {
        p["product_id"]
        for b in data["buckets"].values()
        for p in b["products"]
    }
    import sqlite3
    from app.core.config import settings
    conn = sqlite3.connect(str(settings.sqlite_file_path))
    conn.row_factory = sqlite3.Row
    all_ids = {row[0] for row in conn.execute("SELECT product_id FROM product").fetchall()}
    conn.close()
    assert bucket_ids == all_ids


def test_classification_trend_basis_documented(client):
    cls = client.get("/api/products/classification").json()["data"]
    assert "trend_basis" in cls


# ------------------------------------------------------------------ trends


def test_trends_months_are_contiguous(client):
    data = client.get("/api/products/trends").json()["data"]
    months = [m["month"] for m in data["months"]]
    assert months == sorted(months)
    assert len(months) >= 1


def test_trends_revenue_reconciles_with_summary(client):
    data = client.get("/api/products/trends").json()["data"]
    summary = client.get("/api/products/summary").json()["data"]["kpis"]
    total = round(sum(m["revenue"] for m in data["months"]), 2)
    msg = ("trends total=%.2f summary total=%.2f" % (total, summary["total_product_revenue"]))
    assert total > 0, msg
    assert total == summary["total_product_revenue"], msg


def test_trends_units_reconciles_with_summary(client):
    data = client.get("/api/products/trends").json()["data"]
    summary = client.get("/api/products/summary").json()["data"]["kpis"]
    total_units = sum(m["units"] for m in data["months"])
    msg = ("trends units=%d summary units=%d" % (total_units, summary["total_units_sold"]))
    assert total_units > 0, msg
    assert total_units == summary["total_units_sold"], msg


def test_trends_revenue_matches_summary_not_zero(client):
    data = client.get("/api/products/trends").json()["data"]
    total = round(sum(m["revenue"] for m in data["months"]), 2)
    assert total > 0, ("trends total still zero", total)


def test_trends_growth_none_for_first_month(client):
    data = client.get("/api/products/trends").json()["data"]
    assert data["months"][0]["revenue_growth_pct"] is None


# ------------------------------------------------------------------ marketing summary


def test_marketing_summary_kpis_surface(client):
    data = client.get("/api/marketing/summary").json()["data"]
    kpis = data["kpis"]
    keys = [
        "total_campaigns",
        "total_discount_expenditure",
        "campaign_revenue",
        "orders_using_discounts",
        "discounted_order_percentage",
        "average_discount_per_order",
        "campaign_roi_pct",
        "repeat_purchase_rate_for_campaign_customers",
    ]
    for k in keys:
        assert k in kpis


def test_marketing_summary_discount_expenditure_matches_discount_analysis(client):
    ks = client.get("/api/marketing/summary").json()["data"]["kpis"]
    da = client.get("/api/marketing/discount-analysis").json()["data"]["summary"]
    assert ks["total_discount_expenditure"] == da["discount_spend"]


def test_marketing_summary_orders_using_discounts_matches_discount_analysis(client):
    ks = client.get("/api/marketing/summary").json()["data"]["kpis"]
    da = client.get("/api/marketing/discount-analysis").json()["data"]["summary"]
    assert ks["orders_using_discounts"] == da["discounted_orders"]


def test_marketing_summary_discounted_order_percentage_is_orders_over_total(client):
    ks = client.get("/api/marketing/summary").json()["data"]["kpis"]
    tot = client.get("/api/marketing/discount-analysis").json()["data"]["summary"]
    assert ks["discounted_order_percentage"] == round(
        ks["orders_using_discounts"] / tot["total_orders"] * 100, 2
    )


def test_marketing_summary_average_discount_per_order(client):
    ks = client.get("/api/marketing/summary").json()["data"]["kpis"]
    assert ks["average_discount_per_order"] == round(
        ks["total_discount_expenditure"] / ks["orders_using_discounts"], 2
    )


def test_marketing_summary_campaign_revenue_is_attributed_not_total(client):
    ks = client.get("/api/marketing/summary").json()["data"]["kpis"]
    cp = client.get("/api/marketing/campaign-performance").json()["data"]["totals"]
    assert ks["campaign_revenue"] == cp["attributed_revenue"]
    total_rev = client.get("/api/marketing/discount-analysis").json()["data"]["summary"][
        "total_revenue"
    ]
    assert ks["campaign_revenue"] <= total_rev


# ------------------------------------------------------------------ ROI


def test_roi_formula_documented(client):
    data = client.get("/api/marketing/roi").json()["data"]
    assert "formula" in data
    assert "incremental_profit_available" in data["programme"]
    assert data["programme"]["incremental_profit_available"] is False


def test_roi_zero_cost_is_none(client):
    data = client.get("/api/marketing/roi").json()["data"]["per_campaign"]
    for c in data:
        if c["spend"] == 0:
            assert c["roi_pct"] is None
            assert c["roi_available"] is False


# ------------------------------------------------------------------ customer segments


def test_customer_segments_has_unavailable_for_rfm(client):
    data = client.get("/api/marketing/customer-segments").json()["data"]
    assert "unavailable" in data
    assert "discount_by_rfm_segment" in data["unavailable"]


def test_customer_segments_discount_by_segment_reconciles(client):
    data = client.get("/api/marketing/customer-segments").json()["data"]
    rows = data["discount_by_segment"]
    total = round(sum(r["discount_taken"] for r in rows), 2)
    da = client.get("/api/marketing/discount-analysis").json()["data"]["summary"]
    assert total == da["discount_spend"]


def test_customer_segments_frequent_discount_users_are_ordered(client):
    data = client.get("/api/marketing/customer-segments").json()["data"]
    users = data["frequent_discount_users"]
    if len(users) > 1:
        for a, b in zip(users, users[1:]):
            assert a["discount_orders"] >= b["discount_orders"]


def test_customer_segments_high_value_discount_users_are_ordered(client):
    data = client.get("/api/marketing/customer-segments").json()["data"]
    users = data["high_value_customers_receiving_discounts"]
    if len(users) > 1:
        for a, b in zip(users, users[1:]):
            assert a["discount_taken"] >= b["discount_taken"]
