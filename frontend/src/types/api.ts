// Response shapes returned by the Part 3 FastAPI backend.

export interface Period {
  start: string;
  end: string;
}

export interface Kpi {
  id: string;
  label: string;
  value: number | null;
  format: "currency" | "number" | "percent" | string;
  suffix: string | null;
  available: boolean;
  note: string | null;
}

export interface Comparison {
  previous_period: Period;
  previous_revenue: number;
  previous_orders: number;
  revenue_growth_pct: number | null;
  /** "window_halves" when the dataset has no earlier window to compare against. */
  basis?: "previous_equal_window" | "window_halves";
}

export interface KpisData {
  period: Period;
  kpis: Kpi[];
  comparison?: Comparison;
  order_basis?: string;
}

export interface TrendPoint {
  period: string;
  revenue: number;
  orders: number;
  avg_order_value: number | null;
}

export interface TrendData {
  granularity: string;
  period: Period;
  points: TrendPoint[];
  totals: { revenue: number; orders: number };
}

export interface CityRow {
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
}

export interface CitiesData {
  period: Period;
  cities: CityRow[];
}

export interface CategoryRow {
  category: string;
  revenue: number;
  units: number;
  orders: number;
  gross_profit: number;
  gross_margin_pct: number | null;
  share_of_revenue_pct: number | null;
}

export interface CategoriesData {
  period: Period;
  categories: CategoryRow[];
  note?: string;
}

export interface CustomerSummary {
  total_customers: number;
  active_customers: number;
  new_customers: number;
  repeat_customers: number;
  repeat_purchase_rate_pct: number | null;
  retention_rate_pct: number | null;
  retention_basis?: "previous_equal_window" | "window_halves";
  retention_note?: string;
  revenue: number;
  orders: number;
  avg_spend_per_active_customer: number | null;
}

export interface ProfitabilityMonth {
  month: string;
  revenue: number;
  orders: number;
  cogs: number;
  gross_profit: number;
  gross_margin_pct: number | null;
  expense_data_available: boolean;
  operating_expenses: number | null;
  net_profit: number | null;
}

export interface ProfitabilityData {
  period: Period;
  expense_data_status: "complete" | "partial" | "unavailable";
  expense_coverage_pct: number;
  months: ProfitabilityMonth[];
  totals: {
    revenue: number;
    cogs: number;
    gross_profit: number;
    operating_expenses: number | null;
    net_profit: number | null;
  };
  warnings: string[];
}

export interface CityOption {
  city_id: number;
  name: string;
  state: string;
}

export interface CitiesOptionsData {
  cities: CityOption[];
}

export interface ApiEnvelope<T> {
  success: boolean;
  data: T;
  meta?: Record<string, unknown>;
}

export type ApiParams = Record<string, string | number | undefined>;

export interface FilterState {
  startDate: string;
  endDate: string;
  cityId: string;
  category: string;
  orderStatus: string;
}
