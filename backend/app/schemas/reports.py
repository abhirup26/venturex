"""Report schemas for the Reports & Export module (Part 11)."""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ReportTemplate(BaseModel):
    """A standard report template description."""
    report_type: str
    title: str
    description: str
    sections: List[str]
    default_format: str = "pdf"


class ReportTemplateList(BaseModel):
    templates: List[ReportTemplate]


class ReportHistoryEntry(BaseModel):
    """A previously generated report stored in history."""
    report_id: str
    report_name: str
    report_type: str
    export_format: str
    generated_at: str
    applied_filters: Dict[str, Any]
    file_status: str  # "available", "expired", "deleted"
    file_size_bytes: Optional[int] = None


class ReportHistoryResponse(BaseModel):
    reports: List[ReportHistoryEntry]
    total: int


class ReportPreview(BaseModel):
    """Preview content for a report before generation."""
    report_type: str
    report_title: str
    format: str
    generated_at: str
    filters: Dict[str, Any]
    executive_summary: Optional[str] = None
    kpis: List[Dict[str, Any]] = []
    sections: List[Dict[str, Any]] = []
    insights: List[Dict[str, Any]] = []
    warnings: List[str] = []
    data_source: str = "SYNTHETIC DEMO DATA"
    note: str = ""


class ReportPreviewResponse(BaseModel):
    success: bool = True
    data: ReportPreview
    filters: Dict[str, Any] = {}
    meta: Dict[str, Any] = {}


class ReportGenerateRequest(BaseModel):
    """Request body for report generation."""
    report_type: str
    format: str = "pdf"
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    city_id: Optional[int] = None
    category: Optional[str] = None
    order_status: str = "completed"
    segment: Optional[str] = None
    include_charts: bool = True
    custom_sections: Optional[List[str]] = None  # For custom report builder


class ReportGenerateResponse(BaseModel):
    success: bool = True
    data: Dict[str, Any]
    filters: Dict[str, Any] = {}
    meta: Dict[str, Any] = {}


class ExportDataRequest(BaseModel):
    """Request for structured data export."""
    export_type: str  # "revenue", "customers", "products", "marketing", "finance", "all"
    format: str = "json"  # "json", "csv"
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    city_id: Optional[int] = None
    category: Optional[str] = None
    order_status: str = "completed"
    segment: Optional[str] = None


class ExportDataResponse(BaseModel):
    success: bool = True
    data: Dict[str, Any]
    meta: Dict[str, Any] = {}


class ReportDownloadResponse(BaseModel):
    """Response for report download - returns file or error."""
    success: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[Dict[str, Any]] = None


class ReportDeleteResponse(BaseModel):
    """Response for report deletion."""
    success: bool
    message: str
    report_id: str


# Template definitions
REPORT_TEMPLATES = [
    ReportTemplate(
        report_type="executive",
        title="Executive Business Report",
        description="Comprehensive business overview with revenue, orders, customer, product, marketing, financial, and market expansion analysis plus recommendations.",
        sections=[
            "executive_summary",
            "revenue_performance",
            "order_performance",
            "customer_growth",
            "product_performance",
            "marketing_performance",
            "financial_performance",
            "market_expansion_overview",
            "business_recommendations",
            "key_risks_opportunities",
        ],
        default_format="pdf",
    ),
    ReportTemplate(
        report_type="revenue",
        title="Revenue Analytics Report",
        description="Detailed revenue analysis including gross sales, discounts, refunds, net revenue, orders, AOV, monthly trends, city-wise and category-wise breakdown.",
        sections=[
            "gross_sales",
            "discounts",
            "refunds",
            "net_revenue",
            "total_orders",
            "average_order_value",
            "monthly_revenue",
            "city_wise_revenue",
            "category_wise_revenue",
            "revenue_growth",
            "revenue_insights",
        ],
        default_format="pdf",
    ),
    ReportTemplate(
        report_type="customer",
        title="Customer Intelligence Report",
        description="Customer analysis including total customers, new/returning split, repeat purchase rate, retention, RFM segmentation, CLV estimates, and at-risk analysis.",
        sections=[
            "total_customers",
            "new_returning_customers",
            "repeat_purchase_rate",
            "retention_rate",
            "rfm_segmentation",
            "customer_lifetime_value",
            "at_risk_customers",
            "customer_cohort_retention",
        ],
        default_format="pdf",
    ),
    ReportTemplate(
        report_type="product",
        title="Product Performance Report",
        description="Product analysis including best-sellers, highest revenue products, category performance, units sold, pricing, low performers, and profitability.",
        sections=[
            "best_selling_products",
            "highest_revenue_products",
            "category_performance",
            "units_sold",
            "average_selling_price",
            "low_performing_products",
            "product_profitability",
            "product_growth_trends",
        ],
        default_format="pdf",
    ),
    ReportTemplate(
        report_type="marketing",
        title="Marketing Performance Report",
        description="Marketing analysis including campaign overview, performance, discount analysis, discounted vs non-discounted orders, attributed revenue, and ROI.",
        sections=[
            "campaign_overview",
            "campaign_performance",
            "discount_analysis",
            "discounted_vs_nondiscounted",
            "attributed_revenue",
            "campaign_roi",
            "marketing_insights",
        ],
        default_format="pdf",
    ),
    ReportTemplate(
        report_type="financial",
        title="Financial Performance Report",
        description="Financial P&L analysis including gross revenue, discounts, refunds, net revenue, COGS, gross profit, operating expenses, contribution profit, margins, monthly profitability, city-wise profitability, and break-even analysis.",
        sections=[
            "gross_revenue",
            "discounts",
            "refunds",
            "net_revenue",
            "cogs",
            "gross_profit",
            "operating_expenses",
            "contribution_profit",
            "gross_margin",
            "contribution_margin",
            "monthly_profitability",
            "city_wise_profitability",
            "break_even_analysis",
        ],
        default_format="pdf",
    ),
    ReportTemplate(
        report_type="market_expansion",
        title="Market Expansion Report",
        description="Market expansion analysis including city opportunity ranking, opportunity scores, city performance comparison, competitive intelligence, and expansion risks.",
        sections=[
            "city_opportunity_ranking",
            "opportunity_scores",
            "city_performance_comparison",
            "competitive_intelligence",
            "external_market_research",
            "data_confidence",
            "expansion_risks",
            "suggested_research_activities",
        ],
        default_format="pdf",
    ),
    ReportTemplate(
        report_type="recommendations",
        title="Business Recommendations Report",
        description="Business recommendations including critical/high-priority recommendations, revenue opportunities, customer retention actions, financial improvements, market expansion opportunities, status, and impact/confidence scores.",
        sections=[
            "critical_recommendations",
            "high_priority_recommendations",
            "revenue_opportunities",
            "customer_retention_actions",
            "financial_improvement_opportunities",
            "market_expansion_opportunities",
            "recommendation_status",
            "impact_confidence_scores",
        ],
        default_format="pdf",
    ),
]
