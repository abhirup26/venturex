import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ChartCard } from "@/components/charts/ChartCard";
import { ChartTooltip } from "@/components/charts/ChartTooltip";
import { ChartSkeleton, EmptyPanel, ErrorPanel } from "@/components/common/States";
import type { TrendPoint } from "@/types/api";
import { formatINR, formatINRShort, formatMonth, incompleteMonthNote } from "@/utils/format";
import { CHART_ANIMATION, useChartTheme } from "@/components/charts/chartTheme";

interface RevenueTrendChartProps {
  points: TrendPoint[];
  loading: boolean;
  error?: string | null;
  periodEnd?: string;
  onRetry: () => void;
}

export function RevenueTrendChart({
  points,
  loading,
  error,
  periodEnd,
  onRetry,
}: RevenueTrendChartProps) {
  const chartTheme = useChartTheme();
  const data = points.map((point) => ({
    month: formatMonth(point.period),
    revenue: point.revenue,
  }));

  return (
    <ChartCard
      title="Monthly revenue trend"
      subtitle="Net revenue from completed, non-returned orders"
      footer={
        incompleteMonthNote(points, periodEnd) ??
        "Revenue is the post-discount order value, aggregated by calendar month."
      }
    >
      {loading && points.length === 0 ? (
        <ChartSkeleton />
      ) : error ? (
        <ErrorPanel message={error} onRetry={onRetry} />
      ) : data.length === 0 ? (
        <EmptyPanel message="No revenue was recorded for the selected period and city." />
      ) : (
        <div className="h-[260px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={chartTheme.grid} />
              <XAxis
                dataKey="month"
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 11, fill: chartTheme.axis }}
                interval="preserveStartEnd"
                minTickGap={12}
                tickMargin={6}
              />
              <YAxis
                tickLine={false}
                axisLine={false}
                width={58}
                tick={{ fontSize: 11, fill: chartTheme.axis }}
                tickFormatter={(value: number) => formatINRShort(value)}
              />
              <Tooltip
                cursor={{ stroke: chartTheme.cursor, strokeDasharray: "3 3" }}
                content={<ChartTooltip formatter={(value) => formatINR(value)} />}
              />
              <Line
                type="monotone"
                dataKey="revenue"
                name="Revenue"
                stroke="#2563eb"
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 4.5, strokeWidth: 2, stroke: "#ffffff" }}
                {...CHART_ANIMATION}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  );
}
