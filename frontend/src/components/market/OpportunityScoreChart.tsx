import { useMemo } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from "recharts";

import type { CityOpportunityRow } from "@/types/market";
import { ChartCard } from "@/components/charts/ChartCard";
import { useChartTheme } from "@/components/charts/chartTheme";

interface OpportunityScoreChartProps {
  rows: CityOpportunityRow[];
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}

const COLORS = [
  "#3b82f6",
  "#2563eb",
  "#1d4ed8",
  "#60a5fa",
  "#93c5fd",
  "#f59e0b",
  "#d97706",
  "#fbbf24",
  "#fcd34d",
  "#fde68a",
];

function CityTooltip({ active, payload }: { active?: boolean; payload?: Array<{ payload: CityOpportunityRow }> }) {
  if (!active || !payload || !payload.length) return null;
  const row = payload[0].payload;
  return (
    <div className="rounded-lg border border-line/80 bg-[var(--vx-surface)] py-2 px-3 text-xs shadow-pop dark:border-white/10">
      <p className="font-medium text-ink-900 dark:text-ink-50">{row.city}</p>
      <p className="mt-1 text-slate-600 dark:text-slate-300">
        Score:{" "}
        <strong className="text-ink-900 dark:text-ink-50">
          {row.opportunity_score !== null
            ? `${row.opportunity_score.toFixed(1)} / 100`
            : "—"}
        </strong>
      </p>
      <p className="mt-0.5 text-slate-500 dark:text-slate-400">
        Revenue:{" "}
        {row.revenue !== null ? `₹${row.revenue.toLocaleString("en-IN")}` : "—"}
      </p>
      <p className="mt-0.5 text-slate-500 dark:text-slate-400">
        Margin:{" "}
        {row.gross_margin_pct !== null
          ? `${row.gross_margin_pct.toFixed(1)}%`
          : "—"}
      </p>
      <p className="mt-0.5 text-slate-500 dark:text-slate-400">
        Confidence:{" "}
        {row.data_confidence ?? "—"}
      </p>
    </div>
  );
}

export function OpportunityScoreChart({
  rows,
  loading,
  error,
  onRetry,
}: OpportunityScoreChartProps) {
  const chart = useChartTheme();
  const data = useMemo(() => {
    return rows
      .filter((r) => r.opportunity_score !== null)
      .sort((a, b) => (a.opportunity_score ?? 0) - (b.opportunity_score ?? 0))
      .map((r, i) => ({
        ...r,
        fill: COLORS[i % COLORS.length],
      }));
  }, [rows]);

  return (
    <ChartCard
      title="Opportunity score by city"
      subtitle="Provisional opportunity scores across the 10 cities, ranked low to high."
      footer={
        data.length === 0
          ? "Not enough scored data to render the chart."
          : "Scores are provisional and re-calculated on each request."
      }
      loading={loading}
      error={error}
      onRetry={onRetry}
    >
      {data.length === 0 && !loading && !error ? (
        <div className="flex items-center justify-center h-48 text-sm text-slate-400">
          No scored cities to display.
        </div>
      ) : (
        <ResponsiveContainer width="100%" height={280}>
          <BarChart data={data} margin={{ top: 8, right: 8, bottom: 8, left: 8 }}>
            <CartesianGrid strokeDasharray="3 3" stroke={chart.grid} />
            <XAxis
              dataKey="city"
              tick={{ fontSize: 11, fill: chart.axis }}
              angle={-35}
              textAnchor="end"
              height={52}
            />
            <YAxis
              domain={[0, 100]}
              tick={{ fontSize: 11, fill: chart.axis }}
              tickFormatter={(v) => `${v}`}
              label={{
                value: "Score / 100",
                angle: -90,
                position: "insideLeft",
                fontSize: 11,
                fill: chart.axis,
              }}
            />
            <Tooltip content={<CityTooltip />} cursor={{ fill: "rgba(59,130,246,0.08)" }} />
            <Bar dataKey="opportunity_score" radius={[4, 4, 0, 0]} maxBarSize={32}>
              {data.map((entry, index) => (
                <Cell key={index} fill={entry.fill} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      )}
    </ChartCard>
  );
}
