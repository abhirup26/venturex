import { ChevronLeft, ChevronRight, Search, Users, X } from "lucide-react";

import { EmptyPanel, ErrorPanel } from "@/components/common/States";
import { riskStyle, segmentColor } from "@/components/customers/customerUi";
import type { DirectoryData } from "@/types/customers";
import { formatDate, formatINR, formatNumber } from "@/utils/format";

const SEGMENT_OPTIONS = [
  "Champions",
  "Loyal Customers",
  "Cannot Lose Them",
  "At Risk",
  "Potential Loyalists",
  "New Customers",
  "Promising Customers",
  "Need Attention",
  "Lost Customers",
];

const SORT_OPTIONS = [
  { value: "revenue", label: "Revenue (high to low)" },
  { value: "orders", label: "Orders (high to low)" },
  { value: "recency", label: "Most recent order" },
  { value: "rfm_score", label: "RFM score" },
  { value: "name", label: "Name (A–Z)" },
  { value: "signup", label: "Signup date" },
];

export interface DirectoryControls {
  page: number;
  limit: number;
  search: string;
  segment: string;
  sort: string;
}

interface CustomerTableProps {
  data: DirectoryData | null;
  loading: boolean;
  error: string | null;
  controls: DirectoryControls;
  onChange: (next: Partial<DirectoryControls>) => void;
  onSelect: (customerId: string) => void;
}

export function CustomerTable({
  data,
  loading,
  error,
  controls,
  onChange,
  onSelect,
}: CustomerTableProps) {
  const pagination = data?.pagination;
  const total = pagination?.total ?? 0;
  const pages = pagination?.pages ?? 0;
  const from = total === 0 ? 0 : (controls.page - 1) * controls.limit + 1;
  const to = Math.min(controls.page * controls.limit, total);

  return (
    <section className="card min-w-0 p-5">
      <header className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h3 className="section-title">Customer directory</h3>
          <p className="section-subtitle">
            Search, sort and filter the scored customer base; open a row for the full profile
          </p>
        </div>
        <span className="chip">
          <Users size={12} />
          {formatNumber(total)} customers
        </span>
      </header>

      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-[200px] flex-1">
          <Search
            size={14}
            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
          />
          <label className="sr-only" htmlFor="customer-search">
            Search customers
          </label>
          <input
            id="customer-search"
            type="search"
            value={controls.search}
            onChange={(event) => onChange({ search: event.target.value, page: 1 })}
            placeholder="Search by customer ID, name or email…"
            className="input-field pl-9 pr-8"
          />
          {controls.search && (
            <button
              type="button"
              onClick={() => onChange({ search: "", page: 1 })}
              className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-slate-400 hover:bg-slate-100"
              aria-label="Clear search"
            >
              <X size={13} />
            </button>
          )}
        </div>

        <label className="sr-only" htmlFor="customer-segment-filter">
          Segment
        </label>
        <select
          id="customer-segment-filter"
          value={controls.segment}
          onChange={(event) => onChange({ segment: event.target.value, page: 1 })}
          className="select-field w-[176px]"
          title="Filter by computed RFM segment"
        >
          <option value="">All segments</option>
          {SEGMENT_OPTIONS.map((segment) => (
            <option key={segment} value={segment}>
              {segment}
            </option>
          ))}
        </select>

        <label className="sr-only" htmlFor="customer-sort">
          Sort
        </label>
        <select
          id="customer-sort"
          value={controls.sort}
          onChange={(event) => onChange({ sort: event.target.value, page: 1 })}
          className="select-field w-[188px]"
        >
          {SORT_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>

        <label className="sr-only" htmlFor="customer-page-size">
          Rows per page
        </label>
        <select
          id="customer-page-size"
          value={controls.limit}
          onChange={(event) => onChange({ limit: Number(event.target.value), page: 1 })}
          className="select-field w-[110px]"
        >
          {[10, 25, 50, 100].map((size) => (
            <option key={size} value={size}>
              {size} rows
            </option>
          ))}
        </select>
      </div>

      {error && !data && (
        <div className="mt-4">
          <ErrorPanel message={error} onRetry={() => onChange({ page: controls.page })} compact />
        </div>
      )}

      {data && data.customers.length === 0 && (
        <EmptyPanel
          message={
            controls.search || controls.segment
              ? "No customer matches this search and segment in the selected window."
              : "No customers to show for the selected filters."
          }
        />
      )}

      {data && data.customers.length > 0 && (
        <>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[940px] border-collapse">
              <thead>
                <tr>
                  <th className="table-header pr-2">Customer</th>
                  <th className="table-header px-2">City</th>
                  <th className="table-header px-2">Segment</th>
                  <th className="table-header px-2 text-right">Orders</th>
                  <th className="table-header px-2 text-right">Spend</th>
                  <th className="table-header px-2 text-right">AOV</th>
                  <th className="table-header px-2 text-right">Last order</th>
                  <th className="table-header px-2 text-right">Quiet</th>
                  <th className="table-header px-2">Risk</th>
                </tr>
              </thead>
              <tbody>
                {data.customers.map((row) => (
                  <tr
                    key={row.customer_id}
                    className="cursor-pointer hover:bg-slate-50/70"
                    onClick={() => onSelect(row.customer_id)}
                    tabIndex={0}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        onSelect(row.customer_id);
                      }
                    }}
                    aria-label={`Open profile for ${row.customer_id}`}
                  >
                    <td className="table-cell px-2">
                      <p className="max-w-[190px] truncate font-medium text-ink-900">
                        {row.name}
                      </p>
                      <p className="text-2xs text-slate-400">{row.customer_id}</p>
                    </td>
                    <td className="table-cell px-2 text-xs">{row.city}</td>
                    <td className="table-cell px-2">
                      {row.rfm_segment ? (
                        <span className="inline-flex items-center gap-1.5 text-xs text-ink-700">
                          <span
                            className="h-1.5 w-1.5 rounded-full"
                            style={{ backgroundColor: segmentColor(row.rfm_segment) }}
                          />
                          {row.rfm_segment}
                        </span>
                      ) : (
                        <span className="text-2xs text-slate-400">not scored</span>
                      )}
                    </td>
                    <td className="table-cell px-2 text-right tabular-nums">{row.orders}</td>
                    <td className="table-cell px-2 text-right tabular-nums">
                      {formatINR(row.revenue)}
                    </td>
                    <td className="table-cell px-2 text-right tabular-nums">
                      {formatINR(row.avg_order_value)}
                    </td>
                    <td className="table-cell px-2 text-right text-xs tabular-nums">
                      {formatDate(row.last_order_date)}
                    </td>
                    <td className="table-cell px-2 text-right text-xs tabular-nums">
                      {row.recency_days === null ? "—" : `${row.recency_days}d`}
                    </td>
                    <td className="table-cell px-2">
                      {row.risk_level ? (
                        <span className={`badge border ${riskStyle(row.risk_level)}`}>
                          {row.risk_level}
                        </span>
                      ) : (
                        <span className="text-2xs text-slate-400">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-line/70 pt-2.5">
            <p className="text-2xs text-slate-400">
              {loading ? "Refreshing…" : `Showing ${formatNumber(from)}–${formatNumber(to)} of ${formatNumber(total)}`}
            </p>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => onChange({ page: Math.max(1, controls.page - 1) })}
                disabled={controls.page <= 1}
                className="btn-ghost h-8 px-2 disabled:cursor-not-allowed disabled:opacity-50"
                aria-label="Previous page"
              >
                <ChevronLeft size={14} />
              </button>
              <span className="text-xs tabular-nums text-slate-500">
                Page {controls.page} of {Math.max(pages, 1)}
              </span>
              <button
                type="button"
                onClick={() => onChange({ page: Math.min(Math.max(pages, 1), controls.page + 1) })}
                disabled={controls.page >= pages}
                className="btn-ghost h-8 px-2 disabled:cursor-not-allowed disabled:opacity-50"
                aria-label="Next page"
              >
                <ChevronRight size={14} />
              </button>
            </div>
          </div>
        </>
      )}

      <p className="mt-3 text-2xs leading-relaxed text-slate-400">
        Segment and risk are recomputed for the selected window. Customers with no completed order
        in the window appear with zero orders and no segment. Dataset is synthetic demo data.
      </p>
    </section>
  );
}
