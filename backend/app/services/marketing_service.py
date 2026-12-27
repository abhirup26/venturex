"""
Marketing analytics: campaigns, discount analysis, campaign ROI and customer-segment
marketing connection.

ROI is only returned when both campaign cost (marketing_campaign.spend_inr) and
attributable revenue are available. It is *attributed* ROI, not incremental ROI:
the dataset has no hold-out group, so incremental lift is reported as unavailable
instead of estimated. Campaign-attributed revenue is kept separate from total
company revenue everywhere it appears.
"""

from typing import Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.metrics import return_on_spend_pct, roi_pct, safe_pct
from app.database.sa_models import (
    CampaignUsage,
    Customer,
    Discount,
    DiscountUsage,
    MarketingCampaign,
)
from app.services.filters import Filters
from app.services.scope import (
    cogs_by_order_subquery,
    data_range,
    discount_spend_from_scope,
    scope_subquery,
    totals_from_scope,
)

INCREMENTAL_LIFT_UNAVAILABLE = (
    "No control group in the dataset; causal lift cannot be isolated, so "
    "incremental profit is not reported."
)


def _usage_aggregate(filters: Filters):
    scope = scope_subquery(filters)
    return (
        select(
            CampaignUsage.campaign_id.label("campaign_id"),
            func.count(func.distinct(CampaignUsage.order_id)).label("orders"),
            func.coalesce(func.sum(CampaignUsage.conversion_value), 0.0).label("revenue"),
        )
        .select_from(CampaignUsage)
        .join(scope, scope.c.order_id == CampaignUsage.order_id)
        .group_by(CampaignUsage.campaign_id)
        .subquery("campaign_usage_agg")
    )


def _campaign_query(db: Session, filters: Filters):
    usage = _usage_aggregate(filters)
    stmt = (
        select(
            MarketingCampaign,
            func.coalesce(usage.c.orders, 0).label("orders"),
            func.coalesce(usage.c.revenue, 0.0).label("revenue"),
        )
        .select_from(MarketingCampaign)
        .outerjoin(usage, usage.c.campaign_id == MarketingCampaign.campaign_id)
    )
    if filters.city_id is not None:
        stmt = stmt.where(
            (MarketingCampaign.city_id == filters.city_id) | (MarketingCampaign.city_id.is_(None))
        )
    return stmt.order_by(MarketingCampaign.campaign_id)


def _serialize_campaign(campaign: MarketingCampaign, orders: int, revenue: float) -> Dict:
    spend = float(campaign.spend_inr or 0.0)
    attributed_revenue = float(revenue or 0.0)
    roi = roi_pct(attributed_revenue, spend)
    ros = return_on_spend_pct(attributed_revenue, spend)
    acquired = int(campaign.acquired_customers or 0)
    impressions = int(campaign.impressions or 0)
    clicks = int(campaign.clicks or 0)
    conversions = int(campaign.conversions or 0)
    return {
        "campaign_id": campaign.campaign_id,
        "name": campaign.name,
        "channel": campaign.channel,
        "city_id": campaign.city_id,
        "start_date": str(campaign.start_date)[:10],
        "end_date": str(campaign.end_date)[:10] if campaign.end_date else None,
        "is_active": bool(campaign.is_active),
        "budget": round(float(campaign.budget_inr or 0.0), 2),
        "spend": round(spend, 2),
        "impressions": impressions,
        "clicks": clicks,
        "conversions": conversions,
        "acquired_customers": acquired,
        "attributed_orders": int(orders or 0),
        "attributed_revenue": round(attributed_revenue, 2),
        "discount_cost": round(float(campaign.total_discount_cost or 0.0), 2),
        "roi_pct": round(roi, 2) if roi is not None else None,
        "roi_available": roi is not None,
        "roi_basis": "attributed revenue from campaign_usage vs campaign spend",
        "return_on_spend_pct": round(ros, 2) if ros is not None else None,
        "return_on_spend_available": ros is not None,
        "return_on_spend_basis": "attributed revenue / campaign spend (revenue-based return, not profit ROI)",
        "incremental_roi_pct": None,
        "incremental_roi_note": INCREMENTAL_LIFT_UNAVAILABLE,
        "cac": round(spend / acquired, 2) if acquired else None,
        "ctr_pct": round(safe_pct(clicks, impressions), 2) if impressions else None,
        "conversion_rate_pct": round(safe_pct(conversions, clicks), 2) if clicks else None,
        "available": spend > 0 and attributed_revenue > 0,
    }


def _campaign_totals(db: Session, filters: Filters) -> Dict:
    """Every campaign in the window plus the programme-level totals."""
    rows = db.execute(_campaign_query(db, filters)).all()
    campaigns_out = [_serialize_campaign(row[0], row.orders, row.revenue) for row in rows]
    return {
        "campaigns": campaigns_out,
        "count": len(campaigns_out),
        "spend": round(sum(campaign["spend"] for campaign in campaigns_out), 2),
        "attributed_revenue": round(
            sum(campaign["attributed_revenue"] for campaign in campaigns_out), 2
        ),
        "attributed_orders": sum(campaign["attributed_orders"] for campaign in campaigns_out),
        "acquired_customers": sum(campaign["acquired_customers"] for campaign in campaigns_out),
    }


def campaigns(db: Session, filters: Filters) -> Dict:
    effective = filters.with_dates(*data_range(db, filters))
    totals = _campaign_totals(db, effective)
    return {
        "period": {"start": effective.start_date.isoformat(), "end": effective.end_date.isoformat()},
        "campaigns": totals["campaigns"],
        "count": totals["count"],
        "note": "Attribution comes from campaign_usage rows tied to completed orders in the window.",
    }


def discount_analysis(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    scope = scope_subquery(effective)
    totals = totals_from_scope(db, scope)
    spend = discount_spend_from_scope(db, scope)
    cogs_by_order = cogs_by_order_subquery()

    rows = db.execute(
        select(
            Discount.discount_id,
            Discount.campaign_name,
            Discount.discount_type,
            Discount.value,
            func.count(scope.c.order_id),
            func.coalesce(func.sum(scope.c.order_value), 0.0),
            func.coalesce(func.sum(DiscountUsage.discount_applied), 0.0),
            func.coalesce(func.sum(cogs_by_order.c.cogs), 0.0),
        )
        .select_from(scope)
        .join(DiscountUsage, DiscountUsage.order_id == scope.c.order_id)
        .join(Discount, Discount.discount_id == DiscountUsage.discount_id)
        .outerjoin(cogs_by_order, cogs_by_order.c.order_id == scope.c.order_id)
        .group_by(
            Discount.discount_id,
            Discount.campaign_name,
            Discount.discount_type,
            Discount.value,
        )
        .order_by(func.coalesce(func.sum(scope.c.order_value), 0.0).desc())
    ).all()

    discount_rows: List[Dict] = []
    for discount_id, name, dtype, value, orders, revenue, discount_given, cogs in rows:
        revenue_value = float(revenue or 0.0)
        given_value = float(discount_given or 0.0)
        gross_profit = revenue_value - float(cogs or 0.0)
        discount_rows.append(
            {
                "discount_id": discount_id,
                "campaign_name": name,
                "discount_type": dtype,
                "value": float(value or 0.0),
                "orders": int(orders or 0),
                "revenue": round(revenue_value, 2),
                "discount_given": round(given_value, 2),
                "gross_profit": round(gross_profit, 2),
                "gross_margin_pct": round(safe_pct(gross_profit, revenue_value), 2)
                if revenue_value
                else None,
                "discount_as_pct_of_gross_revenue": round(
                    safe_pct(given_value, revenue_value + given_value), 2
                )
                if (revenue_value + given_value)
                else None,
            }
        )

    discounted_orders = sum(row["orders"] for row in discount_rows)
    discounted_revenue = sum(row["revenue"] for row in discount_rows)
    undiscounted_revenue = totals.revenue - discounted_revenue
    undiscounted_orders = totals.orders - discounted_orders

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "summary": {
            "total_revenue": round(totals.revenue, 2),
            "total_orders": totals.orders,
            "discount_spend": round(spend, 2),
            "discount_share_of_revenue_pct": round(safe_pct(spend, totals.revenue), 2)
            if totals.revenue
            else None,
            "discounted_orders": discounted_orders,
            "discounted_order_share_pct": round(safe_pct(discounted_orders, totals.orders), 2)
            if totals.orders
            else None,
            "discounted_revenue": round(discounted_revenue, 2),
            "aov_with_discount": round(discounted_revenue / discounted_orders, 2)
            if discounted_orders
            else None,
            "aov_without_discount": round(undiscounted_revenue / undiscounted_orders, 2)
            if undiscounted_orders
            else None,
        },
        "discounts": discount_rows,
        "definitions": {
            "discount_spend": "SUM(discount_usage.discount_applied) for completed, non-returned orders",
            "aov_with_discount": "discounted revenue / discounted orders",
        },
    }


def campaign_performance(db: Session, filters: Filters) -> Dict:
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    totals = _campaign_totals(db, effective)

    blended_roi = roi_pct(totals["attributed_revenue"], totals["spend"])
    campaign_rows = sorted(
        totals["campaigns"],
        key=lambda campaign: campaign["roi_pct"]
        if campaign["roi_pct"] is not None
        else float("-inf"),
        reverse=True,
    )

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "totals": {
            "campaigns": totals["count"],
            "spend": totals["spend"],
            "attributed_revenue": totals["attributed_revenue"],
            "attributed_orders": totals["attributed_orders"],
            "acquired_customers": totals["acquired_customers"],
            "blended_roi_pct": round(blended_roi, 2) if blended_roi is not None else None,
            "blended_cac": round(totals["spend"] / totals["acquired_customers"], 2)
            if totals["acquired_customers"]
            else None,
        },
        "campaigns": campaign_rows,
        "definitions": {
            "roi_pct": "(attributed revenue - spend) / spend * 100",
            "cac": "spend / acquired customers",
            "attribution": "orders joined through campaign_usage; last-touch style attribution in the demo data",
        },
    }


# ------------------------------------------------------------------- summary KPIs


def summary(db: Session, filters: Filters) -> Dict:
    """Marketing and discount KPI cards for the effective window.

    Customer-facing KPIs come from completed, non-returned orders. Campaign
    figures are attributed and are labelled as such rather than added to revenue.
    """
    effective = filters.with_dates(*data_range(db, filters))
    scope = scope_subquery(effective)
    totals = totals_from_scope(db, scope)
    spend = discount_spend_from_scope(db, scope)

    discounted_row = db.execute(
        select(
            func.count(func.distinct(scope.c.order_id)),
            func.coalesce(func.sum(scope.c.order_value), 0.0),
        )
        .select_from(scope)
        .join(DiscountUsage, DiscountUsage.order_id == scope.c.order_id)
    ).one()
    discounted_orders = int(discounted_row[0] or 0)
    discounted_revenue = float(discounted_row[1] or 0.0)

    campaign_totals = _campaign_totals(db, effective)
    blended_attributed_roi = roi_pct(
        campaign_totals["attributed_revenue"], campaign_totals["spend"]
    )

    return {
        "period": {"start": effective.start_date.isoformat(), "end": effective.end_date.isoformat()},
        "filters_applied": filters.applied(),
        "kpis": {
            "total_campaigns": campaign_totals["count"],
            "total_discount_expenditure": round(spend, 2),
            "campaign_revenue": campaign_totals["attributed_revenue"],
            "orders_using_discounts": discounted_orders,
            "discounted_order_percentage": round(safe_pct(discounted_orders, totals.orders), 2)
            if totals.orders
            else None,
            "average_discount_per_order": round(spend / discounted_orders, 2)
            if discounted_orders
            else None,
            "campaign_roi_pct": round(blended_attributed_roi, 2)
            if blended_attributed_roi is not None
            else None,
            "repeat_purchase_rate_for_campaign_customers": _repeat_rate_for_campaign_customers(
                db, effective
            ),
        },
        "totals": {
            "total_revenue": round(totals.revenue, 2),
            "total_orders": totals.orders,
            "discount_spend": round(spend, 2),
            "discounted_revenue": round(discounted_revenue, 2),
            "undiscounted_revenue": round(totals.revenue - discounted_revenue, 2),
            "undiscounted_orders": totals.orders - discounted_orders,
        },
        "definitions": {
            "total_campaigns": "count of marketing_campaign rows (active and inactive) in the window",
            "total_discount_expenditure": "SUM(discount_usage.discount_applied) for completed, non-returned orders",
            "campaign_revenue": "SUM(campaign_usage.conversion_value) for completed, non-returned orders; attributed, not total company revenue",
            "orders_using_discounts": "distinct completed, non-returned orders with a discount_usage row",
            "discounted_order_percentage": "orders_using_discounts / total_orders * 100",
            "average_discount_per_order": "total_discount_expenditure / orders_using_discounts",
            "campaign_roi_pct": "(campaign_revenue - campaign spend) / campaign spend * 100; null when spend is zero",
            "repeat_purchase_rate_for_campaign_customers": "campaign customers with 2+ completed orders / campaign customers; None when there are none",
            "revenue_basis": "company revenue comes from the order scope; campaign_revenue is attributed and must not be added to it",
        },
        "note": "Campaign ROI is attributed ROI based on campaign_usage rows. There is no control group, so incremental lift is unavailable and is not estimated.",
    }


# ------------------------------------------------------------------- ROI detail


def roi(db: Session, filters: Filters) -> Dict:
    """Documented ROI for the whole programme and per campaign.

        ROI (%) = (Incremental Profit - Campaign Cost) / Campaign Cost * 100

    Incremental profit needs a control group, which this dataset does not have,
    so it is reported as unavailable rather than estimated. Where only revenue and
    cost exist, return-on-spend is reported separately and labelled as a
    revenue-based return. Zero campaign cost yields null rather than infinity.
    """
    effective = filters.with_dates(*data_range(db, filters))
    totals = _campaign_totals(db, effective)

    programme_roi = roi_pct(totals["attributed_revenue"], totals["spend"])
    programme_ros = return_on_spend_pct(totals["attributed_revenue"], totals["spend"])

    per_campaign = sorted(
        totals["campaigns"],
        key=lambda campaign: campaign["roi_pct"]
        if campaign["roi_pct"] is not None
        else float("-inf"),
        reverse=True,
    )

    return {
        "period": {"start": effective.start_date.isoformat(), "end": effective.end_date.isoformat()},
        "formula": "ROI (%) = (Incremental Profit - Campaign Cost) / Campaign Cost * 100",
        "formula_note": INCREMENTAL_LIFT_UNAVAILABLE,
        "programme": {
            "campaign_cost": totals["spend"],
            "attributed_revenue": totals["attributed_revenue"],
            "incremental_profit": None,
            "incremental_profit_available": False,
            "roi_pct": round(programme_roi, 2) if programme_roi is not None else None,
            "roi_available": programme_roi is not None,
            "return_on_spend_pct": round(programme_ros, 2) if programme_ros is not None else None,
            "return_on_spend_available": programme_ros is not None,
        },
        "per_campaign": per_campaign,
        "unavailable": {
            "incremental_profit": INCREMENTAL_LIFT_UNAVAILABLE,
            "profit_roi": "Profit ROI requires incremental profit; it is therefore unavailable.",
            "zero_cost_handling": "Campaigns with zero cost return null for ROI instead of an infinite value.",
        },
        "definitions": {
            "roi_pct": "(attributed_revenue - spend) / spend * 100; null when spend is zero",
            "return_on_spend_pct": "attributed_revenue / spend * 100; revenue-based return, not profit ROI",
            "attribution": "attributed_revenue = SUM(campaign_usage.conversion_value) for completed, non-returned orders",
        },
        "note": "ROI is attributed ROI. It is reported separately from total company revenue.",
    }


# ------------------------------------------------------------------- customer-segment marketing connection


def _discount_users(db: Session, scope, order_by, limit: int) -> List[Dict]:
    """Customers who took discounts in the window, ranked by the caller."""
    rows = db.execute(
        select(
            Customer.customer_id,
            Customer.name,
            func.coalesce(func.sum(DiscountUsage.discount_applied), 0.0).label("discount_taken"),
            func.count(func.distinct(DiscountUsage.order_id)).label("discount_orders"),
        )
        .select_from(scope)
        .join(DiscountUsage, DiscountUsage.order_id == scope.c.order_id)
        .join(Customer, Customer.customer_id == scope.c.customer_id)
        .group_by(Customer.customer_id, Customer.name)
        .order_by(*order_by)
        .limit(limit)
    ).all()
    return [
        {
            "customer_id": row.customer_id,
            "name": row.name,
            "discount_taken": round(float(row.discount_taken or 0.0), 2),
            "discount_orders": int(row.discount_orders or 0),
        }
        for row in rows
    ]


def customer_segments(db: Session, filters: Filters) -> Dict:
    """Marketing behaviour broken down by stored customer segment.

    Available:
        - discount usage by stored segment (orders.customer_id -> customer.segment)
        - campaign engagement by stored segment (campaign_usage -> order -> customer)
        - repeat purchases among campaign customers
        - the customers behind discount usage, by frequency and by amount

    Unavailable:
        - discount usage by RFM segment: discount_usage and campaign_usage carry no
          customer column, so RFM cannot be joined directly. The stored segment is
          reported instead and RFM-segment spend is not inferred.
    """
    effective = filters.with_dates(*data_range(db, filters))
    scope = scope_subquery(effective)

    discount_rows = db.execute(
        select(
            Customer.segment,
            func.count(func.distinct(scope.c.order_id)).label("orders"),
            func.coalesce(func.sum(DiscountUsage.discount_applied), 0.0).label("discount_taken"),
            func.coalesce(func.sum(scope.c.order_value), 0.0).label("revenue"),
        )
        .select_from(scope)
        .join(DiscountUsage, DiscountUsage.order_id == scope.c.order_id)
        .join(Customer, Customer.customer_id == scope.c.customer_id)
        .where(Customer.segment.isnot(None))
        .group_by(Customer.segment)
        .order_by(func.coalesce(func.sum(DiscountUsage.discount_applied), 0.0).desc())
    ).all()

    total_discount_taken = sum(float(row.discount_taken or 0.0) for row in discount_rows)

    campaign_rows = db.execute(
        select(
            Customer.segment,
            func.count(func.distinct(CampaignUsage.order_id)).label("attributed_orders"),
            func.coalesce(func.sum(CampaignUsage.conversion_value), 0.0).label("attributed_revenue"),
            func.count(func.distinct(Customer.customer_id)).label("customers"),
        )
        .select_from(scope)
        .join(CampaignUsage, CampaignUsage.order_id == scope.c.order_id)
        .join(Customer, Customer.customer_id == scope.c.customer_id)
        .where(Customer.segment.isnot(None))
        .group_by(Customer.segment)
        .order_by(func.coalesce(func.sum(CampaignUsage.conversion_value), 0.0).desc())
    ).all()

    return {
        "period": {"start": effective.start_date.isoformat(), "end": effective.end_date.isoformat()},
        "discount_by_segment": [
            {
                "segment": row.segment,
                "orders_using_discounts": int(row.orders or 0),
                "discount_taken": round(float(row.discount_taken or 0.0), 2),
                "revenue": round(float(row.revenue or 0.0), 2),
                "share_of_discount_spend_pct": round(
                    safe_pct(float(row.discount_taken or 0.0), total_discount_taken), 2
                )
                if total_discount_taken
                else None,
            }
            for row in discount_rows
        ],
        "campaign_engagement_by_segment": [
            {
                "segment": row.segment,
                "customers": int(row.customers or 0),
                "attributed_orders": int(row.attributed_orders or 0),
                "attributed_revenue": round(float(row.attributed_revenue or 0.0), 2),
            }
            for row in campaign_rows
        ],
        "repeat_purchase_rate_for_campaign_customers": _repeat_rate_for_campaign_customers(
            db, effective
        ),
        "high_value_customers_receiving_discounts": _discount_users(
            db,
            scope,
            [func.coalesce(func.sum(DiscountUsage.discount_applied), 0.0).desc()],
            10,
        ),
        "frequent_discount_users": _discount_users(
            db,
            scope,
            [
                func.count(func.distinct(DiscountUsage.order_id)).desc(),
                func.coalesce(func.sum(DiscountUsage.discount_applied), 0.0).desc(),
            ],
            10,
        ),
        "unavailable": {
            "discount_by_rfm_segment": (
                "discount_usage and campaign_usage have no customer column, so RFM segment "
                "cannot be joined directly. The stored customer segment is reported instead."
            ),
        },
        "segment_basis": "stored customer.segment from the customer table; RFM segment is not used because the marketing tables do not carry a customer id.",
        "definitions": {
            "discount_taken": "SUM(discount_usage.discount_applied) for completed, non-returned orders",
            "campaign_engagement": "attributed orders and revenue via campaign_usage joined through orders.customer_id to customer.segment",
            "repeat_purchase_rate_for_campaign_customers": "campaign customers with 2+ completed orders / campaign customers",
        },
        "note": "Customer figures use the stored customer segment because the marketing tables do not link directly to RFM-segmented customers.",
    }


def _repeat_rate_for_campaign_customers(db: Session, filters: Filters) -> Optional[float]:
    """Repeat purchase rate among customers that appear in campaign_usage.

    Returns None when there are no campaign customers in the window.
    """
    scope = scope_subquery(filters)
    per_customer = db.execute(
        select(
            Customer.customer_id,
            func.count(func.distinct(CampaignUsage.order_id)).label("orders"),
        )
        .select_from(scope)
        .join(CampaignUsage, CampaignUsage.order_id == scope.c.order_id)
        .join(Customer, Customer.customer_id == scope.c.customer_id)
        .group_by(Customer.customer_id)
    ).all()

    if not per_customer:
        return None

    total = len(per_customer)
    repeat = sum(1 for row in per_customer if int(row.orders or 0) >= 2)
    return round(safe_pct(repeat, total), 2) if total else None
