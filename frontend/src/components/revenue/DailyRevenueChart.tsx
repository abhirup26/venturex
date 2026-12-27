import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ChartCard } from "@/components/charts/ChartCard";
import { ChartTooltip } from "@/components/charts/ChartTooltip";
import { useChartTheme } from "@/components/charts/chartTheme";
import { ChartSkeleton, EmptyPanel, ErrorPanel } from "@/components/common/States";
import type { DailyData } from "@/types/revenue";
import { formatDate, formatINR, formatINRShort } from "@/utils/format";

interface DailyRevenueChartProps {
  data: DailyData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

function dayLabel(iso: string): string {
  const date = new Date(`${iso}T00:00:00`);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString("en-IN", { day: "2-digit", month: "short" });
}

export function DailyRevenueChart({
  data,
  loading,
  error,
  onRetry,
}: DailyRevenueChartProps) {
  const chart = useChartTheme();
  const points = data?.days ?? [];
  const trading = points.filter((point) => point.revenue > 0);
  const peak = trading.reduce<(typeof trading)[number] | null>(
    (best, point) => (!best || point.revenue > best.revenue ? point : best),
    null
  );
  const dip = trading.reduce<(typeof trading)[number] | null>(
    (worst, point) => (!worst || point.revenue < worst.revenue ? point : worst),
    null
  );
  const chartData = points.map((point) => ({
    label: dayLabel(point.period),
    period: point.period,
    revenue: point.revenue,
    orders: point.orders,
  }));

  return (
    <ChartCard
      title="Daily revenue trend"
      subtitle="Every calendar day in the selected window; empty days are shown as zero"
      footer="Peaks and dips are the highest and lowest trading days with revenue above zero."
      className="min-h-[340px]"
    >
      {loading && points.length === 0 ? (
        <ChartSkeleton />
      ) : error ? (
        <ErrorPanel message={error} onRetry={onRetry} compact />
      ) : !data || data.totals.revenue === 0 ? (
        <EmptyPanel message="No completed revenue for this date range, city, category and status." />
      ) : (
        <>
          <div className="mb-3 flex flex-wrap gap-1.5">
            {peak && (
              <span className="chip border-emerald-100 bg-emerald-50 text-emerald-700 dark:border-emerald-500/20 dark:bg-emerald-500/10 dark:text-emerald-300">
                Peak {formatDate(peak.period)} · {formatINRShort(peak.revenue)}
              </span>
            )}
            {dip && (
              <span className="chip border-red-100 bg-red-50 text-red-600 dark:border-red-500/20 dark:bg-red-500/10 dark:text-red-300">
                Lowest trading day {formatDate(dip.period)} ·{" "}
                {formatINRShort(dip.revenue)}
              </span>
            )}
          </div>
          <div className="h-[260px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={chartData}
                margin={{ top: 4, right: 8, left: 0, bottom: 0 }}
              >
                <CartesianGrid
                  strokeDasharray="3 3"
                  vertical={false}
                  stroke={chart.grid}
                />
                <XAxis
                  dataKey="label"
                  tickLine={false}
                  axisLine={false}
                  tick={{ fontSize: 10, fill: chart.axis }}
                  interval="preserveStartEnd"
                  minTickGap={42}
                />
                <YAxis
                  tickLine={false}
                  axisLine={false}
                  width={58}
                  tick={{ fontSize: 10, fill: chart.axis }}
                  tickFormatter={(value: number) => formatINRShort(value)}
                />
                <Tooltip
                  cursor={{ stroke: chart.cursor, strokeDasharray: "3 3" }}
                  content={<ChartTooltip formatter={(value) => formatINR(value)} />}
                />
                {peak && <ReferenceLine x={dayLabel(peak.period)} stroke="#10b981" strokeDasharray="4 3" />}
                <Line
                  type="monotone"
                  dataKey="revenue"
                  name="Revenue"
                  stroke="#2563eb"
                  strokeWidth={1.8}
                  dot={false}
                  activeDot={{ r: 4, strokeWidth: 2, stroke: chart.tooltipTip }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </>
      )}
    </ChartCard>
  );
}
