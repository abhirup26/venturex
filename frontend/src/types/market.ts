// Response shapes for the Part 9 Market Expansion endpoints.

export interface MarketOverviewKpis {
  cities_analysed: number;
  highest_opportunity_city: { city: string | null; score: number | null };
  average_opportunity_score: number | null;
  highest_revenue_city: { city: string | null; revenue: number | null };
  highest_contribution_margin_city: { city: string | null; margin: number | null };
  cities_requiring_further_research: { city_id: number; city: string; reason: string }[];
  imported_market_research_records: number;
  imported_competitor_records: number;
}

export interface MarketOverviewData {
  kpis: MarketOverviewKpis;
  top_opportunity_city: CityOpportunityRow | null;
  scored_cities: CityOpportunityRow[];
}

export interface CityOpportunityRow {
  city_id: number;
  city_code: string;
  city: string;
  state: string | null;
  population_estimate: number;
  existing_customers: number;
  existing_orders: number;
  average_order_value: number | null;
  order_growth_rate: number | null;
  estimated_delivery_cost_per_order: number;
  estimated_profitability: number | null;
  has_quickbite_center: boolean;
  orders: number | null;
  revenue: number | null;
  cogs: number | null;
  gross_profit: number | null;
  gross_margin_pct: number | null;
  delivery_cost: number | null;
  active_customers: number | null;
  repeat_purchase_rate_pct: number | null;
  competitor_count: number | null;
  opportunity_score: number | null;
  rank: number | null;
  data_confidence: string | null;
  score_breakdown: Record<string, number> | null;
}

export interface CityOpportunityData {
  weights: Record<string, number>;
  total_weight: number;
  scored_cities: CityOpportunityRow[];
  methodology: string;
  note: string;
}

export interface CompetitorRow {
  source: string;
  name: string;
  city_id: number;
  city: string;
  pricing_position: string | null;
  customer_rating: number | null;
  product_range: string | null;
  delivery_coverage: string | null;
  estimated_market_share: number | null;
  estimated_customers: number | null;
  estimated_revenue: number | null;
  delivery_fee: number | null;
  estimated_delivery_time: number | null;
  last_updated: string | null;
}

export interface CompetitorCount {
  demo: number;
  imported: number;
  total: number;
}

export interface CompetitorsData {
  demo_competitors: CompetitorRow[];
  imported_competitors: CompetitorRow[];
  count: CompetitorCount;
}

export interface CompetitorAnalysisRow {
  city_id: number;
  city: string;
  demo_competitor_count: number;
  imported_competitor_count: number;
  total_competitor_records: number;
  demo_pricing_fees: number[];
  imported_pricing_positions: string[];
  demo_avg_rating: number | null;
  demo_avg_delivery_time: number | null;
  demo_max_market_share: number | null;
}

export interface CompetitorAnalysisData {
  by_city: CompetitorAnalysisRow[];
}

export interface MarketResearchRow {
  id: number;
  city_id: number;
  city: string | null;
  estimated_market_size: number | null;
  population: number | null;
  target_customer_segment: string | null;
  avg_competitor_pricing: number | null;
  competitor_count: number | null;
  estimated_demand: number | null;
  source_name: string;
  research_date: string | null;
  measurement_unit: string | null;
  confidence_level: string | null;
  created_at: string;
}

export interface ImportedCompetitorRow {
  id: number;
  city_id: number;
  city: string | null;
  name: string;
  pricing_position: string | null;
  customer_rating: number | null;
  product_range: string | null;
  delivery_coverage: string | null;
  estimated_market_share: number | null;
  data_source: string;
  last_updated: string | null;
  created_at: string;
}

export interface ImportedDataData {
  market_research: MarketResearchRow[];
  imported_competitors: ImportedCompetitorRow[];
}

export interface ExpansionReportData {
  city_id: number;
  city_code: string;
  city: string;
  state: string | null;
  opportunity_score: number | null;
  rank: number | null;
  strengths: string[];
  weaknesses: string[];
  existing_performance: Record<string, number | null>;
  competitive_challenges: string[];
  missing_market_info: string[];
  operational_risks: string[];
  next_research: string[];
  data_confidence: string;
  note: string;
}

export interface ImportResult {
  file_type: string;
  detected_type: string;
  source_name: string;
  imported: number;
  skipped: number;
  duplicates: number;
  errors: string[];
  headers: string[];
}
