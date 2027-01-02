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
import { ChartSkeleton, EmptyPanel, ErrorPanel } from "@/components/common/States";
import type { ProfitabilityMonth } from "@/types/api";
import { formatINR, formatINRShort, formatMonth } from "@/utils/format";
import { CHART_ANIMATION, useChartTheme } from "@/components/charts/chartTheme";

interface RevenueProfitChartProps {
  months: ProfitabilityMonth[];
  loading: boolean;
  error?: string | null;
  expenseStatus?: "complete" | "partial" | "unavailable";
  onRetry: () => void;
}

export function RevenueProfitChart({
  months,
  loading,
  error,
  expenseStatus,
  onRetry,
}: RevenueProfitChartProps) {
  const chartTheme = useChartTheme();
  const data = months.map((month) => ({
    month: formatMonth(month.month),
    revenue: month.revenue,
    gross_profit: month.gross_profit,
  }));

  const note =
    expenseStatus === "unavailable"
      ? "Gross profit is shown. Net profit is unavailable for this period because operating-expense records do not overlap it."
      : "Gross profit per month; operating expenses are applied only in months with expense records.";

  return (
    <ChartCard
      title="Revenue vs profit"
      subtitle="Monthly net revenue against gross profit"
      footer={note}
    >
      {loading && months.length === 0 ? (
        <ChartSkeleton />
      ) : error ? (
        <ErrorPanel message={error} onRetry={onRetry} />
      ) : data.length === 0 ? (
        <EmptyPanel message="No revenue or profit data for the selected filters." />
      ) : (
        <div className="h-[260px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart
              data={data}
              margin={{ top: 8, right: 8, left: 0, bottom: 0 }}
              barGap={2}
            >
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={chartTheme.grid} />
              <XAxis
                dataKey="month"
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 11, fill: chartTheme.axis }}
                interval="preserveStartEnd"
                minTickGap={12}
              />
              <YAxis
                tickLine={false}
                axisLine={false}
                width={58}
                tick={{ fontSize: 11, fill: chartTheme.axis }}
                tickFormatter={(value: number) => formatINRShort(value)}
              />
              <Tooltip
                cursor={{ fill: "#f8fafc" }}
                content={<ChartTooltip formatter={(value) => formatINR(value)} />}
              />
              <Bar
                dataKey="revenue"
                name="Revenue"
                fill="#bfdbfe"
                radius={[4, 4, 0, 0]}
                maxBarSize={26}
                {...CHART_ANIMATION}
              />
              <Line
                type="monotone"
                dataKey="gross_profit"
                name="Gross profit"
                stroke="#0f766e"
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 4.5, strokeWidth: 2, stroke: "#ffffff" }}
                {...CHART_ANIMATION}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  );
}
