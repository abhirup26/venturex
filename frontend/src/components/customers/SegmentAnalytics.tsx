import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ChartSkeleton, EmptyPanel, ErrorPanel } from "@/components/common/States";
import { SEGMENT_LABELS, heatColor, heatTextColor, segmentColor } from "@/components/customers/customerUi";
import type { RfmData } from "@/types/customers";
import { formatINRShort, formatNumber, formatPercent } from "@/utils/format";

interface SharedProps {
  data: RfmData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

function CardShell({
  title,
  subtitle,
  children,
  className = "",
}: {
  title: string;
  subtitle: string;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={`card min-w-0 p-5 ${className}`}>
      <header className="mb-4">
        <h3 className="section-title">{title}</h3>
        <p className="section-subtitle">{subtitle}</p>
      </header>
      {children}
    </section>
  );
}

function Guard({
  data,
  loading,
  error,
  onRetry,
  emptyMessage,
  children,
}: SharedProps & { emptyMessage: string; children: React.ReactNode }) {
  if (loading && !data) return <ChartSkeleton height={260} />;
  if (error && !data) return <ErrorPanel message={error} onRetry={onRetry} compact />;
  if (!data || data.segments.length === 0) return <EmptyPanel message={emptyMessage} />;
  return <>{children}</>;
}

export function SegmentDonut({ data, loading, error, onRetry }: SharedProps) {
  return (
    <CardShell
      title="Customer segment distribution"
      subtitle="Share of the scored cohort in each RFM segment"
    >
      <Guard
        data={data}
        loading={loading}
        error={error}
        onRetry={onRetry}
        emptyMessage="No customers had a completed order in this window, so nothing can be scored."
      >
        {data && (
          <>
            <div className="flex flex-col items-center gap-4 sm:flex-row">
              <div className="h-[230px] w-full min-w-0 sm:w-1/2">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={data.segments}
                      dataKey="customers"
                      nameKey="segment"
                      innerRadius={52}
                      outerRadius={88}
                      paddingAngle={1.5}
                      stroke="none"
                    >
                      {data.segments.map((row) => (
                        <Cell key={row.segment} fill={segmentColor(row.segment)} />
                      ))}
                    </Pie>
                    <Tooltip
                      formatter={(value: number, name: string) => [
                        `${formatNumber(value)} customers`,
                        name,
                      ]}
                      contentStyle={{ fontSize: 12, borderRadius: 8 }}
                    />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <ul className="w-full space-y-1.5 sm:w-1/2">
                {data.segments.map((row) => (
                  <li key={row.segment} className="flex items-center gap-2 text-xs">
                    <span
                      className="h-2 w-2 shrink-0 rounded-full"
                      style={{ backgroundColor: segmentColor(row.segment) }}
                    />
                    <span className="min-w-0 flex-1 truncate text-slate-600">
                      {SEGMENT_LABELS[row.segment] ?? row.segment}
                    </span>
                    <span className="tabular-nums font-medium text-ink-900">
                      {formatNumber(row.customers)}
                    </span>
                    <span className="w-11 text-right tabular-nums text-slate-400">
                      {formatPercent(row.share_of_customers_pct, 1)}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
            <p className="mt-3 border-t border-line/70 pt-2.5 text-2xs text-slate-400">
              {formatNumber(data.cohort_size)} scored customers ·{" "}
              {formatNumber(data.customers_without_orders)} registered customers have no completed
              order in this window and are not scored.
            </p>
          </>
        )}
      </Guard>
    </CardShell>
  );
}

export function SegmentRevenueBars({ data, loading, error, onRetry }: SharedProps) {
  return (
    <CardShell
      title="Revenue by customer segment"
      subtitle="Net revenue attributed to each segment in the window"
    >
      <Guard
        data={data}
        loading={loading}
        error={error}
        onRetry={onRetry}
        emptyMessage="No revenue to attribute to segments in this window."
      >
        {data && (
          <div className="h-[278px] w-full min-w-0">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={data.segments}
                layout="vertical"
                margin={{ top: 4, right: 16, bottom: 4, left: 8 }}
              >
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
                  dataKey="segment"
                  width={108}
                  tick={{ fontSize: 11, fill: "#475569" }}
                  tickFormatter={(value: string) => SEGMENT_LABELS[value] ?? value}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip
                  formatter={(value: number) => [formatINRShort(value), "Revenue"]}
                  contentStyle={{ fontSize: 12, borderRadius: 8 }}
                />
                <Bar dataKey="revenue" radius={[0, 4, 4, 0]} barSize={14}>
                  {data.segments.map((row) => (
                    <Cell key={row.segment} fill={segmentColor(row.segment)} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Guard>
    </CardShell>
  );
}

export function RfmScoreDistribution({ data, loading, error, onRetry }: SharedProps) {
  const series = data
    ? data.score_distribution.recency.map((bucket) => ({
        score: String(bucket.score),
        Recency: bucket.customers,
        Frequency:
          data.score_distribution.frequency.find((row) => row.score === bucket.score)
            ?.customers ?? 0,
        Monetary:
          data.score_distribution.monetary.find((row) => row.score === bucket.score)
            ?.customers ?? 0,
      }))
    : [];

  return (
    <CardShell
      title="RFM score distribution"
      subtitle="Customers per score (1 = lowest, 5 = highest) on each dimension"
    >
      <Guard
        data={data}
        loading={loading}
        error={error}
        onRetry={onRetry}
        emptyMessage="No scored customers in this window."
      >
        <div className="h-[258px] w-full min-w-0">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={series} margin={{ top: 4, right: 8, bottom: 4, left: -12 }}>
              <CartesianGrid vertical={false} stroke="#eef2f7" />
              <XAxis
                dataKey="score"
                tick={{ fontSize: 11, fill: "#94a3b8" }}
                axisLine={false}
                tickLine={false}
              />
              <YAxis
                tick={{ fontSize: 11, fill: "#94a3b8" }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8 }} />
              <Legend wrapperStyle={{ fontSize: 11 }} iconType="circle" iconSize={7} />
              <Bar dataKey="Recency" fill="#1d4ed8" radius={[3, 3, 0, 0]} barSize={10} />
              <Bar dataKey="Frequency" fill="#38bdf8" radius={[3, 3, 0, 0]} barSize={10} />
              <Bar dataKey="Monetary" fill="#94a3b8" radius={[3, 3, 0, 0]} barSize={10} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Guard>
    </CardShell>
  );
}

export function RfmScoreMatrix({ data, loading, error, onRetry }: SharedProps) {
  const max = data
    ? Math.max(...data.score_matrix.map((cell) => cell.customers), 1)
    : 1;
  const recencyScores = [5, 4, 3, 2, 1];
  const frequencyScores = [1, 2, 3, 4, 5];

  const cellFor = (r: number, f: number) =>
    data?.score_matrix.find((cell) => cell.r_score === r && cell.f_score === f);

  return (
    <CardShell
      title="Recency × frequency matrix"
      subtitle="Where the cohort concentrates; darker cells hold more customers"
    >
      <Guard
        data={data}
        loading={loading}
        error={error}
        onRetry={onRetry}
        emptyMessage="No scored customers in this window."
      >
        <div className="overflow-x-auto">
          <table className="w-full min-w-[360px] border-separate border-spacing-0.5">
            <thead>
              <tr>
                <th className="pb-1 text-left text-2xs font-semibold uppercase tracking-wider text-slate-400">
                  R \ F
                </th>
                {frequencyScores.map((f) => (
                  <th
                    key={f}
                    className="pb-1 text-center text-2xs font-semibold uppercase tracking-wider text-slate-400"
                  >
                    {f}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {recencyScores.map((r) => (
                <tr key={r}>
                  <th className="w-8 pr-1 text-left text-2xs font-semibold uppercase tracking-wider text-slate-400">
                    {r}
                  </th>
                  {frequencyScores.map((f) => {
                    const cell = cellFor(r, f);
                    const value = cell?.customers ?? 0;
                    const share = (value / max) * 100;
                    return (
                      <td key={f} className="p-0">
                        <div
                          className="flex h-10 items-center justify-center rounded-sm text-xs font-medium tabular-nums"
                          style={{
                            backgroundColor: heatColor(share),
                            color: heatTextColor(share),
                          }}
                          title={`Recency ${r} · Frequency ${f}: ${value} customers`}
                        >
                          {value || ""}
                        </div>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-2xs leading-relaxed text-slate-400">
          Rows are recency (5 = most recent), columns are frequency (5 = most orders). Scores are
          rank percentiles inside this cohort, so a 5 always means the top fifth of the selected
          customers, not a fixed number of orders.
        </p>
      </Guard>
    </CardShell>
  );
}
