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
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#eef2f7" />
              <XAxis
                dataKey="month"
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 11, fill: "#64748b" }}
                interval="preserveStartEnd"
                minTickGap={12}
              />
              <YAxis
                tickLine={false}
                axisLine={false}
                width={58}
                tick={{ fontSize: 11, fill: "#64748b" }}
                tickFormatter={(value: number) => formatINRShort(value)}
              />
              <Tooltip
                cursor={{ stroke: "#cbd5e1", strokeDasharray: "3 3" }}
                content={<ChartTooltip formatter={(value) => formatINR(value)} />}
              />
              <Line
                type="monotone"
                dataKey="revenue"
                name="Revenue"
                stroke="#2563eb"
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 4, strokeWidth: 2, stroke: "#ffffff" }}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  );
}
