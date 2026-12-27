"""Customer endpoints: directory, summary, segments, top spenders and retention.

Part 6 adds the RFM, cohort, lifetime-value, churn-risk and recommendation
endpoints. The Part 3 handlers keep their existing response keys; the new
figures are additive, so no earlier consumer breaks.
"""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import Pagination, envelope, get_db, get_filters, get_pagination
from app.core.errors import NotFoundError
from app.services import customer_intel_service, customer_service
from app.services.filters import Filters

router = APIRouter(prefix="/customers", tags=["customers"])


class CustomerProfileUpdate(BaseModel):
    name: str
    email: str
    city_id: int


class CustomerNoteCreate(BaseModel):
    author: Optional[str] = "Analyst"
    note: str


class CustomerTagCreate(BaseModel):
    tag: str


@router.get(
    "",
    summary="Customer directory",
    description=(
        "Paginated customers with their activity inside the filtered window (orders, revenue, "
        "AOV, last order). Customers with no orders in the window are still listed with zeros."
    ),
)
def list_customers(
    q: Optional[str] = Query(
        None, description="Case-insensitive search on customer id, name or email."
    ),
    rfm_segment: Optional[str] = Query(
        None,
        description="Filter by the computed RFM segment, e.g. 'Champions'. Applied after scoring.",
    ),
    sort: str = Query(
        "revenue",
        description="Sort order: revenue, orders, recency, name, signup or rfm_score.",
        pattern="^(revenue|orders|recency|name|signup|rfm_score)$",
    ),
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
    pagination: Pagination = Depends(get_pagination),
) -> Dict[str, Any]:
    return envelope(
        customer_intel_service.list_customers(
            db, filters, pagination, q, rfm_segment, sort
        ),
        filters,
    )


@router.get(
    "/summary",
    summary="Customer summary",
    description=(
        "Total customers, active customers, new customers, repeat purchase rate, retention "
        "rate and average spend. Active = at least one completed, non-returned order in the "
        "window. Retention names its baseline in 'retention_basis' (the equal-length window "
        "before the selection, or its first half when the dataset has no earlier data)."
    ),
)
def get_summary(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    payload = customer_service.summary(db, filters)
    payload.update(customer_intel_service.summary_extras(db, filters))
    return envelope(payload, filters)


@router.get(
    "/segments",
    summary="RFM customer segments",
    description="Customers, revenue, orders, repeat rate and revenue share per RFM segment.",
)
def get_segments(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    payload = customer_service.segments(db, filters)
    rfm_data = customer_intel_service.rfm(db, filters)
    payload["rfm_segments"] = rfm_data["segments"]
    payload["rfm_cohort_size"] = rfm_data["cohort_size"]
    payload["rfm_basis"] = rfm_data["basis"]
    payload["segment_definitions"] = rfm_data["segment_definitions"]
    payload["note"] = (
        "'segments' is the stored customer.segment RFM snapshot (Part 2 seed); scores are recomputed from current order data. "
        "'rfm_segments' is recomputed for the selected window by /customers/rfm and is what "
        "the Customer Intelligence page displays."
    )
    return envelope(payload, filters)


@router.get(
    "/top",
    summary="Top customers by revenue",
    description="Highest-spending customers in the filtered window with orders, AOV and last order date.",
)
def get_top(
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(customer_service.top_customers(db, filters, limit), filters)


@router.get(
    "/retention",
    summary="Customer retention",
    description=(
        "Retention versus the baseline named in 'basis' — the equal-length window before the "
        "selection, or its first half when the dataset has no earlier data — plus "
        "month-over-month retention for every month in the window. Retention = customers "
        "active in both windows / customers active in the baseline window. null only when no "
        "comparable period has active customers."
    ),
)
def get_retention(
    include_months: bool = Query(True, description="Include the month-over-month table."),
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(customer_service.retention(db, filters, include_months), filters)


@router.get(
    "/rfm",
    summary="RFM segmentation",
    description=(
        "Recency/frequency/monetary scoring (1-5 rank percentiles with tie and small-sample "
        "safeguards), the nine named segments, revenue per segment, score distributions and "
        "the recency x frequency matrix."
    ),
)
def get_rfm(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(customer_intel_service.rfm(db, filters), filters)


@router.get(
    "/cohorts",
    summary="Monthly cohort retention",
    description=(
        "Cohorts are customers grouped by the month of their first completed order inside the "
        "window; each row tracks the share of the cohort ordering again in later months."
    ),
)
def get_cohorts(
    max_periods: int = Query(12, ge=1, le=24, description="Months tracked per cohort."),
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(customer_intel_service.cohorts(db, filters, max_periods), filters)


@router.get(
    "/clv",
    summary="Customer lifetime value",
    description=(
        "Historical CLV from observed revenue across all recorded orders, plus a clearly "
        "labelled arithmetic 12-month projection that is not a validated model."
    ),
)
def get_clv(
    limit: int = Query(10, ge=1, le=100, description="Top customers to return."),
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    return envelope(customer_intel_service.clv(db, filters, limit), filters)


@router.get(
    "/churn-risk",
    summary="Rule-based inactivity risk",
    description=(
        "Transparent rule-based risk bands (Low/Medium/High) from days since last order, "
        "frequency change inside the window and previous-window activity. Not a machine-"
        "learning churn model."
    ),
)
def get_churn_risk(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(customer_intel_service.churn_risk(db, filters), filters)


@router.get(
    "/recommendations",
    summary="Customer recommendations",
    description=(
        "Segment-targeted recommendations with the supporting metric, suggested action and "
        "business objective. No revenue uplift is estimated."
    ),
)
def get_recommendations(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(customer_intel_service.recommendations(db, filters), filters)


@router.patch(
    "/{customer_id}",
    summary="Edit customer profile",
    description=(
        "Update editable contact fields (name, email, city). Calculated RFM scores, "
        "segments and purchase history are preserved."
    ),
)
def update_customer(
    customer_id: str,
    request: CustomerProfileUpdate,
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    customer_intel_service.update_customer_profile(
        db,
        customer_id,
        name=request.name,
        email=request.email,
        city_id=request.city_id,
    )
    payload = customer_intel_service.profile(db, customer_id, filters)
    if not payload:
        raise NotFoundError(
            "Unknown customer_id '{}'.".format(customer_id),
            details={"field": "customer_id"},
        )
    return envelope(payload, filters)


@router.post(
    "/{customer_id}/notes",
    summary="Add customer note",
)
def create_customer_note(
    customer_id: str,
    request: CustomerNoteCreate,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return envelope(
        customer_intel_service.add_customer_note(
            db, customer_id, request.author, request.note
        )
    )


@router.delete(
    "/{customer_id}/notes/{note_id}",
    summary="Delete customer note",
)
def remove_customer_note(
    customer_id: str,
    note_id: int,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return envelope(
        customer_intel_service.delete_customer_note(db, customer_id, note_id)
    )


@router.post(
    "/{customer_id}/tags",
    summary="Add customer tag",
)
def create_customer_tag(
    customer_id: str,
    request: CustomerTagCreate,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return envelope(customer_intel_service.add_customer_tag(db, customer_id, request.tag))


@router.delete(
    "/{customer_id}/tags/{tag_id}",
    summary="Delete customer tag",
)
def remove_customer_tag(
    customer_id: str,
    tag_id: int,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return envelope(customer_intel_service.delete_customer_tag(db, customer_id, tag_id))


# Registered last so it cannot shadow the static paths above.
@router.get(
    "/{customer_id}",
    summary="Customer profile",
    description=(
        "Profile, RFM scores, lifetime value, inactivity-risk explanation and purchase "
        "history for one customer from the synthetic demo dataset."
    ),
)
def get_customer(
    customer_id: str,
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
) -> Dict[str, Any]:
    payload = customer_intel_service.profile(db, customer_id, filters)
    if not payload:
        raise NotFoundError(
            "Unknown customer_id '{}'.".format(customer_id),
            details={"field": "customer_id"},
        )
    return envelope(payload, filters)
