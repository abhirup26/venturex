import {
  IndianRupee,
  Percent,
  ReceiptText,
  TrendingUp,
  X,
} from "lucide-react";

import { KpiCardGrid } from "@/components/dashboard/KpiCardGrid";
import { makeKpi, type KpiCardSpec } from "@/components/dashboard/kpi";
import type { FinanceSummaryData } from "@/types/finance";

interface FinancialKpisProps {
  data: FinanceSummaryData | null;
  error?: string | null;
  onRetry: () => void;
}

function kpi(
  id: string,
  label: string,
  value: number | null,
  format: "currency" | "percent" | "number",
  note: string | null,
  icon: KpiCardSpec["icon"]
): KpiCardSpec {
  return {
    kpi: makeKpi(id, label, value, format, note),
    icon,
    hint: note ?? "",
  };
}

export function FinancialKpis({ data, error, onRetry }: FinancialKpisProps) {
  if (error && !data) {
    return (
      <div className="rounded-lg border border-red-100 bg-red-50/60 p-6 text-center dark:border-red-500/20 dark:bg-red-500/10">
        <p className="text-sm font-medium text-ink-900 dark:text-ink-50">Could not load financial summary</p>
        <p className="mt-1 text-xs leading-relaxed text-slate-600 dark:text-slate-300">{error}</p>
        <button type="button" onClick={onRetry} className="mt-3 btn-ghost">
          Retry
        </button>
      </div>
    );
  }

  if (!data) {
    return <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4" />;
  }

  const unavailableNote = data.expense_data_status === "unavailable"
    ? "No operating-expense records overlap this window — shown as unavailable, not zero."
    : data.expense_data_status === "partial"
      ? `Operating-expense records cover ${data.expense_coverage_pct}% of this window; figures may understate.`
      : null;

  const cards: KpiCardSpec[] = [
    kpi("gross_sales", "Gross sales", data.gross_sales, "currency",
      "Net revenue + recorded discount amounts for the same scoped orders.", IndianRupee),
    kpi("discounts", "Discounts", data.discounts, "currency",
      "SUM(discount_usage.discount_applied) for completed, non-returned orders. Already reflected in order_value, shown for transparency.", X),
    kpi("refunds", "Refunds / Returns", data.refunds, "currency",
      "SUM(order_value) for returned orders in the window. Excluded from net revenue, shown for transparency.", X),
    kpi("net_revenue", "Net revenue", data.revenue, "currency",
      "SUM(orders.order_value) for completed, non-returned orders (post-discount amount charged).", IndianRupee),
    kpi("cogs", "Cost of goods sold", data.cogs, "currency",
      "SUM(order_item.line_cost) for completed, non-returned orders.", ReceiptText),
    kpi("gross_profit", "Gross profit", data.gross_profit, "currency",
      "Net revenue - COGS.", TrendingUp),
    kpi("operating_expenses", "Operating expenses", data.operating_expenses, "currency",
      unavailableNote ?? "SUM(expense.amount) recorded in the window (fixed + variable).", ReceiptText),
    kpi("contribution_profit", "Contribution profit", data.contribution_profit, "currency",
      "Gross profit - delivery cost.", TrendingUp),
    kpi("gross_margin", "Gross profit margin", data.gross_margin_pct, "percent",
      "Gross profit / net revenue * 100.", Percent),
    kpi("contribution_margin", "Contribution margin", data.contribution_margin_pct, "percent",
      "Contribution profit / net revenue * 100.", Percent),
  ];

  return (
    <KpiCardGrid cards={cards} error={error ?? undefined} onRetry={onRetry} />
  );
}
