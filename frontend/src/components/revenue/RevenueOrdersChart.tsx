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
import { useChartTheme } from "@/components/charts/chartTheme";
import { ChartSkeleton, EmptyPanel, ErrorPanel } from "@/components/common/States";
import type { GrowthData, MonthlyData } from "@/types/revenue";
import { formatINR, formatINRShort, formatMonth, formatPercent, pctChange } from "@/utils/format";

interface RevenueOrdersChartProps {
  data: MonthlyData | null;
  growth: GrowthData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

interface Row {
  label: string;
  revenue: number;
  orders: number;
  aov: number | null;
}

interface TooltipEntry {
  dataKey?: string | number;
  value?: number | string;
  color?: string;
  payload?: Row;
}

function MixedTooltip({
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
          <span className="text-slate-500 dark:text-slate-400">Average order value</span>
          <span className="font-semibold tabular-nums text-ink-900 dark:text-ink-50">
            {formatINR(row?.aov)}
          </span>
        </div>
      </div>
    </div>
  );
}

export function RevenueOrdersChart({
  data,
  growth,
  loading,
  error,
  onRetry,
}: RevenueOrdersChartProps) {
  const chart = useChartTheme();
  const months = data?.months ?? [];
  const chartData: Row[] = months.map((month) => ({
    label: formatMonth(month.period),
    revenue: month.revenue,
    orders: month.orders,
    aov: month.avg_order_value,
  }));

  const complete = (growth?.months ?? []).filter(
    (month) => !month.partial_month && month.revenue > 0
  );
  const latest = complete[complete.length - 1];
  const before = complete[complete.length - 2];
  let takeaway: string | null = null;
  if (latest && before && before.orders > 0 && before.revenue > 0) {
    const revenueChange = pctChange(latest.revenue, before.revenue);
    const orderChange = pctChange(latest.orders, before.orders);
    const aovBefore = before.revenue / before.orders;
    const aovNow = latest.orders > 0 ? latest.revenue / latest.orders : null;
    const aovChange = pctChange(aovNow, aovBefore);
    if (revenueChange !== null && orderChange !== null) {
      const driver =
        Math.abs(orderChange) >= Math.abs(aovChange ?? 0)
          ? "Order volume"
          : "Average order value";
      takeaway = `${latest.month}: revenue ${revenueChange >= 0 ? "+" : ""}${formatPercent(
        revenueChange,
        1
      )}, orders ${orderChange >= 0 ? "+" : ""}${formatPercent(
        orderChange,
        1
      )}, AOV ${aovChange === null ? "—" : `${aovChange >= 0 ? "+" : ""}${formatPercent(aovChange, 1)}`}. ${driver} moved more.`;
    }
  }

  return (
    <ChartCard
      title="Revenue vs orders"
      subtitle="Monthly net revenue (line) against completed order volume (bars)"
      footer={
        takeaway ??
        "When revenue rises faster than orders, average order value is contributing; when orders drive the change, volume is."
      }
    >
      {loading && months.length === 0 ? (
        <ChartSkeleton />
      ) : error ? (
        <ErrorPanel message={error} onRetry={onRetry} compact />
      ) : !data || data.totals.revenue === 0 ? (
        <EmptyPanel message="No revenue or orders for the selected filters." />
      ) : (
        <div className="h-[240px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={chartData} margin={{ top: 4, right: 0, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={chart.grid} />
              <XAxis
                dataKey="label"
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 10, fill: chart.axis }}
                interval="preserveStartEnd"
                minTickGap={12}
              />
              <YAxis
                yAxisId="orders"
                tickLine={false}
                axisLine={false}
                width={34}
                tick={{ fontSize: 10, fill: chart.axis }}
                allowDecimals={false}
              />
              <YAxis
                yAxisId="revenue"
                orientation="right"
                width={54}
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 10, fill: chart.axis }}
                tickFormatter={(value: number) => formatINRShort(value)}
              />
              <Tooltip content={<MixedTooltip />} />
              <Bar
                yAxisId="orders"
                dataKey="orders"
                name="Orders"
                fill={chart.cursor}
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
                activeDot={{ r: 4 }}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  );
}
