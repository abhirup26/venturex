"""
Part 10 recommendation schemas.

Response shapes for the Business Recommendation Engine endpoints.
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class RuleExplanation(BaseModel):
    rule_name: str = Field(..., description="The rule that triggered this recommendation.")
    metric_label: str = Field(..., description="Human-readable label for the triggering metric.")
    current_value: Any = Field(..., description="Current observed value of the metric.")
    benchmark_value: Any = Field(default=None, description="Comparison or benchmark value.")
    threshold: str = Field(..., description="Rule threshold or condition that triggered the recommendation.")
    data_period: Dict[str, str] = Field(..., description="Data period used for the analysis.")
    calculation: str = Field(..., description="How the metric was calculated.")
    limitations: List[str] = Field(default_factory=list, description="Known limitations of this recommendation.")
    suggested_next_action: str = Field(..., description="Suggested next action for verification.")


class ScoringBreakdown(BaseModel):
    impact_score: float = Field(..., ge=0, le=10, description="Potential business impact, 0-10.")
    urgency_score: float = Field(..., ge=0, le=10, description="Urgency of action, 0-10.")
    confidence_score: float = Field(..., ge=0, le=10, description="Confidence in supporting data, 0-10.")
    effort_score: float = Field(..., ge=0, le=10, description="Implementation effort, 0-10 (higher = more effort).")
    overall_score: float = Field(..., ge=0, le=100, description="Overall priority score, 0-100.")
    formula: str = Field(..., description="Scoring formula used.")
    normalization: str = Field(..., description="Normalization method.")


class RecommendationRow(BaseModel):
    id: str = Field(..., description="Unique recommendation ID.")
    title: str = Field(..., description="Recommendation title.")
    category: str = Field(..., description="Recommendation category.")
    description: str = Field(..., description="Recommendation description.")
    priority: str = Field(..., description="Priority level: Critical, High, Medium, Low.")
    confidence: str = Field(..., description="Confidence level: High, Medium, Low.")
    status: str = Field(..., description="Current status: Pending, Accepted, Rejected, In Progress, Completed.")
    owner: Optional[str] = Field(None, description="Owner of the recommendation.")
    target_completion_date: Optional[str] = Field(None, description="Target completion date.")
    overall_score: Optional[float] = Field(None, description="Overall priority score, 0-100.")
    rule_count: Optional[int] = Field(None, description="Number of rules triggering this recommendation.")
    confidence_label: Optional[str] = Field(None, description="Confidence label.")
    data_completeness_score: Optional[float] = Field(None, description="Data completeness score.")
    impact_label: Optional[str] = Field(None, description="Impact label.")
    urgency_label: Optional[str] = Field(None, description="Urgency label.")
    estimated_revenue_improvement: Optional[float] = Field(None, description="Estimated revenue improvement (scenario estimate).")
    estimated_cost_reduction: Optional[float] = Field(None, description="Estimated cost reduction (scenario estimate).")
    currency_code: Optional[str] = Field(None, description="Currency code.")
    notes: List["RecommendationNoteRow"] = Field(default_factory=list, description="Notes attached to this recommendation.")
    created_at: str = Field(..., description="Creation date.")


class RecommendationNoteRow(BaseModel):
    id: int = Field(..., description="Note ID.")
    author: str = Field(..., description="Author of the note.")
    note: str = Field(..., description="Note text.")
    created_at: str = Field(..., description="Creation date.")


class RecommendationDetail(BaseModel):
    id: str
    title: str
    category: str
    description: str
    supporting_observation: Optional[str] = None
    supporting_metrics: Optional[str] = None
    business_impact: Optional[str] = None
    priority: str
    confidence: str
    suggested_action: str
    expected_outcome: Optional[str] = None
    required_resources: Optional[str] = None
    city_or_segment: Optional[str] = None
    status: str
    created_at: str
    rule_name: str
    impact_score: Optional[float] = None
    urgency_score: Optional[float] = None
    confidence_score: Optional[float] = None
    effort_score: Optional[float] = None
    overall_score: Optional[float] = None
    target_completion_date: Optional[str] = None
    owner: Optional[str] = None
    notes: List["RecommendationNoteRow"] = Field(default_factory=list)
    explanation: RuleExplanation


class RecommendationsSummary(BaseModel):
    total_recommendations: int = Field(..., description="Total number of recommendations.")
    high_and_critical_priority: int = Field(..., description="Count of Critical and High priority recommendations.")
    estimated_revenue_impact: Optional[float] = Field(
        None, description="Estimated potential revenue improvement (scenario estimate, not guaranteed)."
    )
    estimated_cost_reduction: Optional[float] = Field(
        None, description="Estimated potential cost reduction (scenario estimate, not guaranteed)."
    )
    average_priority_score: Optional[float] = Field(
        None, description="Average overall priority score across all recommendations."
    )
    average_data_completeness: Optional[float] = Field(
        None, description="Average data completeness score across all recommendations."
    )


class RecommendationsData(BaseModel):
    recommendations: List[RecommendationDetail]
    summary: RecommendationsSummary


class PriorityAnalysisRow(BaseModel):
    priority: str
    count: int
    percentage: float


class ImpactAnalysisRow(BaseModel):
    impact_category: str
    count: int
    description: str
    estimated_revenue_impact: Optional[float] = Field(
        None, description="Estimated revenue impact (scenario estimate, not guaranteed)."
    )
    estimated_cost_impact: Optional[float] = Field(
        None, description="Estimated cost impact (scenario estimate, not guaranteed)."
    )


class InsightRow(BaseModel):
    id: str
    title: str
    observation: str
    metric: Dict[str, Any]
    implication: str
    action: str
    priority: str
    tone: str


class PaginatedRecommendations(BaseModel):
    recommendations: List[RecommendationRow]
    pagination: Dict[str, Any]


class StatusUpdateRequest(BaseModel):
    status: str = Field(..., description="New status: Pending, Accepted, Rejected, In Progress, Completed.")


class AssignRequest(BaseModel):
    owner: str = Field(..., description="Owner to assign the recommendation to.")
    target_date: Optional[str] = Field(None, description="Target completion date (YYYY-MM-DD).")


class NoteRequest(BaseModel):
    author: str = Field(..., description="Author of the note.")
    note: str = Field(..., description="Note text.")
