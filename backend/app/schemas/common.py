"""Shared Pydantic schemas: response envelope and filter documentation."""

from typing import Any, Dict, Generic, List, Optional, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class ErrorBody(BaseModel):
    code: str = Field(..., examples=["invalid_parameter"])
    message: str = Field(..., examples=["'start_date' must be a valid ISO date (YYYY-MM-DD); got '2024-13-01'."])
    details: Optional[Any] = None


class ErrorResponse(BaseModel):
    success: bool = False
    error: ErrorBody
    data: None = None


class AppliedFilters(BaseModel):
    start_date: Optional[str] = Field(None, examples=["2026-01-01"])
    end_date: Optional[str] = Field(None, examples=["2026-12-31"])
    city_id: Optional[int] = Field(None, description="Internal city id (city.id)", examples=[1])
    category: Optional[str] = Field(None, examples=["Burgers"])
    order_status: str = Field("completed", examples=["completed"])
    segment: Optional[str] = Field(None, examples=["Champions"])


class Envelope(BaseModel, Generic[T]):
    success: bool = True
    data: T
    filters: Dict[str, Any] = Field(default_factory=dict)
    meta: Dict[str, Any] = Field(default_factory=dict)


class KPI(BaseModel):
    id: str
    label: str
    value: Optional[float]
    format: str = Field("number", examples=["currency", "number", "percent"])
    suffix: Optional[str] = None
    available: bool = Field(True, description="False when the metric cannot be computed from available data")
    note: Optional[str] = None


class TrendPoint(BaseModel):
    period: str = Field(..., examples=["2026-01"])
    revenue: float
    orders: int
    avg_order_value: Optional[float]


class CityRow(BaseModel):
    city_id: int
    city_code: str
    city: str
    state: Optional[str] = None
    revenue: float
    orders: int
    avg_order_value: Optional[float]
    share_of_revenue_pct: Optional[float]


class CategoryRow(BaseModel):
    category: str
    revenue: float
    units: int
    orders: int
    gross_profit: float
    gross_margin_pct: Optional[float]
    share_of_revenue_pct: Optional[float]


class SegmentRow(BaseModel):
    segment: str
    customers: int
    active_customers: int
    revenue: float
    orders: int
    avg_revenue_per_customer: Optional[float]
    share_of_revenue_pct: Optional[float]


class CampaignRow(BaseModel):
    campaign_id: str
    name: str
    channel: str
    spend: float
    attributed_revenue: Optional[float]
    attributed_orders: int
    roi_pct: Optional[float]
    cac: Optional[float]
    available: bool
    note: Optional[str] = None


class FinanceSummary(BaseModel):
    revenue: float
    cogs: float
    gross_profit: float
    gross_margin_pct: Optional[float]
    delivery_cost: float
    contribution_profit: float
    contribution_margin_pct: Optional[float]
    operating_expenses: float
    fixed_expenses: float
    variable_expenses: float
    net_profit: float
    net_margin_pct: Optional[float]


class Meta(BaseModel):
    generated_at: str
    currency: str = "INR"
    data_source: str = "SYNTHETIC DEMO DATA"
    row_count: Optional[int] = None
    notes: Optional[list] = None


class MarketFactorWeight(BaseModel):
    factor: str = Field(..., examples=["demand_potential"])
    weight: float = Field(..., gt=0, examples=[20.0])
    lower_is_better: bool = Field(False, description="True for negative factors like competition or cost.")


class CityOpportunityRow(BaseModel):
    city_id: int
    city_code: str
    city: str
    state: Optional[str] = None
    population_estimate: int
    existing_customers: int
    existing_orders: int
    average_order_value: Optional[float]
    order_growth_rate: Optional[float]
    estimated_delivery_cost_per_order: float
    estimated_profitability: Optional[float]
    has_quickbite_center: bool
    orders: Optional[int] = None
    revenue: Optional[float] = None
    cogs: Optional[float] = None
    gross_profit: Optional[float] = None
    gross_margin_pct: Optional[float] = None
    delivery_cost: Optional[float] = None
    active_customers: Optional[int] = None
    repeat_purchase_rate_pct: Optional[float] = None
    competitor_count: Optional[int] = None
    opportunity_score: Optional[float] = None
    rank: Optional[int] = None
    data_confidence: Optional[str] = None
    score_breakdown: Optional[Dict[str, float]] = None


class ScoringResult(BaseModel):
    weights: Dict[str, float]
    total_weight: float
    scored_cities: List[CityOpportunityRow]
    methodology: str
    note: str


class MarketResearchRow(BaseModel):
    id: int
    city_id: int
    city: Optional[str] = None
    estimated_market_size: Optional[float] = None
    population: Optional[int] = None
    target_customer_segment: Optional[str] = None
    avg_competitor_pricing: Optional[float] = None
    competitor_count: Optional[int] = None
    estimated_demand: Optional[float] = None
    source_name: str
    research_date: Optional[str] = None
    measurement_unit: Optional[str] = None
    confidence_level: Optional[str] = None
    created_at: str


class ImportedCompetitorRow(BaseModel):
    id: int
    city_id: int
    city: Optional[str] = None
    name: str
    pricing_position: Optional[str] = None
    customer_rating: Optional[float] = None
    product_range: Optional[str] = None
    delivery_coverage: Optional[str] = None
    estimated_market_share: Optional[float] = None
    data_source: str
    last_updated: Optional[str] = None
    created_at: str


class ImportPreviewRow(BaseModel):
    row_number: int
    raw: Dict[str, Any]
    parsed: Dict[str, Any]
    errors: List[str]


class ImportResult(BaseModel):
    imported: int
    skipped: int
    duplicates: int
    errors: List[str]
    preview: List[ImportPreviewRow]


class ExpansionReport(BaseModel):
    city_id: int
    city_code: str
    city: str
    opportunity_score: Optional[float]
    rank: Optional[int]
    strengths: List[str]
    weaknesses: List[str]
    existing_performance: Dict[str, Any]
    competitive_challenges: List[str]
    missing_market_info: List[str]
    operational_risks: List[str]
    next_research: List[str]
    data_confidence: str
    note: str
