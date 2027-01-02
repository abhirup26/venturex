import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ChartCard } from "@/components/charts/ChartCard";
import { ChartTooltip } from "@/components/charts/ChartTooltip";
import { ChartSkeleton, EmptyPanel, ErrorPanel } from "@/components/common/States";
import type { CustomerSummary } from "@/types/api";
import { formatNumber, formatPercent } from "@/utils/format";
import { CHART_ANIMATION, useChartTheme } from "@/components/charts/chartTheme";

interface CustomerMixChartProps {
  customers: CustomerSummary | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

export function CustomerMixChart({
  customers,
  loading,
  error,
  onRetry,
}: CustomerMixChartProps) {
  const chartTheme = useChartTheme();
  const data = customers
    ? [
        { name: "New", customers: customers.new_customers, color: "#93c5fd" },
        { name: "Returning", customers: customers.repeat_customers, color: "#1d4ed8" },
      ]
    : [];
  const total = data.reduce((sum, item) => sum + item.customers, 0);

  return (
    <ChartCard
      title="New vs returning customers"
      subtitle="Customers with completed orders in the selected window"
      footer={
        customers?.repeat_purchase_rate_pct !== null &&
        customers?.repeat_purchase_rate_pct !== undefined
          ? `Repeat purchase rate: ${formatPercent(
              customers.repeat_purchase_rate_pct,
              2
            )} of active customers.`
          : "Repeat purchase rate is unavailable for this window."
      }
    >
      {loading && !customers ? (
        <ChartSkeleton />
      ) : error ? (
        <ErrorPanel message={error} onRetry={onRetry} />
      ) : !customers || total === 0 ? (
        <EmptyPanel message="No completing customers in the selected period." />
      ) : (
        <div className="h-[260px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={data}
              layout="vertical"
              margin={{ top: 12, right: 16, left: 8, bottom: 0 }}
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
                tickFormatter={(value: number) => formatNumber(value)}
              />
              <YAxis
                type="category"
                dataKey="name"
                width={84}
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 11, fill: "#475569" }}
              />
              <Tooltip
                cursor={{ fill: "#f1f5f9" }}
                content={<ChartTooltip formatter={(value) => formatNumber(value)} />}
              />
              <Bar
                dataKey="customers"
                name="Customers"
                radius={[0, 4, 4, 0]}
                maxBarSize={26}
                {...CHART_ANIMATION}
              >
                {data.map((entry) => (
                  <Cell key={entry.name} fill={entry.color} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  );
}
