import { DataTable, TableCard } from "@/components/common/DataTable";
import type { PnLBreakdownData } from "@/types/finance";
import { formatINR, formatPercent } from "@/utils/format";

interface PnLBreakdownProps {
  data: PnLBreakdownData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

function fmt(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "number") return formatINR(value);
  return String(value);
}

export function PnLBreakdown({ data, loading, error, onRetry }: PnLBreakdownProps) {
  const rows = data
    ? [
        { line: "Gross sales", amount: data.gross_sales, basis: "Net revenue + recorded discounts" },
        { line: "Discounts", amount: data.discounts, basis: "SUM(discount_usage.discount_applied), scoped" },
        { line: "Refunds / Returns", amount: data.refunds, basis: "SUM(order_value) returned orders — excluded from net revenue" },
        { line: "Net revenue", amount: data.revenue, basis: "SUM(orders.order_value), completed non-returned" },
        { line: "Cost of goods sold", amount: data.cogs, basis: "SUM(order_item.line_cost), scoped" },
        { line: "Gross profit", amount: data.gross_profit, basis: "Net revenue - COGS" },
        {
          line: "Gross profit margin",
          amount: data.gross_margin_pct,
          basis: "Gross profit / net revenue * 100",
          isPercent: true,
        },
        { line: "Delivery cost", amount: data.delivery_cost, basis: "SUM(delivery.delivery_cost), scoped" },
        {
          line: "Contribution profit",
          amount: data.contribution_profit,
          basis: "Gross profit - delivery cost",
        },
        {
          line: "Contribution margin",
          amount: data.contribution_margin_pct,
          basis: "Contribution profit / net revenue * 100",
          isPercent: true,
        },
        {
          line: "Operating expenses",
          amount: data.operating_expenses,
          basis: data.expense_data_status === "unavailable"
            ? "No expense records overlap this window — null, not zero"
            : `SUM(expense.amount), fixed + variable`,
        },
        {
          line: "Operating result",
          amount: data.operating_result,
          basis: data.operating_result === null
            ? "Not calculable (operating expenses unavailable)"
            : "Gross profit - operating expenses",
        },
        {
          line: "Net profit",
          amount: data.net_profit,
          basis: data.net_profit === null
            ? "Not calculable (operating expenses unavailable)"
            : "Gross profit - operating expenses",
        },
        {
          line: "Net margin",
          amount: data.net_margin_pct,
          basis: "Net profit / net revenue * 100",
          isPercent: true,
        },
      ]
    : [];

  const columns = [
    { key: "line", header: "Line item", align: "left" as const, render: (row: (typeof rows)[0]) => row.line },
    {
      key: "amount",
      header: "Amount",
      align: "right" as const,
      render: (row: (typeof rows)[0]) =>
        row.isPercent ? formatPercent(row.amount) : fmt(row.amount),
    },
    {
      key: "basis",
      header: "Basis",
      align: "left" as const,
      render: (row: (typeof rows)[0]) => row.basis,
    },
  ];

  return (
    <TableCard
      title="Profit and loss breakdown"
      subtitle="Every line item with the database field that contributes to it"
      loading={loading}
      error={error}
      onRetry={onRetry}
      isEmpty={!data && !error}
      emptyMessage="No financial data for the selected filters."
      footnote={
        <span className="text-2xs leading-relaxed text-slate-400">
          Net revenue excludes returned orders entirely; discounts are shown between gross sales and
          net revenue and are not subtracted twice. Operating expenses and net profit are null when
          the expense table does not overlap the selected window.
        </span>
      }
    >
      <DataTable columns={columns} rows={rows} rowKey={(row) => row.line} minWidth={640} />
    </TableCard>
  );
}
