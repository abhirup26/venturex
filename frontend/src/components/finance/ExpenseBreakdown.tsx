import {
  BarChart,
  Bar,
  Cell,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ChartCard } from "@/components/charts/ChartCard";
import { ChartTooltip } from "@/components/charts/ChartTooltip";
import { useChartTheme } from "@/components/charts/chartTheme";
import { ChartSkeleton, EmptyPanel, ErrorPanel } from "@/components/common/States";
import type { ExpensesByCategoryData } from "@/types/finance";
import { formatINR, formatINRShort, formatPercent } from "@/utils/format";
import { useState } from "react";

const CATEGORY_COLORS = [
  "#3b82f6",
  "#f59e0b",
  "#10b981",
  "#ef4444",
  "#8b5cf6",
  "#ec4899",
  "#14b8a6",
  "#f97316",
  "#6366f1",
  "#84cc16",
];

interface ExpenseBreakdownProps {
  data: ExpensesByCategoryData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

export function ExpenseBreakdown({ data, loading, error, onRetry }: ExpenseBreakdownProps) {
  const chart = useChartTheme();
  const [view, setView] = useState<"donut" | "bar">("donut");
  const categories = data?.categories ?? [];
  const total = data?.total_expenses ?? null;
  const rows = categories.map((c, i) => ({
    category: c.category,
    amount: c.amount,
    fixed: c.is_fixed,
    fill: CATEGORY_COLORS[i % CATEGORY_COLORS.length],
  }));

  const note = data?.expense_data_status === "unavailable"
    ? "No operating-expense records overlap this window, so expense breakdown is unavailable."
    : data?.expense_data_status === "partial"
      ? `Expense records cover ${data.expense_coverage_pct}% of this window; the breakdown uses recorded expenses only.`
      : "Operating expenses by category, with a fixed/variable split.";

  return (
    <ChartCard
      title="Expense distribution"
      subtitle="Operating expenses by category"
      footer={note}
    >
      {loading && rows.length === 0 ? (
        <ChartSkeleton />
      ) : error ? (
        <ErrorPanel message={error} onRetry={onRetry} />
      ) : rows.length === 0 ? (
        <EmptyPanel message="No operating-expense records for the selected filters." />
      ) : (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <span className="text-2xs font-medium uppercase tracking-wide text-slate-400">
              Show as
            </span>
            <button
              type="button"
              onClick={() => setView("donut")}
              className={`text-xs font-medium rounded-md px-2.5 py-1 transition ${
                view === "donut" ? "bg-blue-600 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-white/[0.07] dark:text-slate-300 dark:hover:bg-white/10"
              }`}
            >
              Donut
            </button>
            <button
              type="button"
              onClick={() => setView("bar")}
              className={`text-xs font-medium rounded-md px-2.5 py-1 transition ${
                view === "bar" ? "bg-blue-600 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-white/[0.07] dark:text-slate-300 dark:hover:bg-white/10"
              }`}
            >
              Bar
            </button>
            <span className="ml-auto text-2xs text-slate-400">
              {total ? `Total: ${formatINR(total)}` : "No total"}
            </span>
          </div>

          <div className="h-[220px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              {view === "donut" ? (
                <BarChart
                  data={rows}
                  margin={{ top: 4, right: 4, left: 4, bottom: 4 }}
                  layout="vertical"
                >
                  <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke={chart.grid} />
                  <XAxis type="number" tickLine={false} axisLine={false} tick={{ fontSize: 11, fill: chart.axis }} tickFormatter={(v) => formatINRShort(v)} />
                  <YAxis
                    type="category"
                    dataKey="category"
                    tickLine={false}
                    axisLine={false}
                    width={86}
                    tick={{ fontSize: 11, fill: chart.axis }}
                  />
                  <Tooltip content={<ChartTooltip formatter={(value) => formatINR(value)} />} />
                  <Bar dataKey="amount" radius={[0, 4, 4, 0]} barSize={14}>
                    {rows.map((entry, index) => (
                      <Cell key={index} fill={entry.fill} />
                    ))}
                  </Bar>
                  <Legend />
                </BarChart>
              ) : (
                <BarChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={chart.grid} />
                  <XAxis
                    dataKey="category"
                    tickLine={false}
                    axisLine={false}
                    tick={{ fontSize: 11, fill: chart.axis }}
                    interval="preserveStartEnd"
                    minTickGap={10}
                  />
                  <YAxis
                    tickLine={false}
                    axisLine={false}
                    width={58}
                    tick={{ fontSize: 11, fill: chart.axis }}
                    tickFormatter={(value: number) => formatINRShort(value)}
                  />
                  <Tooltip content={<ChartTooltip formatter={(value) => formatINR(value)} />} />
                  <Bar dataKey="amount" radius={[4, 4, 0, 0]} maxBarSize={26}>
                    {rows.map((entry, index) => (
                      <Cell key={index} fill={entry.fill} />
                    ))}
                  </Bar>
                  <Legend />
                </BarChart>
              )}
            </ResponsiveContainer>
          </div>

          <div className="border-t border-line/70 pt-2.5">
            <table className="w-full border-collapse text-xs">
              <thead>
                <tr className="border-b border-line/70">
                  <th className="table-header px-2">Category</th>
                  <th className="table-header px-2 text-right">Amount</th>
                  <th className="table-header px-2 text-right">Share</th>
                  <th className="table-header px-2 text-right">Type</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.category} className="hover:bg-slate-50/70 dark:hover:bg-white/[0.04]">
                    <td className="table-cell px-2">
                      <span className="inline-block h-2.5 w-2.5 rounded-full mr-2" style={{ backgroundColor: row.fill }} />
                      {row.category}
                    </td>
                    <td className="table-cell px-2 text-right tabular-nums">{formatINR(row.amount)}</td>
                    <td className="table-cell px-2 text-right tabular-nums">
                      {formatPercent(row.amount !== undefined && total ? (row.amount / total) * 100 : null)}
                    </td>
                    <td className="table-cell px-2 text-right">
                      {row.fixed ? "Fixed" : "Variable"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </ChartCard>
  );
}
