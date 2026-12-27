import {
  Bar,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ChartCard } from "@/components/charts/ChartCard";
import { useChartTheme } from "@/components/charts/chartTheme";
import { ChartSkeleton, EmptyPanel, ErrorPanel } from "@/components/common/States";
import type { GrowthData, MonthlyData } from "@/types/revenue";
import { formatINR, formatINRShort, formatMonth, formatPercent } from "@/utils/format";

interface MonthlyRevenueChartProps {
  data: MonthlyData | null;
  growth: GrowthData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

interface MonthlyRow {
  label: string;
  revenue: number;
  orders: number;
  growth: number | null;
  partial: boolean;
}

interface TooltipEntry {
  dataKey?: string | number;
  value?: number | string;
  color?: string;
  payload?: MonthlyRow;
}

function MonthlyTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: TooltipEntry[];
  label?: string | number;
}) {
  if (!active || !payload || payload.length === 0) return null;
  const row = payload[0]?.payload;
  return (
    <div className="rounded-lg border border-line bg-[var(--vx-surface)] px-3 py-2 shadow-pop dark:border-white/10">
      <p className="mb-1 text-2xs font-semibold uppercase tracking-wide text-slate-400">
        {label}
      </p>
      <div className="space-y-1 text-xs">
        <div className="flex items-center justify-between gap-4">
          <span className="text-slate-500 dark:text-slate-400">Revenue</span>
          <span className="font-semibold tabular-nums text-ink-900 dark:text-ink-50">
            {formatINR(row?.revenue ?? 0)}
          </span>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span className="text-slate-500 dark:text-slate-400">Orders</span>
          <span className="font-semibold tabular-nums text-ink-900 dark:text-ink-50">
            {row?.orders ?? 0}
          </span>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span className="text-slate-500 dark:text-slate-400">MoM growth</span>
          <span className="font-semibold tabular-nums text-ink-900 dark:text-ink-50">
            {formatPercent(row?.growth, 2)}
          </span>
        </div>
      </div>
    </div>
  );
}

export function MonthlyRevenueChart({
  data,
  growth,
  loading,
  error,
  onRetry,
}: MonthlyRevenueChartProps) {
  const chart = useChartTheme();
  const months = data?.months ?? [];
  const growthByMonth = new Map(
    (growth?.months ?? []).map((month) => [month.month, month])
  );
  const chartData: MonthlyRow[] = months.map((month) => {
    const growthMonth = growthByMonth.get(month.period);
    return {
      label: formatMonth(month.period),
      revenue: month.revenue,
      orders: month.orders,
      growth: growthMonth?.mom_growth_pct ?? null,
      partial: growthMonth?.partial_month ?? false,
    };
  });

  const bestGrowth = [...chartData]
    .filter((row) => row.growth !== null)
    .sort((a, b) => (b.growth ?? 0) - (a.growth ?? 0))[0];
  const trading = chartData.filter((row) => row.revenue > 0 && !row.partial);
  const bestMonth = trading.reduce<(typeof trading)[number] | null>(
    (best, row) => (!best || row.revenue > best.revenue ? row : best),
    null
  );
  const lowestMonth = trading.reduce<(typeof trading)[number] | null>(
    (low, row) => (!low || row.revenue < low.revenue ? row : low),
    null
  );

  return (
    <ChartCard
      title="Monthly revenue and growth"
      subtitle="Net revenue bars with month-on-month growth on the right axis"
      footer={
        bestMonth && lowestMonth
          ? `${bestMonth.label} is the strongest full month at ${formatINRShort(
              bestMonth.revenue
            )}; ${lowestMonth.label} is the weakest full month at ${formatINRShort(
              lowestMonth.revenue
            )}. Partial months are excluded from that comparison. Growth is unavailable for the first month and for any month whose previous month had zero revenue.`
          : "Growth is unavailable for the first month and for any month whose previous month had zero revenue."
      }
    >
      {loading && months.length === 0 ? (
        <ChartSkeleton />
      ) : error ? (
        <ErrorPanel message={error} onRetry={onRetry} compact />
      ) : !data || data.totals.revenue === 0 ? (
        <EmptyPanel message="No monthly revenue for the selected filters." />
      ) : (
        <>
          {bestGrowth && (
            <div className="mb-3">
              <span className="chip border-emerald-100 bg-emerald-50 text-emerald-700 dark:border-emerald-500/20 dark:bg-emerald-500/10 dark:text-emerald-300">
                Best MoM growth {bestGrowth.label} ·{" "}
                {formatPercent(bestGrowth.growth, 2)}
              </span>
            </div>
          )}
          <div className="h-[240px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart
                data={chartData}
                margin={{ top: 4, right: 0, left: 0, bottom: 0 }}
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
                  minTickGap={12}
                />
                <YAxis
                  yAxisId="revenue"
                  tickLine={false}
                  axisLine={false}
                  width={54}
                  tick={{ fontSize: 10, fill: chart.axis }}
                  tickFormatter={(value: number) => formatINRShort(value)}
                />
                <YAxis
                  yAxisId="growth"
                  orientation="right"
                  width={40}
                  tickLine={false}
                  axisLine={false}
                  tick={{ fontSize: 10, fill: chart.axis }}
                  tickFormatter={(value: number) => `${Math.round(value)}%`}
                />
                <Tooltip content={<MonthlyTooltip />} />
                <Bar
                  yAxisId="revenue"
                  dataKey="revenue"
                  name="Revenue"
                  radius={[3, 3, 0, 0]}
                  maxBarSize={34}
                >
                  {chartData.map((row, index) => (
                    <Cell
                      key={`${row.label}-${index}`}
                      fill={row.partial ? "#bfdbfe" : "#2563eb"}
                    />
                  ))}
                </Bar>
                <Line
                  yAxisId="growth"
                  type="monotone"
                  dataKey="growth"
                  name="MoM growth"
                  stroke="#f59e0b"
                  strokeWidth={1.8}
                  dot={{ r: 2 }}
                  connectNulls={false}
                />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </>
      )}
    </ChartCard>
  );
}
