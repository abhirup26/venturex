"""Finance endpoints (P&L, profitability, monthly operating expenses).

Note: these replace the earlier hardcoded ``/api/financial/*`` placeholders.
The canonical Part 3 paths are under ``/api/finance``.
"""

from typing import Any, Dict

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import envelope, get_db, get_filters
from app.schemas.finance import (
    BreakEvenRequest,
    BreakEvenResponse,
    ExpensesByCategoryResponse,
    CityProfitabilityResponse,
    InsightsResponse,
    ProfitabilityBreakdownResponse,
    ScenarioRequest,
    ScenarioResponse,
)
from app.services import finance_service
from app.services.filters import Filters

router = APIRouter(prefix="/finance", tags=["finance"])


@router.get(
    "/summary",
    summary="Financial summary",
    description=(
        "Revenue, COGS, gross profit and margin, delivery cost, contribution profit and margin, "
        "operating expenses (fixed/variable), net profit and net margin, with an expense-category "
        "breakdown. Definitions are included in the response.\n\n"
        "Operating expenses only exist for the period covered by the expense table. When that does "
        "not overlap the requested window, `expense_data_status` is `unavailable` and "
        "`operating_expenses`, `net_profit` and `net_margin_pct` are `null` — zero is never assumed. "
        "Partial overlap returns recorded expenses with `expense_data_status: partial` and a coverage "
        "percentage."
    ),
)
def get_summary(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(finance_service.summary(db, filters), filters)


@router.get(
    "/profitability",
    summary="Monthly profitability",
    description=(
        "Month-by-month revenue, COGS, gross profit, gross margin, operating expenses and net "
        "profit. Months without operating-expense coverage report null expenses and null net profit "
        "(see `expense_data_status` and `expense_coverage_pct`). Delivery cost is reported in the "
        "summary, not subtracted again here."
    ),
)
def get_profitability(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(finance_service.profitability(db, filters), filters)


@router.get(
    "/monthly-expenses",
    summary="Monthly operating expenses",
    description=(
        "Operating expenses grouped by month and category with a fixed/variable split. "
        "Expense coverage dates are included so gaps are visible rather than hidden."
    ),
)
def get_monthly_expenses(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(finance_service.monthly_expenses(db, filters), filters)


# ------------------------------------------------------------------- Part 8 endpoints

@router.get(
    "/profitability-breakdown",
    summary="Full P&L breakdown",
    description=(
        "Gross sales, discounts, refunds, net revenue, COGS, gross profit, contribution profit, "
        "operating expenses, operating result and net profit, with every intermediate line labelled. "
        "Refunds are excluded from net revenue and shown for transparency; discounts are shown between "
        "gross sales and net revenue and are not subtracted twice."
    ),
)
def get_profitability_breakdown(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(finance_service.profitability_breakdown(db, filters), filters)


@router.get(
    "/expenses-by-category",
    summary="Operating expenses by category",
    description=(
        "Operating expenses grouped by category with a fixed/variable split, share of total and "
        "expense-coverage status. Expense records have no city link, so this endpoint does not support "
        "city filtering."
    ),
)
def get_expenses_by_category(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(finance_service.expenses_by_category_endpoint(db, filters), filters)


@router.get(
    "/city-profitability",
    summary="City profitability",
    description=(
        "Per-city revenue, COGS, delivery cost, contribution profit and contribution margin, ranked "
        "by contribution profit. Operating expenses are not allocated to cities (expense records have no "
        "city link), so operating result is not reliably calculable per city and is null."
    ),
)
def get_city_profitability(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(finance_service.city_profitability(db, filters), filters)


@router.get(
    "/break-even",
    summary="Break-even analysis",
    description=(
        "Break-even from user-adjusted assumptions (query parameters): average order value, "
        "variable cost per order, fixed costs and expected monthly orders. Returns the current "
        "estimated break-even point, sales versus break-even sales and surplus or shortfall. Zero "
        "or negative contribution margin is handled safely. Scenario estimate, not an accounting result."
    ),
)
def get_break_even(
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
    average_order_value: float = Query(..., gt=0, examples=[614.64]),
    variable_cost_per_order: float = Query(..., ge=0, examples=[328.0]),
    fixed_costs: float = Query(..., ge=0, examples=[0.0]),
    expected_monthly_orders: int = Query(..., ge=0, examples=[1200]),
) -> Dict[str, Any]:
    return envelope(
        finance_service.break_even(
            db,
            filters,
            average_order_value,
            variable_cost_per_order,
            fixed_costs,
            expected_monthly_orders,
        ),
        filters,
    )


@router.post(
    "/scenario",
    summary="Scenario simulator",
    description=(
        "Interactive scenario simulator. Adjust selling price, order volume, delivery cost, discount "
        "and operating expense percentages and see the estimated impact on revenue, gross profit, "
        "contribution profit, contribution margin and break-even orders. COGS is held at the baseline "
        "because product costs are not changed by these levers. Scenario estimate, not a forecast."
    ),
)
def post_scenario(
    db: Session = Depends(get_db),
    filters: Filters = Depends(get_filters),
    body: ScenarioRequest = Body(..., examples=[{
        "selling_price_pct": 1.0,
        "order_volume_pct": 1.0,
        "delivery_cost_pct": 1.0,
        "discount_pct": 1.0,
        "operating_expense_pct": 1.0,
    }]),
) -> Dict[str, Any]:
    return envelope(
        finance_service.scenario(
            db,
            filters,
            body.selling_price_pct,
            body.order_volume_pct,
            body.delivery_cost_pct,
            body.discount_pct,
            body.operating_expense_pct,
        ),
        filters,
    )


@router.get(
    "/insights",
    summary="Financial health insights",
    description=(
        "Recommendations generated from actual calculations: observation, supporting metric, business "
        "implication, suggested action and priority. Rules that cannot be evaluated (for example, no "
        "prior period to compare) are skipped rather than estimated."
    ),
)
def get_insights(
    db: Session = Depends(get_db), filters: Filters = Depends(get_filters)
) -> Dict[str, Any]:
    return envelope(finance_service.finance_insights(db, filters), filters)
