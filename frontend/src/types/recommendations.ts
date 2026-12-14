export type ApiParams = RequestInit | undefined;

export interface RuleExplanation {
  rule_name: string;
  reason: string;
  priority: string;
  category: string;
  confidence_label: string;
  data_completeness_score: number;
}

export interface ScoringBreakdown {
  overall_score: number;
  impact: number;
  urgency: number;
  confidence: number;
  effort: number;
  formula?: string;
}

export interface RecommendationNote {
  id: number;
  author: string;
  note: string;
  created_at: string;
}

export interface RecommendationRow {
  id: string;
  title: string;
  category: string;
  description: string;
  priority: string;
  status: string;
  owner?: string;
  target_completion_date?: string;
  overall_score?: number;
  rule_count?: number;
  confidence_label?: string;
  confidence?: number;
  data_completeness_score?: number;
  impact_label?: string;
  impact?: number;
  urgency_label?: string;
  urgency?: number;
  effort_label?: string;
  effort?: number;
  currency_code?: string;
  estimated_revenue_improvement?: number;
  estimated_cost_reduction?: number;
  financial_impact_estimate?: string;
  explanation?: string;
  notes?: RecommendationNote[];
}

export interface RecommendationDetail {
  id: string;
  title: string;
  category: string;
  description: string;
  priority: string;
  status: string;
  owner?: string;
  target_completion_date?: string;
  overall_score: number;
  rule_count: number;
  confidence_label: string;
  confidence: number;
  data_completeness_score: number;
  impact_label: string;
  impact: number;
  urgency_label: string;
  urgency: number;
  effort_label: string;
  effort: number;
  currency_code: string;
  estimated_revenue_improvement?: number;
  estimated_cost_reduction?: number;
  financial_impact_estimate: string;
  explanation: string;
  scoring_breakdown: ScoringBreakdown;
  rule_explanations: RuleExplanation[];
  notes: RecommendationNote[];
  created_at: string;
  updated_at: string;
}

export interface RecommendationsData {
  recommendations: RecommendationRow[];
  summary: RecommendationsSummary;
}

export type PaginatedRecommendations = RecommendationsData;

export interface RecommendationsSummary {
  total_recommendations: number;
  high_and_critical_priority: number;
  total_priority_score: number;
  average_priority_score?: number;
  estimated_revenue_impact?: number;
  estimated_cost_reduction?: number;
  average_data_completeness?: number;
  categories?: string[];
  top_priorities?: { priority: string; count: number }[];
  confidence_distribution?: { label: string; count: number }[];
}

export interface PriorityAnalysisRow {
  priority: string;
  count: number;
  percentage: number;
}

export interface ImpactAnalysisRow {
  impact_category: string;
  count: number;
  description: string;
}

export interface InsightRow {
  title: string;
  impact: string;
  description: string;
  recommendation_count?: number;
  category?: string;
}

export interface GenerateRecommendationsRequest {
  target_month?: string;
  include_financial_impacts?: boolean;
}

export interface UpdateStatusRequest {
  status: string;
}

export interface AssignRequest {
  owner?: string;
  target_completion_date?: string;
}

export interface AddNoteRequest {
  author: string;
  note: string;
}

export interface RecommendationsInsightsResponse {
  insights: InsightRow[];
}

export interface RecommendationsPriorityResponse {
  priority_analysis: PriorityAnalysisRow[];
}

export interface RecommendationsImpactResponse {
  impact_analysis: ImpactAnalysisRow[];
}


