import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { ChartSkeleton, EmptyPanel, ErrorPanel } from "@/components/common/States";
import { heatColor, heatTextColor } from "@/components/customers/customerUi";
import type { CohortData } from "@/types/customers";
import { formatMonth, formatNumber, formatPercent } from "@/utils/format";

interface CohortHeatmapProps {
  data: CohortData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

export function CohortHeatmap({ data, loading, error, onRetry }: CohortHeatmapProps) {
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
  if (!data || data.cohorts.length === 0) {
    return (
      <section className="card p-5">
        <EmptyPanel message="No cohorts in this window. A cohort needs at least one first-time purchase inside the selected dates." />
      </section>
    );
  }

  const maxPeriods = Math.max(
    ...data.cohorts.map((cohort) => cohort.periods.length),
    1
  );
  const curve = data.average_curve.map((row) => ({
    label: `M${row.period_index}`,
    retention: row.retention_rate_pct ?? 0,
  }));

  return (
    <section className="card min-w-0 p-5">
      <header className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="section-title">Cohort retention heatmap</h3>
          <p className="section-subtitle">
            Each row is a first-purchase month; cells show the share ordering again n months later
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          <span className="chip">
            {data.summary.cohorts} cohorts · largest {formatNumber(data.summary.largest_cohort)}
          </span>
          <span className="chip border-blue-100 bg-blue-50 text-blue-700">
            Month 1: {formatPercent(data.summary.month_1_retention_pct, 1)}
          </span>
          <span className="chip">
            Month 3: {formatPercent(data.summary.month_3_retention_pct, 1)}
          </span>
        </div>
      </header>

      <div className="overflow-x-auto">
        <table className="w-full border-separate border-spacing-0.5">
          <thead>
            <tr>
              <th className="sticky left-0 z-10 bg-white pb-1 pr-2 text-left text-2xs font-semibold uppercase tracking-wider text-slate-400">
                Cohort
              </th>
              <th className="pb-1 pl-1 pr-2 text-right text-2xs font-semibold uppercase tracking-wider text-slate-400">
                Size
              </th>
              {Array.from({ length: maxPeriods }).map((_, index) => (
                <th
                  key={index}
                  className="min-w-[42px] pb-1 text-center text-2xs font-semibold uppercase tracking-wider text-slate-400"
                >
                  M{index}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.cohorts.map((cohort) => (
              <tr key={cohort.cohort}>
                <th className="sticky left-0 z-10 whitespace-nowrap bg-white py-0.5 pr-2 text-left text-xs font-medium text-ink-700">
                  {formatMonth(cohort.cohort)}
                </th>
                <td className="py-0.5 pl-1 pr-2 text-right text-xs tabular-nums text-slate-500">
                  {formatNumber(cohort.customers)}
                </td>
                {Array.from({ length: maxPeriods }).map((_, index) => {
                  const period = cohort.periods.find((row) => row.period_index === index);
                  const value = period?.retention_rate_pct ?? null;
                  return (
                    <td key={index} className="p-0">
                      {period ? (
                        <div
                          className="flex h-7 min-w-[42px] items-center justify-center rounded-sm text-2xs font-medium tabular-nums"
                          style={{
                            backgroundColor: heatColor(value),
                            color: heatTextColor(value),
                          }}
                          title={`${cohort.cohort} · month ${index}: ${period.retained_customers} of ${cohort.customers} customers`}
                        >
                          {value === null ? "—" : `${Math.round(value)}%`}
                        </div>
                      ) : (
                        <div className="h-7 min-w-[42px] rounded-sm bg-slate-50/60" />
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
            <tr>
              <th className="sticky left-0 z-10 whitespace-nowrap bg-white pt-1.5 pr-2 text-left text-2xs font-semibold uppercase tracking-wider text-slate-500">
                All cohorts
              </th>
              <td className="pt-1.5" />
              {Array.from({ length: maxPeriods }).map((_, index) => {
                const row = data.average_curve.find((item) => item.period_index === index);
                return (
                  <td
                    key={index}
                    className="pt-1.5 text-center text-2xs font-semibold tabular-nums text-slate-600"
                  >
                    {row?.retention_rate_pct === null || row === undefined
                      ? "—"
                      : `${Math.round(row.retention_rate_pct)}%`}
                  </td>
                );
              })}
            </tr>
          </tbody>
        </table>
      </div>

      <div className="mt-5 h-[150px] w-full min-w-0">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={curve} margin={{ top: 4, right: 12, bottom: 0, left: -18 }}>
            <XAxis
              dataKey="label"
              tick={{ fontSize: 11, fill: "#94a3b8" }}
              axisLine={false}
              tickLine={false}
            />
            <YAxis
              tick={{ fontSize: 11, fill: "#94a3b8" }}
              axisLine={false}
              tickLine={false}
              domain={[0, 100]}
              tickFormatter={(value: number) => `${value}%`}
            />
            <Tooltip
              formatter={(value: number) => [`${value}%`, "Retention"]}
              contentStyle={{ fontSize: 12, borderRadius: 8 }}
            />
            <Line
              type="monotone"
              dataKey="retention"
              stroke="#2563eb"
              strokeWidth={2}
              dot={{ r: 2.5 }}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-1 text-2xs font-medium text-slate-500">
        Average retention by month since first purchase
      </p>

      <div className="mt-3 space-y-1 border-t border-line/70 pt-2.5">
        <p className="text-2xs leading-relaxed text-slate-400">{data.definition}</p>
        <p className="text-2xs leading-relaxed text-slate-400">{data.note}</p>
      </div>
    </section>
  );
}
