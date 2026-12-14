"""
Market expansion router.

City comparison, opportunity scoring, and expansion recommendations.
Wired to analytics in a later phase.
"""

from typing import Optional

from fastapi import APIRouter, Query

router = APIRouter()


@router.get("/expansion/cities")
async def city_comparison():
    return {
        "cities": [
            {"cityId": "CITY-004", "name": "Bangalore", "state": "Karnataka", "populationEstimate": 8450000, "existingCustomers": 190, "existingOrders": 1120, "averageOrderValue": 205.0, "orderGrowthRate": 14.3, "estimatedDeliveryCostPerOrder": 52.0, "estimatedProfitability": 22.6, "hasQuickbiteCenter": False, "opportunityScore": 78.4, "rank": 1},
            {"cityId": "CITY-005", "name": "Hyderabad", "state": "Telangana", "populationEstimate": 6900000, "existingCustomers": 145, "existingOrders": 860, "averageOrderValue": 198.0, "orderGrowthRate": 11.8, "estimatedDeliveryCostPerOrder": 48.0, "estimatedProfitability": 24.1, "hasQuickbiteCenter": False, "opportunityScore": 74.9, "rank": 2},
            {"cityId": "CITY-006", "name": "Ahmedabad", "state": "Gujarat", "populationEstimate": 5600000, "existingCustomers": 95, "existingOrders": 540, "averageOrderValue": 185.0, "orderGrowthRate": 9.2, "estimatedDeliveryCostPerOrder": 42.0, "estimatedProfitability": 26.8, "hasQuickbiteCenter": False, "opportunityScore": 71.6, "rank": 3},
        ],
        "demo": True,
    }


@router.get("/expansion/score")
async def opportunity_scoring(weights: Optional[dict] = None):
    return {
        "weights": {"existingDemand": 25, "orderGrowth": 20, "averageOrderValue": 15, "deliveryCost": 10, "competition": 15, "profitability": 10, "marketSize": 5},
        "scoredCities": [
            {"cityId": "CITY-004", "name": "Bangalore", "opportunityScore": 78.4, "rank": 1},
            {"cityId": "CITY-005", "name": "Hyderabad", "opportunityScore": 74.9, "rank": 2},
            {"cityId": "CITY-006", "name": "Ahmedabad", "opportunityScore": 71.6, "rank": 3},
        ],
        "demo": True,
    }


@router.get("/expansion/recommendations")
async def expansion_recommendations():
    return {
        "recommendations": [
            {"city": "Bangalore", "score": 78.4, "reason": "Highest growth rate (14.3%), good delivery economics, and relatively lower existing demand saturation make it the strongest expansion candidate.", "risk": "Growing competition in the tech-hub area and traffic congestion during peak hours could increase delivery time and cost.", "investment": "INR 1.8-2.2 Cr for first 3 hubs + marketing", "breakeven": "~9-11 months at current growth trajectory"},
            {"city": "Hyderabad", "score": 74.9, "reason": "Strong profitability (24.1%), low delivery cost, and solid growth (11.8%) with limited existing QuickBite presence — a blue-ocean opportunity.", "risk": "Smaller existing customer base means slower initial revenue ramp; need to invest in brand awareness and customer acquisition.", "investment": "INR 1.4-1.8 Cr for 2 hubs + local marketing", "breakeven": "~10-13 months"},
            {"city": "Ahmedabad", "score": 71.6, "reason": "Lowest delivery cost (INR 42) and highest margin (26.8%) among compared cities. Strong unit economics with modest existing demand.", "risk": "Smaller population base (5.6M) and slower growth (9.2%) limit ceiling. Demand may be seasonally variable.", "investment": "INR 1.0-1.4 Cr for 1-2 hubs + marketing", "breakeven": "~8-10 months given strong margins"},
        ],
        "demo": True,
    }
