import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ChartCard } from "@/components/charts/ChartCard";
import { ChartTooltip } from "@/components/charts/ChartTooltip";
import { ChartSkeleton, EmptyPanel, ErrorPanel } from "@/components/common/States";
import type { CityRow } from "@/types/api";
import { formatINR, formatINRShort } from "@/utils/format";
import { CHART_ANIMATION, useChartTheme } from "@/components/charts/chartTheme";

interface CityRevenueChartProps {
  cities: CityRow[];
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

export function CityRevenueChart({
  cities,
  loading,
  error,
  onRetry,
}: CityRevenueChartProps) {
  const chartTheme = useChartTheme();
  const sorted = [...cities].sort((a, b) => b.revenue - a.revenue);
  const top = sorted.slice(0, 8);
  const rest = sorted.slice(8);
  const data =
    rest.length > 0
      ? [
          ...top.map((city) => ({ city: city.city, revenue: city.revenue })),
          {
            city: `Other (${rest.length})`,
            revenue: rest.reduce((sum, city) => sum + city.revenue, 0),
          },
        ]
      : top.map((city) => ({ city: city.city, revenue: city.revenue }));

  return (
    <ChartCard
      title="Revenue by city"
      subtitle="Top cities by net revenue in the selected period"
      footer="Showing the top 8 cities; any remaining cities are grouped as Other."
    >
      {loading && cities.length === 0 ? (
        <ChartSkeleton />
      ) : error ? (
        <ErrorPanel message={error} onRetry={onRetry} />
      ) : data.length === 0 ? (
        <EmptyPanel message="No city-level revenue for the selected filters." />
      ) : (
        <div className="h-[280px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={data}
              layout="vertical"
              margin={{ top: 4, right: 12, left: 4, bottom: 0 }}
            >
              <CartesianGrid
                strokeDasharray="3 3"
                horizontal={false}
                stroke={chartTheme.grid}
              />
              <XAxis
                type="number"
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 11, fill: chartTheme.axis }}
                tickFormatter={(value: number) => formatINRShort(value)}
              />
              <YAxis
                type="category"
                dataKey="city"
                width={92}
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 11, fill: "#475569" }}
              />
              <Tooltip
                cursor={{ fill: "#f1f5f9" }}
                content={<ChartTooltip formatter={(value) => formatINR(value)} />}
              />
              <Bar
                dataKey="revenue"
                name="Revenue"
                fill="#2563eb"
                radius={[0, 4, 4, 0]}
                maxBarSize={18}
                {...CHART_ANIMATION}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  );
}
