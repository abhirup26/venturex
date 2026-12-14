import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ChartCard } from "@/components/charts/ChartCard";
import { ChartTooltip } from "@/components/charts/ChartTooltip";
import { ChartSkeleton, EmptyPanel, ErrorPanel } from "@/components/common/States";
import type { GrowthData } from "@/types/revenue";
import { formatMonth, formatPercent } from "@/utils/format";

interface RevenueGrowthChartProps {
  data: GrowthData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

export function RevenueGrowthChart({
  data,
  loading,
  error,
  onRetry,
}: RevenueGrowthChartProps) {
  const months = data?.months ?? [];
  const chartData = months.map((month) => ({
    label: formatMonth(month.month),
    growth: month.mom_growth_pct,
    partial: month.partial_month,
  }));
  const available = chartData.filter((row) => row.growth !== null);
  const yoyCount = months.filter((month) => month.yoy_growth_pct !== null).length;
  const best = available.reduce<(typeof available)[number] | null>(
    (top, row) => (!top || (row.growth ?? 0) > (top.growth ?? 0) ? row : top),
    null
  );

  return (
    <ChartCard
      title="Revenue growth"
      subtitle="Month-on-month percentage change in net revenue"
      footer={`${available.length} of ${months.length} months have a comparable previous month. Year-on-year growth is available for ${yoyCount} month${
        yoyCount === 1 ? "" : "s"
      } and is null where the prior-year month is missing or empty.`}
    >
      {loading && months.length === 0 ? (
        <ChartSkeleton />
      ) : error ? (
        <ErrorPanel message={error} onRetry={onRetry} compact />
      ) : !data || available.length === 0 ? (
        <EmptyPanel message="Growth cannot be calculated: no month has a previous month with revenue." />
      ) : (
        <>
          <div className="mb-3 flex flex-wrap gap-1.5">
            {best && (
              <span className="chip border-emerald-100 bg-emerald-50 text-emerald-700">
                Strongest MoM {best.label} · {formatPercent(best.growth, 2)}
              </span>
            )}
            <span className="chip">
              {available.length} comparable month{available.length === 1 ? "" : "s"}
            </span>
          </div>
          <div className="h-[240px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#eef2f7" />
                <XAxis
                  dataKey="label"
                  tickLine={false}
                  axisLine={false}
                  tick={{ fontSize: 10, fill: "#64748b" }}
                  interval="preserveStartEnd"
                  minTickGap={12}
                />
                <YAxis
                  tickLine={false}
                  axisLine={false}
                  width={44}
                  tick={{ fontSize: 10, fill: "#64748b" }}
                  tickFormatter={(value: number) => `${Math.round(value)}%`}
                />
                <ReferenceLine y={0} stroke="#94a3b8" />
                <Tooltip
                  cursor={{ fill: "#f1f5f9" }}
                  content={
                    <ChartTooltip
                      formatter={(value) => formatPercent(value, 2)}
                    />
                  }
                />
                <Bar dataKey="growth" name="MoM growth" radius={[3, 3, 0, 0]} maxBarSize={28}>
                  {chartData.map((row, index) => (
                    <Cell
                      key={`${row.label}-${index}`}
                      fill={
                        row.growth === null
                          ? "#e2e8f0"
                          : row.growth >= 0
                            ? "#10b981"
                            : "#ef4444"
                      }
                      opacity={row.partial ? 0.55 : 1}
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
