"""
Legacy market expansion routes.

Kept for backward compatibility. They now return real calculated results from
the market scoring service instead of hardcoded demo figures.
"""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.services import market_service
from app.services.filters import Filters

router = APIRouter()


def _scored_rows(db: Session, filters: Filters, weights=None):
    result = market_service.compute_scores(db, filters, weights)
    return result


@router.get("/expansion/cities")
async def city_comparison(db: Session = Depends(get_db)) -> Dict[str, Any]:
    result = _scored_rows(db, Filters())
    cities = []
    for row in result.scored_cities:
        cities.append({
            "cityId": row.city_code,
            "name": row.city,
            "state": row.state,
            "populationEstimate": row.population_estimate,
            "existingCustomers": row.existing_customers,
            "existingOrders": row.existing_orders,
            "averageOrderValue": row.average_order_value,
            "orderGrowthRate": row.order_growth_rate,
            "estimatedDeliveryCostPerOrder": row.estimated_delivery_cost_per_order,
            "estimatedProfitability": row.estimated_profitability,
            "hasQuickbiteCenter": row.has_quickbite_center,
            "opportunityScore": row.opportunity_score,
            "rank": row.rank,
        })
    return {"cities": cities, "demo": False, "data_source": "SQLite orders and seeded city data"}


@router.get("/expansion/score")
async def opportunity_scoring(
    demand_potential: Optional[float] = Query(None),
    order_growth: Optional[float] = Query(None),
    revenue_potential: Optional[float] = Query(None),
    average_order_value: Optional[float] = Query(None),
    contribution_margin: Optional[float] = Query(None),
    competition_intensity: Optional[float] = Query(None),
    delivery_cost: Optional[float] = Query(None),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    supplied = {
        "demand_potential": demand_potential,
        "order_growth": order_growth,
        "revenue_potential": revenue_potential,
        "average_order_value": average_order_value,
        "contribution_margin": contribution_margin,
        "competition_intensity": competition_intensity,
        "delivery_cost": delivery_cost,
    }
    weights = {k: v for k, v in supplied.items() if v is not None}
    result = _scored_rows(db, Filters(), weights or None)
    return {
        "weights": result.weights,
        "total_weight": result.total_weight,
        "scoredCities": [
            {"cityId": r.city_code, "name": r.city, "opportunityScore": r.opportunity_score, "rank": r.rank}
            for r in result.scored_cities
        ],
        "demo": False,
    }


@router.get("/expansion/recommendations")
async def expansion_recommendations(db: Session = Depends(get_db)) -> Dict[str, Any]:
    result = _scored_rows(db, Filters())
    recommendations = []
    for row in result.scored_cities[:3]:
        strengths = []
        if row.order_growth_rate is not None:
            strengths.append(f"order growth {row.order_growth_rate:.1f}%")
        if row.gross_margin_pct is not None:
            strengths.append(f"gross margin {row.gross_margin_pct:.1f}%")
        recommendations.append({
            "city": row.city,
            "score": row.opportunity_score,
            "reason": "Top-ranked by the weighted opportunity score"
            + (f" ({', '.join(strengths)})" if strengths else "") + ".",
            "risk": "Opportunity scores are provisional and based on internal performance data plus seeded demo figures.",
            "investment": "N/A",
            "breakeven": "N/A",
        })
    return {"recommendations": recommendations, "demo": False}
