import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ChartCard } from "@/components/charts/ChartCard";
import { ChartTooltip } from "@/components/charts/ChartTooltip";
import { ChartSkeleton, EmptyPanel, ErrorPanel } from "@/components/common/States";
import type { TrendPoint } from "@/types/api";
import { formatMonth, formatNumber, incompleteMonthNote } from "@/utils/format";
import { CHART_ANIMATION, useChartTheme } from "@/components/charts/chartTheme";

interface OrdersTrendChartProps {
  points: TrendPoint[];
  loading: boolean;
  error?: string | null;
  periodEnd?: string;
  onRetry: () => void;
}

export function OrdersTrendChart({
  points,
  loading,
  error,
  periodEnd,
  onRetry,
}: OrdersTrendChartProps) {
  const chartTheme = useChartTheme();
  const data = points.map((point) => ({
    month: formatMonth(point.period),
    orders: point.orders,
  }));

  return (
    <ChartCard
      title="Orders trend"
      subtitle="Completed orders per month"
      footer={
        incompleteMonthNote(points, periodEnd) ??
        "Cancelled and returned orders are excluded from the order count."
      }
    >
      {loading && points.length === 0 ? (
        <ChartSkeleton />
      ) : error ? (
        <ErrorPanel message={error} onRetry={onRetry} />
      ) : data.length === 0 ? (
        <EmptyPanel message="No completed orders exist for the selected filters." />
      ) : (
        <div className="h-[260px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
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
                width={38}
                tick={{ fontSize: 11, fill: chartTheme.axis }}
                tickFormatter={(value: number) => formatNumber(value)}
              />
              <Tooltip
                cursor={{ fill: "#f1f5f9" }}
                content={<ChartTooltip formatter={(value) => formatNumber(value)} />}
              />
              <Bar
                dataKey="orders"
                name="Orders"
                fill="#3b82f6"
                radius={[4, 4, 0, 0]}
                maxBarSize={28}
                {...CHART_ANIMATION}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  );
}
