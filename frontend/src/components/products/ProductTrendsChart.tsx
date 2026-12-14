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
import {
  ChartSkeleton,
  EmptyPanel,
  ErrorPanel,
} from "@/components/common/States";
import type { TrendsData } from "@/types/products";
import { formatINR, formatINRShort, formatMonth, formatNumber } from "@/utils/format";

export function ProductTrendsChart({
  data,
  loading,
  error,
  onRetry,
}: {
  data: TrendsData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}) {
  const points = (data?.months ?? []).map((month) => ({
    month: formatMonth(month.month),
    revenue: month.revenue,
    units: month.units,
    orders: month.orders,
    growth: month.revenue_growth_pct,
  }));

  return (
    <ChartCard
      title="Monthly product revenue and units"
      subtitle="Same order scope as the revenue pages, so months reconcile"
      footer={
        data
          ? `Total: ${formatINR(data.total_revenue)} · ${formatNumber(
              data.total_units
            )} units · ${formatNumber(data.total_orders)} orders`
          : undefined
      }
    >
      {loading && points.length === 0 ? (
        <ChartSkeleton />
      ) : error ? (
        <ErrorPanel message={error} onRetry={onRetry} />
      ) : points.length === 0 ? (
        <EmptyPanel message="No product sales in the selected window." />
      ) : (
        <div className="h-[280px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart
              data={points}
              margin={{ top: 8, right: 8, left: 0, bottom: 0 }}
            >
              <CartesianGrid
                strokeDasharray="3 3"
                vertical={false}
                stroke="#eef2f7"
              />
              <XAxis
                dataKey="month"
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 11, fill: "#64748b" }}
                interval="preserveStartEnd"
                minTickGap={12}
              />
              <YAxis
                yAxisId="revenue"
                tickLine={false}
                axisLine={false}
                width={58}
                tick={{ fontSize: 11, fill: "#64748b" }}
                tickFormatter={(value: number) => formatINRShort(value)}
              />
              <YAxis
                yAxisId="units"
                orientation="right"
                tickLine={false}
                axisLine={false}
                width={44}
                tick={{ fontSize: 11, fill: "#94a3b8" }}
                tickFormatter={(value: number) => formatNumber(value)}
              />
              <Tooltip
                cursor={{ fill: "#f1f5f9" }}
                content={<ChartTooltip formatter={(value) => formatNumber(value)} />}
              />
              <Bar
                yAxisId="units"
                dataKey="units"
                name="Units"
                fill="#dbeafe"
                radius={[3, 3, 0, 0]}
                maxBarSize={26}
              />
              <Line
                yAxisId="revenue"
                type="monotone"
                dataKey="revenue"
                name="Revenue"
                stroke="#2563eb"
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 4, strokeWidth: 2, stroke: "#ffffff" }}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  );
}
