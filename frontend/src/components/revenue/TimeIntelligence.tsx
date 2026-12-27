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
import type { HourData, WeekdayData } from "@/types/revenue";
import { formatINR, formatINRShort, formatPercent } from "@/utils/format";

interface WeekdayProps {
  data: WeekdayData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

export function WeekdayRevenueChart({
  data,
  loading,
  error,
  onRetry,
}: WeekdayProps) {
  const chart = useChartTheme();
  const weekdays = data?.weekdays ?? [];
  const chartData = weekdays.map((row) => ({
    day: row.weekday.slice(0, 3),
    revenue: row.revenue,
    orders: row.orders,
    weekend: ["Saturday", "Sunday"].includes(row.weekday),
  }));
  const comparison = data?.weekend_vs_weekday;
  const difference = comparison?.difference_pct ?? null;

  return (
    <ChartCard
      title="Weekday performance"
      subtitle="Net revenue by day of week; weekend bars are highlighted"
      footer={data?.note}
    >
      {loading && weekdays.length === 0 ? (
        <ChartSkeleton />
      ) : error ? (
        <ErrorPanel message={error} onRetry={onRetry} compact />
      ) : !data || data.weekdays.every((row) => row.revenue === 0) ? (
        <EmptyPanel message="No weekday revenue for the selected filters." />
      ) : (
        <>
          <div className="mb-3 flex flex-wrap gap-1.5">
            {data.best_weekday && (
              <span className="chip border-emerald-100 bg-emerald-50 text-emerald-700 dark:border-emerald-500/20 dark:bg-emerald-500/10 dark:text-emerald-300">
                Best day: {data.best_weekday.weekday} ·{" "}
                {formatINRShort(data.best_weekday.revenue)}
              </span>
            )}
            {data.weakest_weekday && (
              <span className="chip">Weakest: {data.weakest_weekday.weekday}</span>
            )}
            {difference !== null && comparison && (
              <span
                className={[
                  "chip",
                  difference >= 0
                    ? "border-emerald-100 bg-emerald-50 text-emerald-700 dark:border-emerald-500/20 dark:bg-emerald-500/10 dark:text-emerald-300"
                    : "border-amber-100 bg-amber-50 text-amber-700 dark:border-amber-500/20 dark:bg-amber-500/10 dark:text-amber-300",
                ].join(" ")}
              >
                Weekend per day {difference >= 0 ? "+" : ""}
                {formatPercent(difference, 2)} vs weekday
              </span>
            )}
          </div>
          <div className="h-[200px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={chart.grid} />
                <XAxis
                  dataKey="day"
                  tickLine={false}
                  axisLine={false}
                  tick={{ fontSize: 10, fill: chart.axis }}
                />
                <YAxis
                  tickLine={false}
                  axisLine={false}
                  width={54}
                  tick={{ fontSize: 10, fill: chart.axis }}
                  tickFormatter={(value: number) => formatINRShort(value)}
                />
                <Tooltip
                  cursor={{ fill: chart.cursor }}
                  content={<ChartTooltip formatter={(value) => formatINR(value)} />}
                />
                <Bar dataKey="revenue" name="Revenue" radius={[3, 3, 0, 0]} maxBarSize={38}>
                  {chartData.map((row) => (
                    <Cell key={row.day} fill={row.weekend ? "#f59e0b" : "#2563eb"} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          {comparison && (
            <p className="mt-3 rounded-lg bg-slate-50 px-3 py-2 text-2xs leading-relaxed text-slate-600 dark:bg-white/[0.04] dark:text-slate-300">
              Weekend days average{" "}
              <strong className="text-ink-900 dark:text-ink-50">
                {formatINR(comparison.weekend.avg_revenue_per_day)}
              </strong>{" "}
              per day versus{" "}
              <strong className="text-ink-900 dark:text-ink-50">
                {formatINR(comparison.weekday.avg_revenue_per_day)}
              </strong>{" "}
              on weekdays.{" "}
              {difference === null
                ? "A percentage comparison is unavailable because the weekday average is zero."
                : difference >= 0
                  ? "Weekend demand is stronger per trading day; plan staffing and campaigns around it."
                  : "Weekend demand is weaker per trading day, so weekday-specific offers matter more than weekend promotions."}
            </p>
          )}
        </>
      )}
    </ChartCard>
  );
}

interface HourProps {
  data: HourData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

export function HourlyRevenueChart({ data, loading, error, onRetry }: HourProps) {
  const chart = useChartTheme();
  const hours = data?.hours ?? [];
  const chartData = hours.map((row) => ({
    hour: row.label,
    revenue: row.revenue,
    orders: row.orders,
    peak: data?.peak_hour?.hour === row.hour,
  }));

  return (
    <ChartCard
      title="Peak ordering hours"
      subtitle="Revenue by hour from the order timestamps; the peak hour is highlighted"
      footer={data?.note}
    >
      {loading && hours.length === 0 ? (
        <ChartSkeleton />
      ) : error ? (
        <ErrorPanel message={error} onRetry={onRetry} compact />
      ) : !data || !data.timestamps_available ? (
        <EmptyPanel message="Order timestamps are not available for this selection, so hourly analysis cannot be shown." />
      ) : (
        <>
          <div className="mb-3 flex flex-wrap gap-1.5">
            {data.peak_hour && (
              <span className="chip border-amber-100 bg-amber-50 text-amber-700 dark:border-amber-500/20 dark:bg-amber-500/10 dark:text-amber-300">
                Peak {data.peak_hour.label} · {formatINRShort(data.peak_hour.revenue)} ·{" "}
                {formatPercent(data.peak_hour.share_of_revenue_pct, 1)} of revenue
              </span>
            )}
            <span className="chip">Timestamps on {formatPercent(data.hour_coverage_pct, 0)} of orders</span>
          </div>
          <div className="h-[200px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={chart.grid} />
                <XAxis
                  dataKey="hour"
                  tickLine={false}
                  axisLine={false}
                  tick={{ fontSize: 9, fill: chart.axis }}
                  interval={2}
                />
                <YAxis
                  tickLine={false}
                  axisLine={false}
                  width={54}
                  tick={{ fontSize: 10, fill: chart.axis }}
                  tickFormatter={(value: number) => formatINRShort(value)}
                />
                <Tooltip
                  cursor={{ fill: chart.cursor }}
                  content={<ChartTooltip formatter={(value) => formatINR(value)} />}
                />
                <Bar dataKey="revenue" name="Revenue" radius={[2, 2, 0, 0]} maxBarSize={18}>
                  {chartData.map((row) => (
                    <Cell key={row.hour} fill={row.peak ? "#f59e0b" : "#2563eb"} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-3 flex flex-wrap gap-1.5">
            {data.time_bands.map((band) => (
              <span key={band.label} className="chip text-2xs">
                {band.label} · {formatPercent(band.share_of_revenue_pct, 1)}
              </span>
            ))}
          </div>
          <p className="mt-2 rounded-lg bg-slate-50 px-3 py-2 text-2xs leading-relaxed text-slate-600 dark:bg-white/[0.04] dark:text-slate-300">
            Orders cluster around the peak hour, with the evening band carrying the largest
            share of revenue. Hours with no recorded orders stay in the chart as zero so the
            daily pattern is not overstated.
          </p>
        </>
      )}
    </ChartCard>
  );
}
