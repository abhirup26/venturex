// Response shapes for the Part 5 revenue analytics endpoints.

import type { Period } from "@/types/api";

export interface RevenueBasis {
  gross_sales: number;
  discounts: number;
  net_revenue: number;
  excluded_returns: {
    orders: number;
    order_value: number;
    note: string;
  };
  definition: string;
}

export interface PreviousPeriod {
  start: string;
  end: string;
  revenue: number;
  orders: number;
  avg_order_value: number | null;
  unique_customers: number;
  active_cities: number;
  revenue_per_customer: number | null;
  revenue_per_city: number | null;
}

export interface RevenueSummary {
  period: Period;
  total_revenue: number;
  total_orders: number;
  total_completed_orders: number;
  avg_order_value: number | null;
  unique_customers: number;
  active_cities: number;
  revenue_per_customer: number | null;
  revenue_per_city: number | null;
  highest_revenue_month: { month: string; revenue: number } | null;
  highest_revenue_category: {
    category: string;
    revenue: number;
    basis: string;
  } | null;
  revenue_growth_pct: number | null;
  comparison_basis?: "previous_equal_window" | "window_halves";
  comparison_note?: string;
  previous_period: PreviousPeriod;
  discounted_orders: number;
  discounted_order_share_pct: number | null;
  discounted_revenue: number;
  discount_spend: number;
  revenue_basis: RevenueBasis;
  gross_profit: number;
  gross_margin_pct: number | null;
  order_basis: string;
  definitions: Record<string, string>;
}

export interface DailyPoint {
  period: string;
  revenue: number;
  orders: number;
  avg_order_value: number | null;
}

export interface DailyData {
  period: Period;
  days: DailyPoint[];
  totals: { revenue: number; orders: number };
}

export interface WeeklyPoint {
  week_start: string;
  week_end: string;
  week_label: string;
  revenue: number;
  orders: number;
  avg_order_value: number | null;
  partial_week: boolean;
}

export interface WeeklyData {
  period: Period;
  weeks: WeeklyPoint[];
  totals: { revenue: number; orders: number };
  strongest_week: WeeklyPoint | null;
  weakest_week: WeeklyPoint | null;
  note: string;
}

export interface MonthlyPoint {
  period: string;
  revenue: number;
  orders: number;
  avg_order_value: number | null;
}

export interface MonthlyData {
  period: Period;
  months: MonthlyPoint[];
  totals: { revenue: number; orders: number };
}

export interface GrowthMonth {
  month: string;
  revenue: number;
  orders: number;
  avg_order_value: number | null;
  previous_month: string;
  previous_month_revenue: number | null;
  mom_growth_pct: number | null;
  previous_year_month: string;
  previous_year_revenue: number | null;
  yoy_growth_pct: number | null;
  partial_month: boolean;
}

export interface GrowthData {
  period: Period;
  months: GrowthMonth[];
  summary: {
    current: { start: string; end: string; revenue: number; orders: number };
    previous_period: {
      start: string;
      end: string;
      revenue: number;
      orders: number;
      growth_pct: number | null;
      low_base?: boolean;
    };
    previous_year: {
      start: string;
      end: string;
      revenue: number;
      orders: number;
      growth_pct: number | null;
      available: boolean;
      low_base?: boolean;
    };
  };
  note: string;
}

export interface CityRevenueRow {
  city_id: number;
  city: string;
  state: string;
  revenue: number;
  orders: number;
  avg_order_value: number | null;
  customers: number;
  share_of_revenue_pct: number | null;
  gross_profit: number;
  gross_margin_pct: number | null;
  rank: number;
  previous_revenue: number | null;
  revenue_growth_pct: number | null;
}

export interface CityHighlight {
  city_id: number;
  city: string;
  revenue: number;
  share_of_revenue_pct: number;
  revenue_growth_pct?: number | null;
}

export interface CityRevenueData {
  period: Period;
  cities: CityRevenueRow[];
  previous_period: Period;
  highlights: {
    highest_revenue_city: CityHighlight | null;
    lowest_revenue_city: CityHighlight | null;
    fastest_growing_city: CityHighlight | null;
  };
  note: string;
}

export interface CategoryRevenueRow {
  category: string;
  revenue: number;
  units: number;
  orders: number;
  gross_profit: number;
  gross_margin_pct: number | null;
  share_of_revenue_pct: number | null;
  avg_selling_value: number | null;
  previous_revenue: number | null;
  previous_share_of_revenue_pct: number | null;
  share_change_pct_points: number | null;
}

export interface CategoryRevenueData {
  period: Period;
  categories: CategoryRevenueRow[];
  previous_period: Period;
  totals: { revenue: number; units: number; orders: number };
  note: string;
}

export interface CategoryTrendPoint {
  month: string;
  revenue: number;
  units: number;
}

export interface CategoryTrendRow {
  category: string;
  revenue: number;
  units: number;
  months: CategoryTrendPoint[];
}

export interface CategoryTrendData {
  period: Period;
  months: string[];
  categories: CategoryTrendRow[];
  note: string;
}

export interface WeekdayRow {
  weekday: string;
  weekday_index: number;
  revenue: number;
  orders: number;
  avg_order_value: number | null;
  share_of_revenue_pct: number | null;
  days: number;
  avg_revenue_per_day: number;
  avg_orders_per_day: number;
}

export interface WeekdayData {
  period: Period;
  weekdays: WeekdayRow[];
  best_weekday: WeekdayRow | null;
  weakest_weekday: WeekdayRow | null;
  weekend_vs_weekday: {
    weekend: {
      days: number;
      revenue: number;
      orders: number;
      avg_revenue_per_day: number;
      avg_orders_per_day: number;
    };
    weekday: {
      days: number;
      revenue: number;
      orders: number;
      avg_revenue_per_day: number;
      avg_orders_per_day: number;
    };
    difference_pct: number | null;
    note: string;
  };
  note: string;
}

export interface HourRow {
  hour: number;
  label: string;
  revenue: number;
  orders: number;
  avg_order_value: number | null;
  share_of_revenue_pct: number | null;
}

export interface TimeBand {
  label: string;
  hours: string;
  revenue: number;
  orders: number;
  share_of_revenue_pct: number | null;
}

export interface HourData {
  period: Period;
  timestamps_available: boolean;
  hour_coverage_pct: number;
  hours: HourRow[];
  peak_hour: HourRow | null;
  time_bands: TimeBand[];
  note: string;
}

export interface RevenueInsight {
  id: string;
  title: string;
  observation: string;
  metric: {
    label: string;
    value: number;
    unit: "currency" | "percent" | "percentage_points" | "number" | string;
    secondary_label?: string;
    secondary_value?: number | null;
  };
  interpretation: string;
  action: string;
  tone: "positive" | "negative" | "warning" | "neutral";
  priority: "high" | "medium" | "low";
}

export interface InsightsData {
  period: Period;
  insights: RevenueInsight[];
  note: string;
}
