"""Marketing endpoints: campaigns, discount analysis, campaign performance, summary, ROI and customer-segment marketing connection.

Campaign-attributed revenue is kept separate from total company revenue everywhere it appears.
ROI is attributed ROI only; there is no control group in the dataset, so incremental lift is
reported as unavailable rather than estimated.
"""

from typing import Any, Dict

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import envelope, get_db, get_filters
from app.services import marketing_service
from app.services.filters import Filters

router = APIRouter(prefix="/marketing", tags=["marketing"])


@router.get(
    "/summary",
    summary="Marketing summary",
    description=(
        "KPI cards for marketing and discounts: total campaigns, total discount expenditure, "
        "campaign revenue, orders using discounts, discounted order percentage, average discount "
        "per order, campaign ROI and repeat purchase rate for campaign customers. Campaign ROI is "
        "attributed ROI; it is reported separately from total company revenue."
    ),
)
def get_summary(
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(marketing_service.summary(db, filters), filters)


@router.get(
    "/campaigns",
    summary="Marketing campaigns",
    description=(
        "Campaigns with spend, impressions, clicks, conversions, attributed orders and revenue, "
        "discount cost and attributed ROI. ROI is null when spend or attributed revenue is missing."
    ),
)
def get_campaigns(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(marketing_service.campaigns(db, filters), filters)


@router.get(
    "/discount-analysis",
    summary="Discount analysis",
    description=(
        "Discount expenditure, discounted vs undiscounted orders and AOV, plus a per-discount "
        "breakdown of revenue, discount given and gross profit. Discount spend = "
        "SUM(discount_usage.discount_applied) for completed, non-returned orders."
    ),
)
def get_discount_analysis(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(marketing_service.discount_analysis(db, filters), filters)


@router.get(
    "/campaign-performance",
    summary="Campaign performance and ROI",
    description=(
        "Per-campaign ROI, CAC, CTR and conversion rate plus blended totals. ROI = "
        "(attributed revenue - spend) / spend * 100. Incremental ROI is returned as null "
        "because the dataset has no control group."
    ),
)
def get_campaign_performance(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(marketing_service.campaign_performance(db, filters), filters)


@router.get(
    "/roi",
    summary="Marketing ROI",
    description=(
        "Documented ROI for the programme and per campaign. ROI (%) = (Incremental Profit - "
        "Campaign Cost) / Campaign Cost * 100. Incremental profit is unavailable because there "
        "is no control group; return-on-spend (attributed revenue / spend) is reported separately "
        "and labelled as revenue-based return, not profit ROI. Zero-cost campaigns return None."
    ),
)
def get_roi(
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(marketing_service.roi(db, filters), filters)


@router.get(
    "/customer-segments",
    summary="Marketing by customer segment",
    description=(
        "Discount usage and campaign engagement broken down by the stored customer segment, "
        "repeat purchase rate among campaign customers, high-value customers receiving discounts "
        "and frequent discount users. RFM-segment marketing figures are unavailable because the "
        "marketing tables do not carry a customer id; the stored segment is used instead and that "
        "limitation is documented in the response."
    ),
)
def get_customer_segments(
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(marketing_service.customer_segments(db, filters), filters)
