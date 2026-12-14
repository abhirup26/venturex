"""City endpoints: directory, performance and comparison."""

from typing import Any, Dict

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import envelope, get_db, get_filters
from app.services import city_service
from app.services.filters import Filters

router = APIRouter(prefix="/cities", tags=["cities"])


@router.get(
    "",
    summary="City directory",
    description=(
        "Cities with population, centre flag and counts of customers, completed orders and "
        "competitors. Accepts the shared date/city/category filters."
    ),
)
def list_cities(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(city_service.list_cities(db, filters), filters)


@router.get(
    "/performance",
    summary="City performance",
    description=(
        "Per-city revenue, orders, AOV, customers, COGS, gross profit and margin, delivery cost "
        "and time, cancellation rate and revenue growth versus the previous equal-length window."
    ),
)
def get_performance(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(city_service.performance(db, filters), filters)


@router.get(
    "/comparison",
    summary="City comparison",
    description=(
        "City performance with ranks (1 = best) for revenue, AOV, gross margin and growth, plus "
        "each city's revenue and AOV versus the cross-city average."
    ),
)
def get_comparison(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(city_service.comparison(db, filters), filters)
