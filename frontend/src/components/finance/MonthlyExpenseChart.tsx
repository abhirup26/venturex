import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ChartCard } from "@/components/charts/ChartCard";
import { ChartTooltip } from "@/components/charts/ChartTooltip";
import { useChartTheme } from "@/components/charts/chartTheme";
import { ChartSkeleton, EmptyPanel, ErrorPanel } from "@/components/common/States";
import type { MonthlyExpensesData } from "@/types/finance";
import { formatINR, formatINRShort, formatMonth } from "@/utils/format";

interface MonthlyExpenseChartProps {
  data: MonthlyExpensesData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

export function MonthlyExpenseChart({
  data,
  loading,
  error,
  onRetry,
}: MonthlyExpenseChartProps) {
  const chart = useChartTheme();
  const rows = data?.months.map((m) => ({
    month: formatMonth(m.month),
    fixed: m.fixed,
    variable: m.variable,
    total: m.total,
  })) ?? [];

  const note = data?.expense_data_status === "unavailable"
    ? "No operating-expense records overlap this window, so monthly expenses are unavailable."
    : data?.expense_data_status === "partial"
      ? `Expense records cover ${data.expense_coverage_pct}% of this window; monthly figures use recorded expenses only.`
      : "Monthly operating expenses split into fixed and variable.";

  return (
    <ChartCard
      title="Monthly expense trend"
      subtitle="Fixed vs variable operating expenses per month"
      footer={note}
    >
      {loading && rows.length === 0 ? (
        <ChartSkeleton />
      ) : error ? (
        <ErrorPanel message={error} onRetry={onRetry} />
      ) : rows.length === 0 ? (
        <EmptyPanel message="No operating-expense records for the selected filters." />
      ) : (
        <div className="h-[260px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={chart.grid} />
              <XAxis
                dataKey="month"
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 11, fill: chart.axis }}
                interval="preserveStartEnd"
                minTickGap={12}
              />
              <YAxis
                tickLine={false}
                axisLine={false}
                width={58}
                tick={{ fontSize: 11, fill: chart.axis }}
                tickFormatter={(value: number) => formatINRShort(value)}
              />
              <Tooltip
                cursor={{ fill: chart.cursor }}
                content={<ChartTooltip formatter={(value) => formatINR(value)} />}
              />
              <Bar dataKey="fixed" name="Fixed" fill="#93c5fd" radius={[4, 4, 0, 0]} maxBarSize={22} />
              <Bar dataKey="variable" name="Variable" fill="#fca5a5" radius={[4, 4, 0, 0]} maxBarSize={22} />
              <Line
                type="monotone"
                dataKey="total"
                name="Total"
                stroke={chart.tooltipText}
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 4, strokeWidth: 2, stroke: chart.tooltipTip }}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  );
}
