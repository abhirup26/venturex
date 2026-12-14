import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Info } from "lucide-react";

import { ChartSkeleton, EmptyPanel, ErrorPanel } from "@/components/common/States";
import { segmentColor } from "@/components/customers/customerUi";
import type { ClvData } from "@/types/customers";
import {
  formatINR,
  formatINRShort,
  formatNumber,
  formatPercent,
} from "@/utils/format";

interface ClvSectionProps {
  data: ClvData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

export function ClvSection({ data, loading, error, onRetry }: ClvSectionProps) {
  if (loading && !data) {
    return (
      <section className="card p-5">
        <ChartSkeleton height={280} />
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
  if (!data || data.customers_with_orders === 0) {
    return (
      <section className="card p-5">
        <EmptyPanel message="No customers have a completed order, so lifetime value cannot be computed." />
      </section>
    );
  }

  const chartData = data.by_segment.slice(0, 9);

  return (
    <section className="card min-w-0 p-5">
      <header className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="section-title">Customer lifetime value</h3>
          <p className="section-subtitle">
            Historical value from observed revenue, with a separately labelled projection
          </p>
        </div>
        <span className="chip">
          {formatNumber(data.customers_with_orders)} customers with orders
        </span>
      </header>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-lg border border-line bg-slate-50/60 p-3">
          <p className="text-2xs font-semibold uppercase tracking-wider text-slate-400">
            Average historical CLV
          </p>
          <p className="mt-1 text-lg font-semibold tabular-nums text-ink-900">
            {formatINR(data.average_historical_clv)}
          </p>
          <p className="mt-0.5 text-2xs text-slate-400">Observed, all recorded orders</p>
        </div>
        <div className="rounded-lg border border-line bg-slate-50/60 p-3">
          <p className="text-2xs font-semibold uppercase tracking-wider text-slate-400">
            Median historical CLV
          </p>
          <p className="mt-1 text-lg font-semibold tabular-nums text-ink-900">
            {formatINR(data.median_historical_clv)}
          </p>
          <p className="mt-0.5 text-2xs text-slate-400">Less skewed by top spenders</p>
        </div>
        <div className="rounded-lg border border-line bg-slate-50/60 p-3">
          <p className="text-2xs font-semibold uppercase tracking-wider text-slate-400">
            Total observed value
          </p>
          <p className="mt-1 text-lg font-semibold tabular-nums text-ink-900">
            {formatINRShort(data.total_historical_value)}
          </p>
          <p className="mt-0.5 text-2xs text-slate-400">
            Repeat-customer share {formatPercent(data.repeat_customer_share_pct, 1)}
          </p>
        </div>
        <div className="rounded-lg border border-amber-100 bg-amber-50/50 p-3">
          <p className="flex items-center gap-1 text-2xs font-semibold uppercase tracking-wider text-amber-700">
            <Info size={11} /> 12-month projection
          </p>
          <p className="mt-1 text-lg font-semibold tabular-nums text-ink-900">
            {data.predictive.available
              ? formatINR(data.predictive.average_12_month_estimate)
              : "Unavailable"}
          </p>
          <p className="mt-0.5 text-2xs text-amber-700/80">
            Arithmetic estimate, not a validated model
          </p>
        </div>
      </div>

      <div className="mt-4 rounded-lg border border-amber-100 bg-amber-50/40 px-3 py-2">
        <p className="text-2xs font-medium text-amber-800">How the projection is derived</p>
        <p className="mt-0.5 text-2xs leading-relaxed text-amber-800/90">
          {data.predictive.method}. Inputs: AOV{" "}
          {formatINR(data.predictive.inputs.avg_order_value)} ·{" "}
          {data.predictive.inputs.purchases_per_month ?? "—"} purchases/month · repeat share{" "}
          {formatPercent(data.predictive.inputs.repeat_customer_share_pct, 1)}.{" "}
          {data.predictive.warning}
        </p>
      </div>

      <div className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-2">
        <div className="min-w-0">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            CLV by segment
          </h4>
          <div className="mt-2 h-[240px] w-full min-w-0">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} layout="vertical" margin={{ top: 0, right: 12, bottom: 0, left: 4 }}>
                <CartesianGrid horizontal={false} stroke="#eef2f7" />
                <XAxis
                  type="number"
                  tick={{ fontSize: 11, fill: "#94a3b8" }}
                  tickFormatter={(value: number) => formatINRShort(value)}
                  axisLine={false}
                  tickLine={false}
                />
                <YAxis
                  type="category"
                  dataKey="label"
                  width={112}
                  tick={{ fontSize: 10, fill: "#475569" }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip
                  formatter={(value: number) => [formatINRShort(value), "Avg CLV"]}
                  contentStyle={{ fontSize: 12, borderRadius: 8 }}
                />
                <Bar dataKey="avg_clv" radius={[0, 4, 4, 0]} barSize={12}>
                  {chartData.map((row) => (
                    <Cell key={row.label} fill={segmentColor(row.label)} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="min-w-0">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Highest-value customers
          </h4>
          <div className="mt-2 overflow-x-auto">
            <table className="w-full min-w-[300px] border-collapse">
              <thead>
                <tr>
                  <th className="table-header pr-2">Customer</th>
                  <th className="table-header px-2 text-right">Orders</th>
                  <th className="table-header px-2 text-right">Historical CLV</th>
                </tr>
              </thead>
              <tbody>
                {data.top_customers.map((customer) => (
                  <tr key={customer.customer_id} className="hover:bg-slate-50/70">
                    <td className="table-cell px-2">
                      <p className="truncate text-xs font-medium text-ink-900">{customer.name}</p>
                      <p className="text-2xs text-slate-400">
                        {customer.customer_id} · {customer.segment ?? "not scored"}
                      </p>
                    </td>
                    <td className="table-cell px-2 text-right text-xs tabular-nums">
                      {customer.lifetime_orders}
                    </td>
                    <td className="table-cell px-2 text-right text-xs font-medium tabular-nums">
                      {formatINR(customer.historical_clv)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div className="mt-4 overflow-x-auto">
        <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
          CLV by city
        </h4>
        <table className="mt-2 w-full min-w-[420px] border-collapse">
          <thead>
            <tr>
              <th className="table-header pr-2">City</th>
              <th className="table-header px-2 text-right">Customers</th>
              <th className="table-header px-2 text-right">Total value</th>
              <th className="table-header px-2 text-right">Average CLV</th>
            </tr>
          </thead>
          <tbody>
            {data.by_city.map((row) => (
              <tr key={row.label} className="hover:bg-slate-50/70">
                <td className="table-cell px-2 text-xs font-medium text-ink-900">{row.label}</td>
                <td className="table-cell px-2 text-right text-xs tabular-nums">{row.customers}</td>
                <td className="table-cell px-2 text-right text-xs tabular-nums">
                  {formatINRShort(row.revenue)}
                </td>
                <td className="table-cell px-2 text-right text-xs tabular-nums">
                  {formatINR(row.avg_clv)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <p className="mt-3 border-t border-line/70 pt-2.5 text-2xs leading-relaxed text-slate-400">
        {data.note}
      </p>
    </section>
  );
}
