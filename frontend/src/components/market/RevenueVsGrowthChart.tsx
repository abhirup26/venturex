import { useMemo } from "react";
import { ScatterChart, Scatter, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell } from "recharts";

import type { CityOpportunityRow } from "@/types/market";
import { ChartCard } from "@/components/charts/ChartCard";
import { useChartTheme } from "@/components/charts/chartTheme";


interface RevenueVsGrowthChartProps {
  rows: CityOpportunityRow[];
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}

function TooltipContent({ active, payload }: { active?: boolean; payload?: Array<{ payload: CityOpportunityRow }> }) {
  if (!active || !payload || !payload.length) return null;
  const row = payload[0].payload;
  return (
    <div className="rounded-lg border border-line/80 bg-[var(--vx-surface)] p-3 text-xs shadow-pop dark:border-white/10">
      <p className="font-medium text-ink-900 dark:text-ink-50">{row.city}</p>
      <p className="mt-1 text-slate-600 dark:text-slate-300">
        Revenue:{" "}
        <strong className="text-ink-900 dark:text-ink-50">
          {row.revenue !== null ? `₹${row.revenue.toLocaleString("en-IN")}` : "—"}
        </strong>
      </p>
      <p className="mt-0.5 text-slate-600 dark:text-slate-300">
        Growth:{" "}
        <strong className="text-ink-900 dark:text-ink-50">
          {row.order_growth_rate !== null ? `${row.order_growth_rate.toFixed(1)}%` : "—"}
        </strong>
      </p>
      <p className="mt-0.5 text-slate-600 dark:text-slate-300">
        AOV:{" "}
        <strong className="text-ink-900 dark:text-ink-50">
          {row.average_order_value !== null
            ? `₹${row.average_order_value.toLocaleString("en-IN")}`
            : "—"}
        </strong>
      </p>
    </div>
  );
}

export function RevenueVsGrowthChart({
  rows,
  loading,
  error,
  onRetry,
}: RevenueVsGrowthChartProps) {
  const chart = useChartTheme();
  const data = useMemo(() => {
    return rows
      .filter((r) => r.revenue !== null && r.order_growth_rate !== null)
      .map((r, i) => ({
        ...r,
        fill: i % 2 === 0 ? "#3b82f6" : "#f59e0b",
      }));
  }, [rows]);

  return (
    <ChartCard
      title="Revenue vs order growth"
      subtitle="Each point is one city. X = seeded order growth rate, Y = QuickBite net revenue."
      footer="Larger, faster-growing cities represent stronger expansion candidates."
      loading={loading}
      error={error}
      onRetry={onRetry}
    >
      {data.length === 0 && !loading && !error ? (
        <div className="flex items-center justify-center h-48 text-sm text-slate-400">
          Not enough data to plot.
        </div>
      ) : (
        <ResponsiveContainer width="100%" height={280}>
          <ScatterChart margin={{ top: 8, right: 8, bottom: 8, left: 8 }}>
            <CartesianGrid strokeDasharray="3 3" stroke={chart.grid} />
            <XAxis
              type="number"
              dataKey="order_growth_rate"
              name="Growth %"
              domain={["auto", "auto"]}
              tick={{ fontSize: 11, fill: chart.axis }}
              label={{
                value: "Order growth rate (%)",
                angle: -90,
                position: "insideLeft",
                fontSize: 11,
                fill: chart.axis,
              }}
            />
            <YAxis
              type="number"
              dataKey="revenue"
              name="Revenue"
              domain={[0, "auto"]}
              tick={{ fontSize: 11, fill: chart.axis }}
              tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}K`}
              label={{
                value: "Net revenue (INR)",
                angle: -90,
                position: "insideLeft",
                fontSize: 11,
                fill: chart.axis,
              }}
            />
            <Tooltip content={<TooltipContent />} cursor={{ stroke: "#94a3b8", strokeWidth: 1 }} />
            <Scatter data={data}>
              {data.map((entry, index) => (
                <Cell key={index} fill={entry.fill} radius={5} />
              ))}
            </Scatter>
          </ScatterChart>
        </ResponsiveContainer>
      )}
    </ChartCard>
  );
}
