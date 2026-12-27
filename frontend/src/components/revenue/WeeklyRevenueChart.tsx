import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ChartCard } from "@/components/charts/ChartCard";
import { ChartTooltip } from "@/components/charts/ChartTooltip";
import { useChartTheme } from "@/components/charts/chartTheme";
import { ChartSkeleton, EmptyPanel, ErrorPanel } from "@/components/common/States";
import type { WeeklyData } from "@/types/revenue";
import { formatDate, formatINR, formatINRShort } from "@/utils/format";

interface WeeklyRevenueChartProps {
  data: WeeklyData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

export function WeeklyRevenueChart({
  data,
  loading,
  error,
  onRetry,
}: WeeklyRevenueChartProps) {
  const chart = useChartTheme();
  const weeks = data?.weeks ?? [];
  const chartData = weeks.map((week) => ({
    label: week.week_label,
    revenue: week.revenue,
    orders: week.orders,
    partial: week.partial_week,
  }));

  return (
    <ChartCard
      title="Weekly revenue trend"
      subtitle="Monday-start weeks; paler bars are partial weeks at the edges of the window"
      footer={
        data
          ? "Weeks are calendar weeks. A partial first or last week naturally carries fewer days of trade."
          : undefined
      }
    >
      {loading && weeks.length === 0 ? (
        <ChartSkeleton />
      ) : error ? (
        <ErrorPanel message={error} onRetry={onRetry} compact />
      ) : !data || data.totals.revenue === 0 ? (
        <EmptyPanel message="No weekly revenue for the selected filters." />
      ) : (
        <>
          <div className="mb-3 flex flex-wrap gap-1.5">
            {data.strongest_week && (
              <span className="chip border-emerald-100 bg-emerald-50 text-emerald-700 dark:border-emerald-500/20 dark:bg-emerald-500/10 dark:text-emerald-300">
                Strongest week {formatDate(data.strongest_week.week_start)} ·{" "}
                {formatINRShort(data.strongest_week.revenue)}
              </span>
            )}
            {data.weakest_week && (
              <span className="chip border-amber-100 bg-amber-50 text-amber-700 dark:border-amber-500/20 dark:bg-amber-500/10 dark:text-amber-300">
                Weakest full week {formatDate(data.weakest_week.week_start)} ·{" "}
                {formatINRShort(data.weakest_week.revenue)}
              </span>
            )}
          </div>
          <div className="h-[240px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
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
                  minTickGap={28}
                />
                <YAxis
                  tickLine={false}
                  axisLine={false}
                  width={56}
                  tick={{ fontSize: 10, fill: chart.axis }}
                  tickFormatter={(value: number) => formatINRShort(value)}
                />
                <Tooltip
                  cursor={{ fill: chart.cursor }}
                  content={<ChartTooltip formatter={(value) => formatINR(value)} />}
                />
                <Bar dataKey="revenue" name="Revenue" radius={[3, 3, 0, 0]} maxBarSize={18}>
                  {chartData.map((week, index) => (
                    <Cell
                      key={`${week.label}-${index}`}
                      fill={week.partial ? "#bfdbfe" : "#2563eb"}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </>
      )}
    </ChartCard>
  );
}
