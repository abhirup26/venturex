// Response shapes for the Part 6 customer intelligence endpoints.

import type { Period } from "@/types/api";

export interface CustomerSummaryData {
  period: Period;
  total_customers: number;
  total_registered_customers: number;
  active_customers: number;
  new_customers: number;
  new_customers_first_order: number;
  returning_customers: number;
  returning_customer_pct: number | null;
  repeat_customers: number;
  repeat_purchase_rate_pct: number | null;
  retention_rate_pct: number | null;
  retention_basis?: "previous_equal_window" | "window_halves";
  retention_note?: string;
  at_risk_customers: number;
  medium_risk_customers: number;
  at_risk_share_pct: number | null;
  average_clv_estimate: number | null;
  customers_without_orders: number;
  window_covers_full_history: boolean;
  revenue: number;
  orders: number;
  avg_spend_per_active_customer: number | null;
  kpi_definitions: Record<string, string>;
}

export interface SegmentRow {
  segment: string;
  customers: number;
  revenue: number;
  orders: number;
  avg_revenue_per_customer: number | null;
  avg_orders_per_customer: number | null;
  avg_recency_days: number | null;
  repeat_customers: number;
  repeat_purchase_rate_pct: number | null;
  share_of_customers_pct: number | null;
  share_of_revenue_pct: number | null;
  previous_customers: number;
  customer_change: number;
  definition: string | null;
}

export interface ScoreBucket {
  score: number;
  customers: number;
}

export interface ScoreCell {
  r_score: number;
  f_score: number;
  customers: number;
}

export interface RfmData {
  period: Period;
  basis: string;
  scoring_method: string;
  cohort_size: number;
  customers_without_orders: number;
  total_revenue: number;
  segments: SegmentRow[];
  segment_order: string[];
  score_distribution: {
    recency: ScoreBucket[];
    frequency: ScoreBucket[];
    monetary: ScoreBucket[];
  };
  score_matrix: ScoreCell[];
  rfm_codes: { rfm_code: string; customers: number }[];
  previous_period: { start: string; end: string; cohort_size: number };
  definitions: Record<string, string>;
  segment_definitions: Record<string, string>;
  note: string;
}

export interface CohortPeriod {
  period_index: number;
  month: string;
  retained_customers: number;
  retention_rate_pct: number | null;
}

export interface CohortRow {
  cohort: string;
  customers: number;
  periods: CohortPeriod[];
}

export interface CohortData {
  period: Period;
  months: string[];
  cohorts: CohortRow[];
  average_curve: {
    period_index: number;
    retained_customers: number;
    base_customers: number;
    retention_rate_pct: number | null;
  }[];
  summary: {
    cohorts: number;
    largest_cohort: number;
    month_1_retention_pct: number | null;
    month_3_retention_pct: number | null;
  };
  definition: string;
  note: string;
}

export interface ClvGroup {
  label: string;
  customers: number;
  revenue: number;
  orders: number;
  avg_clv: number | null;
}

export interface ClvCustomer {
  customer_id: string;
  name: string | null;
  city: string | null;
  segment: string | null;
  lifetime_orders: number;
  historical_clv: number;
  avg_order_value: number | null;
  first_order_date: string | null;
  last_order_date: string | null;
  is_repeat_customer: boolean;
}

export interface ClvData {
  period: Period;
  basis: string;
  average_historical_clv: number | null;
  median_historical_clv: number | null;
  total_historical_value: number;
  customers_with_orders: number;
  repeat_customer_share_pct: number | null;
  predictive: {
    available: boolean;
    average_12_month_estimate: number | null;
    method: string;
    inputs: {
      avg_order_value: number | null;
      purchases_per_month: number | null;
      repeat_customer_share_pct: number | null;
      horizon_months: number;
    };
    warning: string;
  };
  by_segment: ClvGroup[];
  by_city: ClvGroup[];
  top_customers: ClvCustomer[];
  note: string;
}

export interface RiskBand {
  risk_level: "Low" | "Medium" | "High";
  customers: number;
  share_of_customers_pct: number | null;
  revenue: number;
  avg_revenue_per_customer: number | null;
  avg_recency_days: number | null;
}

export interface RiskCustomer {
  customer_id: string;
  name: string | null;
  city: string;
  segment: string;
  orders: number;
  revenue: number;
  recency_days: number;
  last_order_date: string;
  rfm_code: string;
  risk_level: "Low" | "Medium" | "High";
  reasons: string[];
  earlier_orders: number;
  later_orders: number;
  expected_gap_days: number | null;
  cadence_multiple: number | null;
  was_active_previous_window: boolean;
}

export interface ChurnRiskData {
  period: Period;
  method: string;
  rules: Record<string, string | string[]>;
  bands: RiskBand[];
  high_risk_customers: RiskCustomer[];
  scored_customers: number;
  note: string;
}

export interface CustomerRecommendation {
  id: string;
  target_segment: string;
  behaviour: string;
  metric: {
    label: string;
    value: number;
    unit: string;
    secondary_label?: string;
    secondary_value?: number | null;
  };
  action: string;
  objective: string;
  priority: "high" | "medium" | "low";
  tone: "positive" | "negative" | "warning" | "neutral";
}

export interface RecommendationsData {
  period: Period;
  recommendations: CustomerRecommendation[];
  context: {
    cohort_size: number;
    segments: number;
    repeat_purchase_rate_pct: number | null;
    average_historical_clv: number | null;
    high_risk_customers: number;
  };
  note: string;
}

export interface DirectoryRow {
  customer_id: string;
  name: string;
  email: string;
  city: string;
  city_id: number;
  signup_date: string;
  stored_segment: string | null;
  lifetime_value_stored: number | null;
  orders: number;
  revenue: number;
  avg_order_value: number | null;
  last_order_date: string | null;
  recency_days: number | null;
  rfm_segment: string | null;
  rfm_code: string | null;
  rfm_score: number | null;
  is_active: boolean;
  risk_level: "Low" | "Medium" | "High" | null;
}

export interface DirectoryData {
  period: Period;
  customers: DirectoryRow[];
  pagination: { page: number; limit: number; total: number; pages: number };
  sort: string;
  note: string;
}

export interface PurchaseHistoryRow {
  order_id: string;
  order_date: string;
  order_value: number;
  month: string;
}

export interface CustomerProfile {
  customer_id: string;
  name: string;
  email: string;
  city: string;
  city_id: number;
  signup_date: string;
  stored_segment: string | null;
  stored_churn_risk: string | null;
  lifetime_value_stored: number | null;
  window: {
    start: string;
    end: string;
    orders: number;
    revenue: number;
    recency_days: number | null;
    rfm_segment: string | null;
    rfm_code: string | null;
    r_score: number | null;
    f_score: number | null;
    m_score: number | null;
  };
  lifetime: {
    orders: number;
    revenue: number;
    avg_order_value: number | null;
    first_order_date: string | null;
    last_order_date: string | null;
  };
  risk: { level: "Low" | "Medium" | "High" | null; reasons: string[] };
  purchase_history: PurchaseHistoryRow[];
  purchase_history_truncated: boolean;
  note: string;
  notes: CustomerNote[];
  tags: CustomerTag[];
}

export interface CustomerNote {
  id: number;
  author: string;
  note: string;
  created_at: string;
}

export interface CustomerTag {
  id: number;
  tag: string;
  created_at: string;
}
