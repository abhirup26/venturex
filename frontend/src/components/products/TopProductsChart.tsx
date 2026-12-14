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
import {
  ChartSkeleton,
  EmptyPanel,
  ErrorPanel,
} from "@/components/common/States";
import type { ProductTopData } from "@/types/products";
import { formatINR, formatINRShort } from "@/utils/format";

export function TopProductsChart({
  data,
  loading,
  error,
  onRetry,
}: {
  data: ProductTopData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}) {
  const rows = (data?.products ?? [])
    .slice(0, 8)
    .map((product) => ({
      name:
        product.name.length > 20 ? `${product.name.slice(0, 19)}…` : product.name,
      revenue: product.revenue,
    }))
    .reverse();

  return (
    <ChartCard
      title="Top products by revenue"
      subtitle="Item-level revenue in the selected window"
      footer="A product's revenue is the sum of its order-item line values, so it excludes order-level discounts."
    >
      {loading && rows.length === 0 ? (
        <ChartSkeleton />
      ) : error ? (
        <ErrorPanel message={error} onRetry={onRetry} />
      ) : rows.length === 0 ? (
        <EmptyPanel message="No product revenue for the selected filters." />
      ) : (
        <div className="h-[280px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={rows}
              layout="vertical"
              margin={{ top: 4, right: 12, left: 0, bottom: 0 }}
            >
              <CartesianGrid
                strokeDasharray="3 3"
                horizontal={false}
                stroke="#eef2f7"
              />
              <XAxis
                type="number"
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 11, fill: "#64748b" }}
                tickFormatter={(value: number) => formatINRShort(value)}
              />
              <YAxis
                type="category"
                dataKey="name"
                tickLine={false}
                axisLine={false}
                width={118}
                tick={{ fontSize: 10, fill: "#64748b" }}
              />
              <Tooltip
                cursor={{ fill: "#f1f5f9" }}
                content={<ChartTooltip formatter={(value) => formatINR(value)} />}
              />
              <Bar
                dataKey="revenue"
                name="Revenue"
                fill="#2563eb"
                radius={[0, 3, 3, 0]}
                maxBarSize={20}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  );
}
