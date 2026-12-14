// Endpoint wrappers for the Part 8 Financial Analysis module.

import { getJson, http } from "@/services/api";
import type { ApiEnvelope, ApiParams } from "@/types/api";
import type {
  BreakEvenData,
  ExpensesByCategoryData,
  FinanceInsightsData,
  CityProfitabilityData,
  PnLBreakdownData,
  ScenarioData,
  ProfitabilityData,
  MonthlyExpensesData,
  FinanceSummaryData,
  ScenarioBody,
} from "@/types/finance";

export function fetchFinanceSummary(
  params: ApiParams,
  signal?: AbortSignal
): Promise<FinanceSummaryData> {
  return getJson<FinanceSummaryData>("/finance/summary", params, signal);
}

export function fetchProfitabilityBreakdown(
  params: ApiParams,
  signal?: AbortSignal
): Promise<PnLBreakdownData> {
  return getJson<PnLBreakdownData>("/finance/profitability-breakdown", params, signal);
}

export function fetchProfitability(
  params: ApiParams,
  signal?: AbortSignal
): Promise<ProfitabilityData> {
  return getJson<ProfitabilityData>("/finance/profitability", params, signal);
}

export function fetchMonthlyExpenses(
  params: ApiParams,
  signal?: AbortSignal
): Promise<MonthlyExpensesData> {
  return getJson<MonthlyExpensesData>("/finance/monthly-expenses", params, signal);
}

export function fetchExpensesByCategory(
  params: ApiParams,
  signal?: AbortSignal
): Promise<ExpensesByCategoryData> {
  return getJson<ExpensesByCategoryData>("/finance/expenses-by-category", params, signal);
}

export function fetchCityProfitability(
  params: ApiParams,
  signal?: AbortSignal
): Promise<CityProfitabilityData> {
  return getJson<CityProfitabilityData>("/finance/city-profitability", params, signal);
}

export function fetchFinanceInsights(
  params: ApiParams,
  signal?: AbortSignal
): Promise<FinanceInsightsData> {
  return getJson<FinanceInsightsData>("/finance/insights", params, signal);
}

export function fetchBreakEven(
  params: Record<string, string | number>,
  signal?: AbortSignal
): Promise<BreakEvenData> {
  return getJson<BreakEvenData>("/finance/break-even", params, signal);
}

export function postScenario(
  body: ScenarioBody,
  signal?: AbortSignal
): Promise<ScenarioData> {
  return http
    .post<ApiEnvelope<ScenarioData>>("/finance/scenario", body, { signal })
    .then((r) => r.data.data);
}

export function downloadFinanceCsv(
  breakdown: PnLBreakdownData | null,
  monthly: MonthlyExpensesData | null,
  city: CityProfitabilityData | null
): string {
  const rows: string[][] = [
    ["VentureX Financial Analysis Report"],
    ["Period", breakdown?.period?.start ?? "", breakdown?.period?.end ?? ""],
    ["Data source", "SQLite orders, order_item, delivery, expense"],
    [],
    ["P&L line", "Amount (INR)", "Basis"],
  ];

  if (breakdown) {
    rows.push(
      ["Gross sales", format(breakdown.gross_sales), "Net revenue + recorded discounts"],
      ["Discounts", format(breakdown.discounts), "SUM(discount_usage.discount_applied), scoped"],
      ["Refunds / Returns", format(breakdown.refunds), "SUM(order_value) returned orders; excluded from net revenue"],
      ["Net revenue", format(breakdown.revenue), "SUM(orders.order_value), completed non-returned"],
      ["Cost of goods sold", format(breakdown.cogs), "SUM(order_item.line_cost), scoped"],
      ["Gross profit", format(breakdown.gross_profit), "Net revenue - COGS"],
      ["Gross margin %", format(breakdown.gross_margin_pct), "Gross profit / net revenue * 100"],
      ["Delivery cost", format(breakdown.delivery_cost), "SUM(delivery.delivery_cost), scoped"],
      ["Contribution profit", format(breakdown.contribution_profit), "Gross profit - delivery cost"],
      ["Contribution margin %", format(breakdown.contribution_margin_pct), "Contribution / net revenue * 100"],
      [
        "Operating expenses",
        format(breakdown.operating_expenses),
        breakdown.expense_data_status === "unavailable"
          ? "No expense records overlap this window; null, not zero"
          : "SUM(expense.amount), fixed + variable",
      ],
      [
        "Operating result",
        format(breakdown.operating_result),
        breakdown.operating_result === null
          ? "Not calculable per-window (operating expenses unavailable)"
          : "Gross profit - operating expenses",
      ],
      [
        "Net profit",
        format(breakdown.net_profit),
        breakdown.net_profit === null
          ? "Not calculable (operating expenses unavailable)"
          : "Gross profit - operating expenses",
      ],
      ["Expense data status", breakdown.expense_data_status, ""],
      ["Expense coverage %", String(breakdown.expense_coverage_pct), ""],
      [],
      ["Monthly operating expenses", "", ""],
    );

    if (monthly && monthly.months.length > 0) {
      rows.push(["Month", "Fixed", "Variable", "Total", "Categories"]);
      for (const m of monthly.months) {
        rows.push([
          m.month,
          format(m.fixed),
          format(m.variable),
          format(m.total),
          m.categories.map((c) => `${c.category}:${format(c.amount)}`).join("; "),
        ]);
      }
    } else {
      rows.push(["No expense records in this window", "", "", "", ""]);
    }

    rows.push([], ["City profitability", "", "", "", ""]);
    if (city && city.cities.length > 0) {
      rows.push([
        "City",
        "Revenue",
        "COGS",
        "Delivery cost",
        "Contribution profit",
        "Contribution margin %",
      ]);
      for (const c of city.cities) {
        rows.push([
          c.city,
          format(c.revenue),
          format(c.cogs),
          format(c.delivery_cost),
          format(c.contribution_profit),
          format(c.contribution_margin_pct),
        ]);
      }
    }
  }

  return rows.map((r) => r.map((cell) => (cell ?? "").replace(/"/g, '""')).join(",")).join("\n");
}

function format(value: unknown): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "number") {
    return value >= 1000000 ? `${value.toFixed(2)}` : value.toFixed(2);
  }
  return String(value);
}

export function financeCsvFilename(period?: { start: string; end: string }): string {
  const start = period?.start ?? "default";
  const end = period?.end ?? "default";
  return `venturex-financial-${start}-to-${end}.csv`;
}
