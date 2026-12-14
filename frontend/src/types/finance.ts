// Response shapes for the Part 8 Financial Analysis endpoints.

import type { Period } from "./api";

export interface FinanceSummaryData {
  period: Period;
  expense_data_status: "complete" | "partial" | "unavailable";
  expense_coverage_pct: number;
  revenue: number;
  gross_sales: number;
  discounts: number;
  refunds: number;
  cogs: number;
  gross_profit: number;
  gross_margin_pct: number | null;
  delivery_cost: number;
  contribution_profit: number;
  contribution_margin_pct: number | null;
  operating_expenses: number | null;
  fixed_expenses: number | null;
  variable_expenses: number | null;
  net_profit: number | null;
  net_margin_pct: number | null;
  net_profit_available: boolean;
  expense_records: number;
  expense_coverage: Record<string, unknown>;
  expenses_by_category: ExpenseCategoryRow[];
  definitions: Record<string, string>;
  warnings: string[];
}

export interface PnLBreakdownData {
  period: Period;
  revenue: number;
  gross_sales: number;
  discounts: number;
  refunds: number;
  cogs: number;
  gross_profit: number;
  gross_margin_pct: number | null;
  delivery_cost: number;
  contribution_profit: number;
  contribution_margin_pct: number | null;
  operating_expenses: number | null;
  fixed_expenses: number | null;
  variable_expenses: number | null;
  net_profit: number | null;
  net_margin_pct: number | null;
  operating_result: number | null;
  expense_data_status: string;
  expense_coverage_pct: number;
  expense_coverage: Record<string, unknown>;
  definitions: Record<string, string>;
  warnings: string[];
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

export interface ProfitabilityMonth {
  month: string;
  revenue: number;
  orders: number;
  cogs: number;
  gross_profit: number;
  gross_margin_pct: number | null;
  expense_data_available: boolean;
  operating_expenses: number | null;
  fixed_expenses: number | null;
  variable_expenses: number | null;
  net_profit: number | null;
  net_margin_pct: number | null;
}

export interface MonthlyExpensesData {
  period: Period;
  expense_data_status: string;
  expense_coverage_pct: number;
  expense_coverage: Record<string, unknown>;
  months: MonthlyExpenseMonth[];
  total_expenses: number | null;
  warnings: string[];
}

export interface MonthlyExpenseMonth {
  month: string;
  fixed: number;
  variable: number;
  total: number;
  categories: ExpenseCategoryRow[];
}

export interface ExpenseCategoryRow {
  category: string;
  amount: number;
  records: number;
  is_fixed: boolean;
  share_of_expenses_pct: number | null;
}

export interface ExpensesByCategoryData {
  period: Period;
  expense_data_status: string;
  expense_coverage_pct: number;
  expense_coverage: Record<string, unknown>;
  total_expenses: number | null;
  categories: ExpenseCategoryRow[];
  warnings: string[];
}

export interface CityProfitabilityData {
  period: Period;
  expense_data_status: string;
  expense_coverage_pct: number;
  expense_coverage: Record<string, unknown>;
  cities: CityProfitabilityRow[];
  totals: {
    revenue: number;
    cogs: number;
    delivery_cost: number;
    contribution_profit: number;
    operating_expenses: number | null;
    operating_result: number | null;
  };
  highlights: {
    highest_contribution_profit_city: { city: string; contribution_profit: number } | null;
    highest_contribution_margin_city: { city: string; contribution_margin_pct: number } | null;
    lowest_contribution_profit_city: { city: string; contribution_profit: number } | null;
  };
  definitions: Record<string, string>;
  warnings: string[];
}

export interface CityProfitabilityRow {
  city_id: number;
  city_code: string;
  city: string;
  revenue: number;
  cogs: number;
  delivery_cost: number;
  other_variable_costs: number;
  contribution_profit: number;
  contribution_margin_pct: number | null;
  operating_expenses: number | null;
  operating_result: number | null;
  note?: string;
}

export interface BreakEvenData {
  period?: Period;
  baseline: BreakEvenBaseline;
  current: BreakEvenCurrent;
  note: string;
}

export interface BreakEvenBaseline {
  start: string;
  end: string;
  average_order_value: number;
  variable_cost_per_order: number;
  fixed_costs: number;
  expected_monthly_orders: number;
  contribution_per_order: number;
  contribution_margin_ratio: number | null;
  actual_aov: number | null;
  actual_revenue: number;
  actual_orders: number;
}

export interface BreakEvenCurrent {
  contribution_per_order: number;
  contribution_margin_ratio: number | null;
  break_even_orders: number | null;
  break_even_revenue: number | null;
  expected_monthly_revenue: number;
  surplus_orders: number;
  surplus_revenue: number;
  reason: string | null;
}

export interface ScenarioData {
  period: Period;
  baseline: ScenarioBaseline;
  scenario: ScenarioOutput;
  formulas: Record<string, string>;
  note: string;
}

export interface ScenarioBaseline {
  revenue: number;
  discounts: number;
  cogs: number;
  gross_profit: number;
  delivery_cost: number;
  contribution_profit: number;
  contribution_margin_pct: number | null;
  operating_expenses: number | null;
  actual_orders: number;
}

export interface ScenarioOutput {
  revenue: number;
  discounts: number;
  gross_profit: number;
  delivery_cost: number;
  contribution_profit: number;
  contribution_margin_pct: number | null;
  operating_expenses: number | null;
  break_even_orders: number | null;
}

export interface ScenarioBody {
  selling_price_pct: number;
  order_volume_pct: number;
  delivery_cost_pct: number;
  discount_pct: number;
  operating_expense_pct: number;
}

export interface FinanceInsightsData {
  period: Period;
  insights: FinanceInsight[];
  note: string;
}

export interface FinanceInsight {
  id: string;
  title: string;
  observation: string;
  metric: {
    label: string;
    value: number;
    unit: string;
    secondary_label: string;
    secondary_value: number | null;
  };
  implication: string;
  action: string;
  priority: string;
  tone: string;
}
