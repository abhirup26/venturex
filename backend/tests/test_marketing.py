"""Marketing: discount spend, campaign attribution and ROI."""

from tests.conftest import scalar


def test_discount_spend_matches_sql(client, sqlite_db):
    data = client.get("/api/marketing/discount-analysis").json()["data"]
    expected = float(
        scalar(
            sqlite_db,
            "SELECT ROUND(COALESCE(SUM(du.discount_applied), 0), 2) FROM discount_usage du "
            "JOIN orders o ON o.order_id = du.order_id "
            "WHERE o.status = 'completed' AND o.is_return = 0",
        )
    )
    assert data["summary"]["discount_spend"] == expected
    assert len(data["discounts"]) == 8


def test_discount_breakdown_reconciles(client):
    data = client.get("/api/marketing/discount-analysis").json()["data"]
    total_orders = sum(row["orders"] for row in data["discounts"])
    total_revenue = round(sum(row["revenue"] for row in data["discounts"]), 2)
    assert total_orders == data["summary"]["discounted_orders"]
    assert total_revenue == data["summary"]["discounted_revenue"]


def test_campaigns_and_roi(client, sqlite_db):
    data = client.get("/api/marketing/campaigns").json()["data"]
    campaigns = data["campaigns"]
    assert len(campaigns) == int(scalar(sqlite_db, "SELECT COUNT(*) FROM marketing_campaign"))

    campaign = campaigns[0]
    if campaign["spend"] > 0:
        expected = round(
            (campaign["attributed_revenue"] - campaign["spend"]) / campaign["spend"] * 100, 2
        )
        assert campaign["roi_pct"] == expected
    else:
        assert campaign["roi_pct"] is None

    assert all(item["incremental_roi_pct"] is None for item in campaigns)


def test_campaign_performance_totals_reconcile(client):
    data = client.get("/api/marketing/campaign-performance").json()["data"]
    totals = data["totals"]
    assert totals["spend"] == round(sum(item["spend"] for item in data["campaigns"]), 2)
    assert totals["attributed_revenue"] == round(
        sum(item["attributed_revenue"] for item in data["campaigns"]), 2
    )
    rois = [item["roi_pct"] for item in data["campaigns"] if item["roi_pct"] is not None]
    assert rois == sorted(rois, reverse=True)


def test_campaign_attribution_matches_sql(client, sqlite_db):
    data = client.get("/api/marketing/campaigns").json()["data"]
    for campaign in data["campaigns"]:
        expected = float(
            scalar(
                sqlite_db,
                "SELECT ROUND(COALESCE(SUM(cu.conversion_value), 0), 2) FROM campaign_usage cu "
                "JOIN orders o ON o.order_id = cu.order_id "
                "WHERE o.status = 'completed' AND o.is_return = 0 AND cu.campaign_id = ?",
                (campaign["campaign_id"],),
            )
        )
        assert campaign["attributed_revenue"] == expected
