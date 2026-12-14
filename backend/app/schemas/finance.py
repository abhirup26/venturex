"""
Part 8 finance request/response schemas.

Break-even and scenario accept user-adjusted assumptions and return
scenario estimates, never actual accounting results.
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class BreakEvenRequest(BaseModel):
    average_order_value: float = Field(
        ..., gt=0, examples=[614.64], description="Average revenue per order (INR)."
    )
    variable_cost_per_order: float = Field(
        ..., ge=0, examples=[328.0], description="Average variable cost per order (INR)."
    )
    fixed_costs: float = Field(
        ..., ge=0, examples=[0.0], description="Monthly fixed costs (INR)."
    )
    expected_monthly_orders: int = Field(
        ..., ge=0, examples=[1200], description="Expected monthly order volume."
    )


class BreakEvenResponse(BaseModel):
    baseline: Dict[str, Any] = Field(
        ...,
        description="The assumptions used for this estimate.",
        examples=[
            {
                "average_order_value": 614.64,
                "variable_cost_per_order": 328.0,
                "fixed_costs": 0.0,
                "expected_monthly_orders": 1200,
                "contribution_per_order": 286.64,
                "contribution_margin_ratio": 0.4663,
            }
        ],
    )
    current: Dict[str, Any] = Field(
        ...,
        description="Current estimated break-even and position vs it.",
        examples=[
            {
                "contribution_per_order": 286.64,
                "contribution_margin_ratio": 0.4663,
                "break_even_orders": 0.0,
                "break_even_revenue": 0.0,
                "expected_monthly_revenue": 737568.0,
                "surplus_orders": 1200.0,
                "surplus_revenue": 737568.0,
            }
        ],
    )
    note: str = Field(
        "Scenario estimate from user-adjusted inputs, not an accounting result. "
        "Zero or negative contribution margin is handled safely."
    )


class ScenarioRequest(BaseModel):
    selling_price_pct: float = Field(
        ..., ge=0, examples=[1.0], description="Revenue multiplier vs baseline (1.0 = no change)."
    )
    order_volume_pct: float = Field(
        ..., ge=0, examples=[1.0], description="Order volume multiplier vs baseline."
    )
    delivery_cost_pct: float = Field(
        ..., ge=0, examples=[1.0], description="Delivery cost multiplier vs baseline."
    )
    discount_pct: float = Field(
        ..., ge=0, examples=[1.0], description="Discount spend multiplier vs baseline."
    )
    operating_expense_pct: float = Field(
        ..., ge=0, examples=[1.0], description="Operating expense multiplier vs baseline."
    )


class ScenarioResponse(BaseModel):
    baseline: Dict[str, Any] = Field(
        ...,
        description="Baseline actuals the scenario is built on.",
        examples=[
            {
                "revenue": 836524.4,
                "discounts": 0.0,
                "gross_profit": 466287.4,
                "delivery_cost": 76380.46,
                "contribution_profit": 389906.94,
                "contribution_margin_pct": 46.61,
                "operating_expenses": None,
            }
        ],
    )
    scenario: Dict[str, Any] = Field(
        ...,
        description="Estimated impact under the adjusted assumptions.",
        examples=[
            {
                "revenue": 836524.4,
                "gross_profit": 466287.4,
                "delivery_cost": 76380.46,
                "contribution_profit": 389906.94,
                "contribution_margin_pct": 46.61,
                "operating_expenses": None,
                "break_even_orders": None,
            }
        ],
    )
    formulas: Dict[str, str] = Field(
        ...,
        description="Formulas used so the estimate is transparent.",
        examples=[
            {
                "revenue": "baseline_revenue * selling_price_pct * order_volume_pct",
                "discounts": "baseline_discounts * discount_pct",
                "gross_profit": "revenue - baseline_cogs",
                "delivery_cost": "baseline_delivery_cost * delivery_cost_pct",
                "contribution_profit": "gross_profit - delivery_cost",
                "contribution_margin_pct": "contribution_profit / revenue * 100",
                "break_even_orders": "fixed_costs / contribution_per_order",
            }
        ],
    )
    note: str = Field(
        "Scenario estimate from user-adjusted assumptions, not a forecast or "
        "guaranteed outcome. COGS is held at the baseline (product costs are not "
        "changed by these levers). Operating expenses may be null when the dataset "
        "has no expense coverage for the window."
    )


class ProfitabilityBreakdownResponse(BaseModel):
    period: Dict[str, str]
    revenue: float
    gross_sales: float
    discounts: float
    refunds: float
    cogs: float
    gross_profit: float
    gross_margin_pct: Optional[float]
    delivery_cost: float
    contribution_profit: float
    contribution_margin_pct: Optional[float]
    operating_expenses: Optional[float]
    fixed_expenses: Optional[float]
    variable_expenses: Optional[float]
    net_profit: Optional[float]
    net_margin_pct: Optional[float]
    expense_data_status: str
    expense_coverage_pct: float
    expense_coverage: Dict[str, Any]
    definitions: Dict[str, str]
    warnings: List[str]


class ExpenseCategoryRow(BaseModel):
    category: str
    amount: float
    records: int
    is_fixed: bool
    share_of_expenses_pct: Optional[float]


class ExpensesByCategoryResponse(BaseModel):
    period: Dict[str, str]
    expense_data_status: str
    expense_coverage_pct: float
    expense_coverage: Dict[str, Any]
    total_expenses: Optional[float]
    categories: List[ExpenseCategoryRow]
    warnings: List[str]


class CityProfitabilityRow(BaseModel):
    city_id: int
    city_code: str
    city: str
    revenue: float
    cogs: float
    delivery_cost: float
    other_variable_costs: float
    contribution_profit: float
    contribution_margin_pct: Optional[float]
    operating_expenses: Optional[float]
    operating_result: Optional[float]
    note: Optional[str] = None


class CityProfitabilityResponse(BaseModel):
    period: Dict[str, str]
    expense_data_status: str
    expense_coverage_pct: float
    expense_coverage: Dict[str, Any]
    cities: List[CityProfitabilityRow]
    totals: Dict[str, Any]
    highlights: Dict[str, Any]
    definitions: Dict[str, str]
    warnings: List[str]


class InsightRow(BaseModel):
    id: str
    title: str
    observation: str
    metric: Dict[str, Any]
    implication: str
    action: str
    priority: str
    tone: str


class InsightsResponse(BaseModel):
    period: Dict[str, str]
    insights: List[InsightRow]
    note: str
