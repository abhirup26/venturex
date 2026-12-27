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

interface CityProfitabilityChartProps {
  rows: CityOpportunityRow[];
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}

function TooltipContent({ active, payload }: { active?: boolean; payload?: Array<{ payload: CityOpportunityRow }> }) {
  if (!active || !payload || !payload.length) return null;
  const row = payload[0].payload;
  return (
    <div className="rounded-lg border border-line/80 bg-[var(--vx-surface)] p-3 text-xs shadow-pop">
      <p className="font-medium text-ink-900">{row.city}</p>
      <p className="mt-1 text-slate-600">
        Gross margin:{" "}
        <strong className="text-ink-900">
          {row.gross_margin_pct !== null ? `${row.gross_margin_pct.toFixed(1)}%` : "—"}
        </strong>
      </p>
      <p className="mt-0.5 text-slate-600">
        Delivery cost:{" "}
        <strong className="text-ink-900">
          {row.delivery_cost !== null ? `₹${row.delivery_cost.toFixed(0)}` : "—"}
        </strong>
        / order
      </p>
      <p className="mt-0.5 text-slate-600">
        Contribution:{" "}
        <strong className="text-ink-900">
          {row.gross_profit !== null ? `₹${row.gross_profit.toLocaleString("en-IN")}` : "—"}
        </strong>
      </p>
    </div>
  );
}

const COLORS = [
  "#10b981",
  "#059669",
  "#34d399",
  "#6ee7b7",
  "#a7f3d0",
  "#f59e0b",
  "#d97706",
  "#fbbf24",
  "#fcd34d",
  "#fde68a",
];

export function CityProfitabilityChart({
  rows,
  loading,
  error,
  onRetry,
}: CityProfitabilityChartProps) {
  const data = useMemo(() => {
    return rows
      .filter((r) => r.gross_margin_pct !== null)
      .sort((a, b) => (b.gross_margin_pct ?? 0) - (a.gross_margin_pct ?? 0))
      .map((r, i) => ({
        ...r,
        fill: COLORS[i % COLORS.length],
      }));
  }, [rows]);

  return (
    <ChartCard
      title="City profitability comparison"
      subtitle="Gross margin % and delivery cost per order by city."
      footer="Lower delivery cost and higher margin both support expansion economics."
      loading={loading}
      error={error}
      onRetry={onRetry}
    >
      {data.length === 0 && !loading && !error ? (
        <div className="flex items-center justify-center h-48 text-sm text-slate-400">
          Not enough data to plot.
        </div>
      ) : (
        <div className="flex items-center gap-4 h-full">
          <div className="flex-1">
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={data} margin={{ top: 8, right: 12, bottom: 8, left: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis
                  dataKey="city"
                  tick={{ fontSize: 11, fill: "#64748b" }}
                  angle={-35}
                  textAnchor="end"
                  height={52}
                />
                <YAxis
                  domain={[0, 100]}
                  tick={{ fontSize: 11, fill: "#64748b" }}
                  tickFormatter={(v) => `${v}%`}
                  label={{
                    value: "Gross margin %",
                    angle: -90,
                    position: "insideLeft",
                    fontSize: 11,
                    fill: "#94a3b8",
                  }}
                />
                <Tooltip content={<TooltipContent />} cursor={{ fill: "rgba(16,185,129,0.08)" }} />
                <Bar dataKey="gross_margin_pct" radius={[4, 4, 0, 0]} maxBarSize={32}>
                  {data.map((entry, index) => (
                    <Cell key={index} fill={entry.fill} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}
    </ChartCard>
  );
}
