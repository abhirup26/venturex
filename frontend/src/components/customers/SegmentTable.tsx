import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";

import { ChartSkeleton, EmptyPanel, ErrorPanel } from "@/components/common/States";
import { segmentColor } from "@/components/customers/customerUi";
import type { RfmData } from "@/types/customers";
import { formatINRShort, formatNumber, formatPercent } from "@/utils/format";

interface SegmentTableProps {
  data: RfmData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

export function SegmentTable({ data, loading, error, onRetry }: SegmentTableProps) {
  if (loading && !data) {
    return (
      <section className="card p-5">
        <ChartSkeleton height={240} />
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
  if (!data || data.segments.length === 0) {
    return (
      <section className="card p-5">
        <EmptyPanel message="No RFM segments for the selected window. Widen the dates or clear the city filter." />
      </section>
    );
  }

  return (
    <section className="card min-w-0 p-5">
      <header className="mb-4">
        <h3 className="section-title">Customer segment comparison</h3>
        <p className="section-subtitle">
          Behaviour, value and period-over-period movement for each of the nine segments
        </p>
      </header>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[900px] border-collapse">
          <thead>
            <tr>
              <th className="table-header pr-2">Segment</th>
              <th className="table-header px-2 text-right">Customers</th>
              <th className="table-header px-2 text-right">Change</th>
              <th className="table-header px-2 text-right">Revenue</th>
              <th className="table-header px-2 text-right">Revenue share</th>
              <th className="table-header px-2 text-right">Orders / customer</th>
              <th className="table-header px-2 text-right">Avg days since order</th>
              <th className="table-header px-2 text-right">Repeat rate</th>
            </tr>
          </thead>
          <tbody>
            {data.segments.map((row) => {
              const change = row.customer_change;
              return (
                <tr key={row.segment} className="hover:bg-slate-50/70">
                  <td className="table-cell px-2">
                    <div className="flex items-start gap-2">
                      <span
                        className="mt-1.5 h-2 w-2 shrink-0 rounded-full"
                        style={{ backgroundColor: segmentColor(row.segment) }}
                      />
                      <div className="min-w-0">
                        <p className="font-medium text-ink-900">{row.segment}</p>
                        <p className="max-w-[260px] text-2xs leading-relaxed text-slate-400">
                          {row.definition}
                        </p>
                      </div>
                    </div>
                  </td>
                  <td className="table-cell px-2 text-right font-medium tabular-nums">
                    {formatNumber(row.customers)}
                    <span className="ml-1 text-2xs text-slate-400">
                      ({formatPercent(row.share_of_customers_pct, 1)})
                    </span>
                  </td>
                  <td className="table-cell px-2 text-right">
                    {change === 0 ? (
                      <span className="inline-flex items-center gap-0.5 text-xs text-slate-400">
                        <Minus size={12} />0
                      </span>
                    ) : (
                      <span
                        className={[
                          "inline-flex items-center gap-0.5 text-xs font-medium tabular-nums",
                          change > 0 ? "text-emerald-600" : "text-red-600",
                        ].join(" ")}
                        title={`Previous window had ${row.previous_customers} customers in this segment`}
                      >
                        {change > 0 ? <ArrowUpRight size={12} /> : <ArrowDownRight size={12} />}
                        {change > 0 ? "+" : ""}
                        {formatNumber(change)}
                      </span>
                    )}
                  </td>
                  <td
                    className="table-cell px-2 text-right font-medium tabular-nums"
                    title={String(row.revenue)}
                  >
                    {formatINRShort(row.revenue)}
                  </td>
                  <td className="table-cell px-2">
                    <div className="flex items-center justify-end gap-2">
                      <div className="h-1.5 w-14 overflow-hidden rounded-full bg-slate-100">
                        <div
                          className="h-full rounded-full"
                          style={{
                            width: `${Math.min(Math.max(row.share_of_revenue_pct ?? 0, 0), 100)}%`,
                            backgroundColor: segmentColor(row.segment),
                          }}
                        />
                      </div>
                      <span className="w-10 text-right text-xs tabular-nums text-slate-500">
                        {formatPercent(row.share_of_revenue_pct, 1)}
                      </span>
                    </div>
                  </td>
                  <td className="table-cell px-2 text-right tabular-nums">
                    {row.avg_orders_per_customer ?? "—"}
                  </td>
                  <td className="table-cell px-2 text-right tabular-nums">
                    {row.avg_recency_days === null ? "—" : formatNumber(row.avg_recency_days)}
                  </td>
                  <td className="table-cell px-2 text-right tabular-nums">
                    {formatPercent(row.repeat_purchase_rate_pct, 1)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="mt-3 space-y-1 border-t border-line/70 pt-2.5">
        <p className="text-2xs leading-relaxed text-slate-400">{data.scoring_method}</p>
        <p className="text-2xs leading-relaxed text-slate-400">
          "Change" compares segment size with the previous equal-length window (
          {data.previous_period.start} to {data.previous_period.end},{" "}
          {formatNumber(data.previous_period.cohort_size)} scored customers). {data.note}
        </p>
      </div>
    </section>
  );
}
