import { ShieldAlert, ShieldCheck, ShieldQuestion } from "lucide-react";
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { ChartSkeleton, EmptyPanel, ErrorPanel } from "@/components/common/States";
import { RISK_COLORS, riskStyle } from "@/components/customers/customerUi";
import type { ChurnRiskData } from "@/types/customers";
import { formatINRShort, formatNumber, formatPercent } from "@/utils/format";

interface ChurnRiskSectionProps {
  data: ChurnRiskData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
  onSelectCustomer?: (customerId: string) => void;
}

const BAND_ICONS = { Low: ShieldCheck, Medium: ShieldQuestion, High: ShieldAlert };

export function ChurnRiskSection({
  data,
  loading,
  error,
  onRetry,
  onSelectCustomer,
}: ChurnRiskSectionProps) {
  if (loading && !data) {
    return (
      <section className="card p-5">
        <ChartSkeleton height={260} />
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
  if (!data || data.scored_customers === 0) {
    return (
      <section className="card p-5">
        <EmptyPanel message="No customers can be assessed in this window. Widen the dates to include completed orders." />
      </section>
    );
  }

  const chartData = data.bands.map((band) => ({
    label: band.risk_level,
    customers: band.customers,
  }));

  return (
    <section className="card min-w-0 p-5">
      <header className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="section-title">Churn risk (inactivity baseline)</h3>
          <p className="section-subtitle">
            Rule-based bands from days since last order and the customer's own ordering cadence
          </p>
        </div>
        <span className="chip border-amber-100 bg-amber-50 text-amber-700">
          Rule-based · not a trained model
        </span>
      </header>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {data.bands.map((band) => {
          const Icon = BAND_ICONS[band.risk_level as keyof typeof BAND_ICONS] ?? ShieldQuestion;
          return (
            <div key={band.risk_level} className={`rounded-lg border p-3 ${riskStyle(band.risk_level)}`}>
              <div className="flex items-center justify-between">
                <p className="text-2xs font-semibold uppercase tracking-wider">
                  {band.risk_level} risk
                </p>
                <Icon size={14} />
              </div>
              <p className="mt-1 text-xl font-semibold tabular-nums">
                {formatNumber(band.customers)}
              </p>
              <p className="mt-0.5 text-2xs opacity-80">
                {formatPercent(band.share_of_customers_pct, 1)} of scored ·{" "}
                {formatINRShort(band.revenue)} revenue
              </p>
              <p className="mt-1 text-2xs opacity-70">
                Avg {band.avg_recency_days ?? "—"} days since last order
              </p>
            </div>
          );
        })}
      </div>

      <div className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-5">
        <div className="min-w-0 lg:col-span-2">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Customers per band
          </h4>
          <div className="mt-2 h-[180px] w-full min-w-0">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 4, right: 8, bottom: 0, left: -20 }}>
                <XAxis
                  dataKey="label"
                  tick={{ fontSize: 11, fill: "#94a3b8" }}
                  axisLine={false}
                  tickLine={false}
                />
                <YAxis tick={{ fontSize: 11, fill: "#94a3b8" }} axisLine={false} tickLine={false} />
                <Tooltip
                  formatter={(value: number) => [`${formatNumber(value)} customers`, "Count"]}
                  contentStyle={{ fontSize: 12, borderRadius: 8 }}
                />
                <Bar dataKey="customers" radius={[4, 4, 0, 0]} barSize={40}>
                  {chartData.map((row) => (
                    <Cell key={row.label} fill={RISK_COLORS[row.label] ?? "#94a3b8"} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="min-w-0 lg:col-span-3">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Highest-value high-risk customers
          </h4>
          <div className="mt-2 overflow-x-auto">
            <table className="w-full min-w-[380px] border-collapse">
              <thead>
                <tr>
                  <th className="table-header pr-2">Customer</th>
                  <th className="table-header px-2 text-right">Quiet</th>
                  <th className="table-header px-2 text-right">Revenue</th>
                  <th className="table-header px-2">Why</th>
                </tr>
              </thead>
              <tbody>
                {data.high_risk_customers.length === 0 && (
                  <tr>
                    <td colSpan={4} className="table-cell px-2 text-xs text-slate-500">
                      No customer meets the high-risk rule in this window.
                    </td>
                  </tr>
                )}
                {data.high_risk_customers.map((customer) => (
                  <tr key={customer.customer_id} className="hover:bg-slate-50/70">
                    <td className="table-cell px-2">
                      <button
                        type="button"
                        onClick={() => onSelectCustomer?.(customer.customer_id)}
                        className="max-w-[150px] truncate text-left text-xs font-medium text-blue-700 hover:underline"
                        title={`Open ${customer.customer_id}`}
                      >
                        {customer.name ?? customer.customer_id}
                      </button>
                      <p className="text-2xs text-slate-400">{customer.city}</p>
                    </td>
                    <td className="table-cell px-2 text-right text-xs tabular-nums">
                      {customer.recency_days}d
                    </td>
                    <td className="table-cell px-2 text-right text-xs tabular-nums">
                      {formatINRShort(customer.revenue)}
                    </td>
                    <td className="table-cell max-w-[220px] px-2">
                      <p className="line-clamp-2 text-2xs leading-relaxed text-slate-500">
                        {customer.reasons[0]}
                      </p>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <details className="mt-4 rounded-lg border border-line bg-slate-50/60 px-3 py-2">
        <summary className="cursor-pointer text-2xs font-semibold uppercase tracking-wider text-slate-500">
          Risk rules used
        </summary>
        <div className="mt-2 space-y-1.5 text-2xs leading-relaxed text-slate-600">
          <p className="text-slate-500">
            {String(data.rules.cadence_definition ?? "")}
          </p>
          <p>
            <strong className="text-ink-900">High:</strong>{" "}
            {(data.rules.high as string[]).join("; ")}
          </p>
          <p>
            <strong className="text-ink-900">Medium:</strong>{" "}
            {(data.rules.medium as string[]).join("; ")}
          </p>
          <p>
            <strong className="text-ink-900">Low:</strong>{" "}
            {(data.rules.low as string[]).join("; ")}
          </p>
          <p className="text-amber-700">{data.note}</p>
        </div>
      </details>
    </section>
  );
}
