import { ArrowDownRight, ArrowUpRight, Crown, TrendingUp } from "lucide-react";

import { ChartSkeleton, EmptyPanel, ErrorPanel } from "@/components/common/States";
import type { CityRevenueData } from "@/types/revenue";
import {
  formatDelta,
  formatINR,
  formatINRShort,
  formatPercent,
} from "@/utils/format";

interface CityRevenueTableProps {
  data: CityRevenueData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

export function CityRevenueTable({
  data,
  loading,
  error,
  onRetry,
}: CityRevenueTableProps) {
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
  if (!data || data.cities.length === 0) {
    return (
      <section className="card p-5">
        <EmptyPanel message="No city-level revenue for the selected filters." />
      </section>
    );
  }

  const { highlights } = data;

  return (
    <section className="card min-w-0 p-5">
      <header className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="section-title">City performance</h3>
          <p className="section-subtitle">
            Ranked by net revenue; growth compares the equal-length window before this one, so
            it is blank while the dataset has no earlier data
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {highlights.highest_revenue_city && (
            <span className="chip border-emerald-100 bg-emerald-50 text-emerald-700 dark:border-emerald-500/20 dark:bg-emerald-500/10 dark:text-emerald-300">
              <Crown size={12} />
              Highest: {highlights.highest_revenue_city.city}
            </span>
          )}
          {highlights.lowest_revenue_city && (
            <span className="chip">Lowest: {highlights.lowest_revenue_city.city}</span>
          )}
          {highlights.fastest_growing_city ? (
            <span className="chip border-blue-100 bg-blue-50 text-blue-700 dark:border-blue-500/20 dark:bg-blue-500/15 dark:text-blue-300">
              <TrendingUp size={12} />
              Fastest: {highlights.fastest_growing_city.city} ·{" "}
              {formatDelta(highlights.fastest_growing_city.revenue_growth_pct ?? null)}
            </span>
          ) : (
            <span className="chip text-slate-500 dark:text-slate-400">
              Fastest-growing needs an earlier window than this dataset has
            </span>
          )}
        </div>
      </header>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[820px] border-collapse">
          <thead>
            <tr>
              <th className="table-header pr-2">#</th>
              <th className="table-header px-2">City</th>
              <th className="table-header px-2 text-right">Revenue</th>
              <th className="table-header px-2 text-right">Orders</th>
              <th className="table-header px-2 text-right">AOV</th>
              <th className="table-header px-2 text-right">Growth</th>
              <th className="table-header px-2 text-right">Revenue share</th>
            </tr>
          </thead>
          <tbody>
            {data.cities.map((city) => {
              const growth = city.revenue_growth_pct;
              return (
                <tr key={city.city_id} className="hover:bg-slate-50/70 dark:hover:bg-white/[0.04]">
                  <td className="table-cell pr-2 text-xs text-slate-400">{city.rank}</td>
                  <td className="table-cell px-2">
                    <p className="font-medium text-ink-900 dark:text-ink-50">{city.city}</p>
                    <p className="text-2xs text-slate-400">{city.state}</p>
                  </td>
                  <td
                    className="table-cell px-2 text-right font-medium tabular-nums"
                    title={formatINR(city.revenue)}
                  >
                    {formatINRShort(city.revenue)}
                  </td>
                  <td className="table-cell px-2 text-right tabular-nums">
                    {city.orders}
                  </td>
                  <td className="table-cell px-2 text-right tabular-nums">
                    {formatINR(city.avg_order_value)}
                  </td>
                  <td className="table-cell px-2 text-right">
                    {growth === null ? (
                      <span className="text-xs text-slate-400" title="The previous window had no revenue for this city.">
                        —
                      </span>
                    ) : (
                      <span
                        className={[
                          "inline-flex items-center gap-0.5 text-xs font-medium tabular-nums",
                          growth >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-red-600 dark:text-red-400",
                        ].join(" ")}
                      >
                        {growth >= 0 ? (
                          <ArrowUpRight size={12} />
                        ) : (
                          <ArrowDownRight size={12} />
                        )}
                        {formatDelta(growth)}
                      </span>
                    )}
                  </td>
                  <td className="table-cell px-2">
                    <div className="flex items-center justify-end gap-2">
                      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-100 dark:bg-white/[0.07]">
                        <div
                          className="h-full rounded-full bg-blue-600"
                          style={{
                            width: `${Math.min(
                              Math.max(city.share_of_revenue_pct ?? 0, 0),
                              100
                            )}%`,
                          }}
                        />
                      </div>
                      <span className="w-10 text-right text-xs tabular-nums text-slate-500 dark:text-slate-400">
                        {formatPercent(city.share_of_revenue_pct, 1)}
                      </span>
                    </div>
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
