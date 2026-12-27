import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ChartCard } from "@/components/charts/ChartCard";
import { ChartTooltip } from "@/components/charts/ChartTooltip";
import { useChartTheme } from "@/components/charts/chartTheme";
import { ChartSkeleton, EmptyPanel, ErrorPanel } from "@/components/common/States";
import type { CategoryRevenueData, CategoryTrendData } from "@/types/revenue";
import {
  formatINR,
  formatINRShort,
  formatMonth,
  formatNumber,
  formatPercent,
} from "@/utils/format";

const PALETTE = [
  "#1d4ed8",
  "#2563eb",
  "#3b82f6",
  "#60a5fa",
  "#0ea5e9",
  "#14b8a6",
  "#f59e0b",
  "#94a3b8",
  "#8b5cf6",
  "#ec4899",
  "#22c55e",
];

interface SectionProps {
  data: CategoryRevenueData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

export function CategoryDonutCard({ data, loading, error, onRetry }: SectionProps) {
  const chart = useChartTheme();
  const categories = data?.categories ?? [];
  const sorted = [...categories].sort((a, b) => b.revenue - a.revenue);
  const top = sorted.slice(0, 6);
  const rest = sorted.slice(6);
  const chartData = [
    ...top.map((row) => ({
      name: row.category,
      value: row.revenue,
      share: row.share_of_revenue_pct,
    })),
    ...(rest.length > 0
      ? [
          {
            name: `Other (${rest.length})`,
            value: rest.reduce((sum, row) => sum + row.revenue, 0),
            share: null,
          },
        ]
      : []),
  ];
  const total = chartData.reduce((sum, row) => sum + row.value, 0);

  return (
    <ChartCard
      title="Category revenue contribution"
      subtitle="Share of item-level revenue; top six categories plus Other"
      footer={data?.note}
    >
      {loading && categories.length === 0 ? (
        <ChartSkeleton />
      ) : error ? (
        <ErrorPanel message={error} onRetry={onRetry} compact />
      ) : chartData.length === 0 ? (
        <EmptyPanel message="No category revenue for the selected filters." />
      ) : (
        <div className="flex flex-col items-center gap-2 sm:flex-row">
          <div className="h-[210px] w-full sm:w-[46%]">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={chartData}
                  dataKey="value"
                  nameKey="name"
                  innerRadius={52}
                  outerRadius={85}
                  paddingAngle={2}
                  stroke={chart.tooltipTip}
                  strokeWidth={2}
                >
                  {chartData.map((entry, index) => (
                    <Cell key={entry.name} fill={PALETTE[index % PALETTE.length]} />
                  ))}
                </Pie>
                <Tooltip content={<ChartTooltip formatter={(value) => formatINR(value)} />} />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <ul className="w-full space-y-1.5 sm:w-[54%]">
            {chartData.map((entry, index) => (
              <li key={entry.name} className="flex items-center justify-between gap-2 text-[11px]">
                <span className="flex min-w-0 items-center gap-1.5 text-slate-600 dark:text-slate-300">
                  <span
                    className="h-1.5 w-1.5 shrink-0 rounded-full"
                    style={{ backgroundColor: PALETTE[index % PALETTE.length] }}
                  />
                  <span className="truncate">{entry.name}</span>
                </span>
                <span className="shrink-0 font-medium tabular-nums text-ink-700 dark:text-ink-200">
                  {total > 0 ? formatPercent((entry.value / total) * 100) : "—"}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </ChartCard>
  );
}

export function CategoryBarCard({ data, loading, error, onRetry }: SectionProps) {
  const chart = useChartTheme();
  const sorted = [...(data?.categories ?? [])]
    .sort((a, b) => b.revenue - a.revenue)
    .slice(0, 8);
  const chartData = sorted.map((row) => ({ category: row.category, revenue: row.revenue }));

  return (
    <ChartCard
      title="Category comparison"
      subtitle="Top eight categories by item-level revenue"
      footer="Category revenue uses order-item line values and can differ from order-level net revenue."
    >
      {loading && sorted.length === 0 ? (
        <ChartSkeleton />
      ) : error ? (
        <ErrorPanel message={error} onRetry={onRetry} compact />
      ) : chartData.length === 0 ? (
        <EmptyPanel message="No category revenue for the selected filters." />
      ) : (
        <div className="h-[290px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={chartData}
              layout="vertical"
              margin={{ top: 4, right: 12, left: 4, bottom: 0 }}
            >
              <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke={chart.grid} />
              <XAxis
                type="number"
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 10, fill: chart.axis }}
                tickFormatter={(value: number) => formatINRShort(value)}
              />
              <YAxis
                type="category"
                dataKey="category"
                width={118}
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 10, fill: chart.axis }}
              />
              <Tooltip
                cursor={{ fill: chart.cursor }}
                content={<ChartTooltip formatter={(value) => formatINR(value)} />}
              />
              <Bar dataKey="revenue" name="Revenue" fill="#2563eb" radius={[0, 4, 4, 0]} maxBarSize={18} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  );
}

export function CategoryPerformanceTable({
  data,
  loading,
  error,
  onRetry,
}: SectionProps) {
  if (loading && !data) {
    return (
      <section className="card p-5">
        <ChartSkeleton height={220} />
      </section>
    );
  }
  if (error && !data) {
    return (
      <section className="card p-5">
        <ErrorPanel message={error} onRetry={onRetry} />
      </section>
    );
  }
  if (!data || data.categories.length === 0) {
    return (
      <section className="card p-5">
        <EmptyPanel message="No category performance for the selected filters." />
      </section>
    );
  }

  return (
    <section className="card min-w-0 p-5">
      <header className="mb-4">
        <h3 className="section-title">Category performance</h3>
        <p className="section-subtitle">
          Item-level revenue, average selling value and revenue-share movement
        </p>
      </header>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[840px] border-collapse">
          <thead>
            <tr>
              <th className="table-header pr-2">Category</th>
              <th className="table-header px-2 text-right">Revenue</th>
              <th className="table-header px-2 text-right">Units</th>
              <th className="table-header px-2 text-right">Orders</th>
              <th className="table-header px-2 text-right">Avg selling</th>
              <th className="table-header px-2 text-right">Share</th>
              <th className="table-header px-2 text-right">Share change</th>
              <th className="table-header px-2 text-right">Gross margin</th>
            </tr>
          </thead>
          <tbody>
            {data.categories.map((row) => {
              const change = row.share_change_pct_points;
              return (
                <tr key={row.category} className="hover:bg-slate-50/70 dark:hover:bg-white/[0.04]">
                  <td className="table-cell pr-2 font-medium text-ink-900 dark:text-ink-50">{row.category}</td>
                  <td
                    className="table-cell px-2 text-right font-medium tabular-nums"
                    title={formatINR(row.revenue)}
                  >
                    {formatINRShort(row.revenue)}
                  </td>
                  <td className="table-cell px-2 text-right tabular-nums">
                    {formatNumber(row.units)}
                  </td>
                  <td className="table-cell px-2 text-right tabular-nums">
                    {formatNumber(row.orders)}
                  </td>
                  <td className="table-cell px-2 text-right tabular-nums">
                    {formatINR(row.avg_selling_value)}
                  </td>
                  <td className="table-cell px-2 text-right tabular-nums">
                    {formatPercent(row.share_of_revenue_pct, 2)}
                  </td>
                  <td className="table-cell px-2 text-right">
                    {change === null ? (
                      <span
                        className="text-xs text-slate-400"
                        title="No comparable prior period for this category."
                      >
                        —
                      </span>
                    ) : (
                      <span
                        className={[
                          "text-xs font-medium tabular-nums",
                          change >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-red-600 dark:text-red-400",
                        ].join(" ")}
                      >
                        {change >= 0 ? "+" : ""}
                        {change.toFixed(2)} pp
                      </span>
                    )}
                  </td>
                  <td className="table-cell px-2 text-right tabular-nums">
                    {formatPercent(row.gross_margin_pct, 1)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="mt-3 border-t border-line/70 pt-2.5 text-2xs leading-relaxed text-slate-400">
        {data.note}
      </p>
    </section>
  );
}

interface CategoryTrendProps {
  data: CategoryTrendData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

export function CategoryTrendChart({
  data,
  loading,
  error,
  onRetry,
}: CategoryTrendProps) {
  const chart = useChartTheme();
  const categories = [...(data?.categories ?? [])]
    .sort((a, b) => b.revenue - a.revenue)
    .slice(0, 6);
  const months = data?.months ?? [];
  const chartData = months.map((month) => {
    const row: Record<string, string | number> = { label: formatMonth(month) };
    categories.forEach((category) => {
      const point = category.months.find((entry) => entry.month === month);
      row[category.category] = point?.revenue ?? 0;
    });
    return row;
  });

  return (
    <ChartCard
      title="Monthly category trends"
      subtitle="Item-level revenue for the six largest categories across the window"
      footer={data?.note}
      className="lg:col-span-2"
    >
      {loading && categories.length === 0 ? (
        <ChartSkeleton />
      ) : error ? (
        <ErrorPanel message={error} onRetry={onRetry} compact />
      ) : categories.length === 0 ? (
        <EmptyPanel message="No monthly category data for the selected filters." />
      ) : (
        <>
          <div className="mb-3 flex flex-wrap gap-x-3 gap-y-1">
            {categories.map((category, index) => (
              <span key={category.category} className="flex items-center gap-1 text-2xs text-slate-500 dark:text-slate-400">
                <span
                  className="h-1.5 w-1.5 rounded-full"
                  style={{ backgroundColor: PALETTE[index % PALETTE.length] }}
                />
                {category.category}
              </span>
            ))}
          </div>
          <div className="h-[260px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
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
                  tickLine={false}
                  axisLine={false}
                  width={54}
                  tick={{ fontSize: 10, fill: chart.axis }}
                  tickFormatter={(value: number) => formatINRShort(value)}
                />
                <Tooltip content={<ChartTooltip formatter={(value) => formatINR(value)} />} />
                {categories.map((category, index) => (
                  <Line
                    key={category.category}
                    type="monotone"
                    dataKey={category.category}
                    name={category.category}
                    stroke={PALETTE[index % PALETTE.length]}
                    strokeWidth={1.8}
                    dot={false}
                    activeDot={{ r: 3 }}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </>
      )}
    </ChartCard>
  );
}
