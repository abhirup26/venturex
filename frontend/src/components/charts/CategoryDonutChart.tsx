import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";

import { ChartCard } from "@/components/charts/ChartCard";
import { ChartTooltip } from "@/components/charts/ChartTooltip";
import { ChartSkeleton, EmptyPanel, ErrorPanel } from "@/components/common/States";
import type { CategoryRow } from "@/types/api";
import { formatINR, formatPercent } from "@/utils/format";
import { CHART_ANIMATION } from "@/components/charts/chartTheme";

const PALETTE = [
  "#1d4ed8",
  "#2563eb",
  "#3b82f6",
  "#60a5fa",
  "#0ea5e9",
  "#14b8a6",
  "#f59e0b",
  "#94a3b8",
];

interface CategoryDonutChartProps {
  categories: CategoryRow[];
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

export function CategoryDonutChart({
  categories,
  loading,
  error,
  onRetry,
}: CategoryDonutChartProps) {
  const sorted = [...categories].sort((a, b) => b.revenue - a.revenue);
  const top = sorted.slice(0, 6);
  const rest = sorted.slice(6);
  const data = [
    ...top.map((category) => ({
      name: category.category,
      value: category.revenue,
      share: category.share_of_revenue_pct,
    })),
    ...(rest.length > 0
      ? [
          {
            name: "Other",
            value: rest.reduce((sum, category) => sum + category.revenue, 0),
            share: null,
          },
        ]
      : []),
  ];
  const total = data.reduce((sum, item) => sum + item.value, 0);

  return (
    <ChartCard
      title="Revenue by product category"
      subtitle="Item-level category revenue (line values, pre-discount)"
      footer="Category revenue is item-level, so it differs slightly from order-level net revenue."
    >
      {loading && categories.length === 0 ? (
        <ChartSkeleton />
      ) : error ? (
        <ErrorPanel message={error} onRetry={onRetry} />
      ) : data.length === 0 ? (
        <EmptyPanel message="No product-category revenue for the selected filters." />
      ) : (
        <div className="flex flex-col items-center gap-2 sm:flex-row">
          <div className="h-[200px] w-full sm:w-[46%]">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={data}
                  dataKey="value"
                  nameKey="name"
                  innerRadius={50}
                  outerRadius={82}
                  paddingAngle={2}
                  stroke="#ffffff"
                  strokeWidth={2}
                  {...CHART_ANIMATION}
                >
                  {data.map((entry, index) => (
                    <Cell
                      key={entry.name}
                      fill={PALETTE[index % PALETTE.length]}
                    />
                  ))}
                </Pie>
                <Tooltip
                  content={
                    <ChartTooltip formatter={(value) => formatINR(value)} />
                  }
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <ul className="w-full space-y-1.5 sm:w-[54%]">
            {data.map((entry, index) => (
              <li
                key={entry.name}
                className="flex items-center justify-between gap-2 text-xs"
              >
                <span className="flex min-w-0 items-center gap-1.5 text-slate-600">
                  <span
                    className="h-1.5 w-1.5 shrink-0 rounded-full"
                    style={{ backgroundColor: PALETTE[index % PALETTE.length] }}
                  />
                  <span className="truncate">{entry.name}</span>
                </span>
                <span className="shrink-0 font-medium tabular-nums text-ink-700">
                  {total > 0
                    ? formatPercent((entry.value / total) * 100)
                    : "—"}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </ChartCard>
  );
}
