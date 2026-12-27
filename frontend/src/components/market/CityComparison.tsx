import { useState, useMemo } from "react";
import { ArrowLeftRight, Check } from "lucide-react";
import type { CityOpportunityRow } from "@/types/market";
import { formatINR, formatNumber } from "@/utils/format";
import { ChartCard } from "@/components/charts/ChartCard";
import { DataTable, TableCard } from "@/components/common/DataTable";
import { EmptyPanel } from "@/components/common/States";

interface CityComparisonProps {
  rows: CityOpportunityRow[];
  loading: boolean;
  onRetry: () => void;
}

export function CityComparison({ rows, loading, onRetry }: CityComparisonProps) {
  const [selected, setSelected] = useState<number[]>([]);

  const toggle = (cityId: number) => {
    setSelected((prev) =>
      prev.includes(cityId) ? prev.filter((id) => id !== cityId) : [...prev, cityId]
    );
  };

  const selectedRows = useMemo(
    () => rows.filter((r) => selected.includes(r.city_id)),
    [rows, selected],
  );

  const metrics = [
    {
      label: "Net revenue",
      render: (row: CityOpportunityRow) =>
        row.revenue !== null ? formatINR(row.revenue, { compact: true }) : "—",
    },
    {
      label: "Orders",
      render: (row: CityOpportunityRow) =>
        row.orders !== null ? formatNumber(row.orders) : "—",
    },
    {
      label: "AOV",
      render: (row: CityOpportunityRow) =>
        row.average_order_value !== null
          ? formatINR(row.average_order_value, { compact: true })
          : "—",
    },
    {
      label: "Gross margin",
      render: (row: CityOpportunityRow) =>
        row.gross_margin_pct !== null
          ? `${row.gross_margin_pct.toFixed(1)}%`
          : "—",
    },
    {
      label: "Delivery cost/order",
      render: (row: CityOpportunityRow) =>
        row.delivery_cost !== null ? `₹${row.delivery_cost.toFixed(0)}` : "—",
    },
    {
      label: "Active customers",
      render: (row: CityOpportunityRow) =>
        row.active_customers !== null
          ? formatNumber(row.active_customers)
          : "—",
    },
    {
      label: "Repeat rate",
      render: (row: CityOpportunityRow) =>
        row.repeat_purchase_rate_pct !== null
          ? `${row.repeat_purchase_rate_pct.toFixed(1)}%`
          : "—",
    },
    {
      label: "Opportunity score",
      render: (row: CityOpportunityRow) =>
        row.opportunity_score !== null
          ? `${row.opportunity_score.toFixed(1)} / 100`
          : "—",
    },
  ];

  const metricColumns = [
    {
      key: "metric",
      header: "Metric",
      align: "left" as const,
      render: () => <span className="font-medium text-ink-900">Metric</span>,
    },
    ...metrics.map((m, i) => ({
      key: `metric-${i}`,
      header: m.label,
      align: "right" as const,
      render: (row: CityOpportunityRow) => m.render(row),
    })),
  ];

  const metricRows = selectedRows
    .sort((a, b) => a.city.localeCompare(b.city))
    .map((row) => row);

  return (
    <ChartCard
      title="City comparison"
      subtitle="Select two or more cities to compare performance side by side."
      footer="Real QuickBite performance data. Missing values are shown as —, not estimated."
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm font-medium text-ink-900">
            Selected: {selected.length} city{selected.length === 1 ? "" : "ies"}
          </span>
          {selected.length > 0 && (
            <button
              type="button"
              onClick={() => setSelected([])}
              className="btn-ghost text-xs"
            >
              Clear selection
            </button>
          )}
        </div>

        {selected.length === 0 ? (
          <div className="card px-5 py-8">
            <EmptyPanel
              message="Select cities from the table below to compare their performance."
              icon={<ArrowLeftRight size={17} />}
            />
          </div>
        ) : (
          <div className="space-y-4">
            <TableCard
              title="Compare metrics"
              subtitle={`${selected.length} cities side by side`}
              loading={loading}
              onRetry={onRetry}
              isEmpty={!metricRows.length}
              emptyMessage="No cities selected."
            >
              <DataTable
                columns={metricColumns}
                rows={metricRows}
                rowKey={(row) => `compare-${row.city_id}`}
                minWidth={600}
              />
            </TableCard>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {metricRows.map((row) => (
                <div
                  key={row.city_id}
                  className="rounded-lg border border-slate-200 p-4 dark:border-white/10"
                >
                  <h4 className="text-sm font-semibold text-ink-900">{row.city}</h4>
                  <div className="mt-3 space-y-2 text-xs">
                    {metrics.map((m) => (
                      <div key={m.label} className="flex justify-between gap-2">
                        <span className="text-slate-500 dark:text-slate-400">{m.label}</span>
                        <span className="font-medium text-ink-900 tabular-nums">
                          {m.render(row)}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="card px-5 py-3">
          <TableView
            rows={rows}
            selected={selected}
            onToggle={toggle}
            loading={loading}
          />
        </div>
      </div>
    </ChartCard>
  );
}

function TableView({
  rows,
  selected,
  onToggle,
  loading,
}: {
  rows: CityOpportunityRow[];
  selected: number[];
  onToggle: (cityId: number) => void;
  loading: boolean;
}) {
  const columns = [
    {
      key: "select",
      header: "",
      align: "left" as const,
      render: (row: CityOpportunityRow) => (
        <button
          type="button"
          onClick={() => onToggle(row.city_id)}
          disabled={loading}
          className={[
            "flex h-7 w-7 shrink-0 items-center justify-center rounded border text-xs",
            selected.includes(row.city_id)
              ? "border-blue-600 bg-blue-50 text-blue-600 dark:border-blue-400 dark:bg-blue-500/15 dark:text-blue-400"
              : "border-slate-300 text-slate-400 hover:border-blue-400 dark:border-white/15",
            ].join(" ")}
          >
            {selected.includes(row.city_id) ? (
              <Check size={12} strokeWidth={2.5} />
            ) : (
              <span className="leading-none text-center">+</span>
            )}
          </button>
        ),
    },
    {
      key: "city",
      header: "City",
      align: "left" as const,
      render: (row: CityOpportunityRow) => (
        <span className="font-medium text-ink-900">{row.city}</span>
      ),
    },
    {
      key: "revenue",
      header: "Revenue",
      align: "right" as const,
      render: (row: CityOpportunityRow) =>
        row.revenue !== null ? (
          <span className="tabular-nums">{formatINR(row.revenue, { compact: true })}</span>
        ) : (
          <span className="text-slate-400">—</span>
        ),
    },
    {
      key: "score",
      header: "Score",
      align: "right" as const,
      render: (row: CityOpportunityRow) =>
        row.opportunity_score !== null ? (
          <span className="tabular-nums font-medium">
            {row.opportunity_score.toFixed(1)}
          </span>
        ) : (
          <span className="text-slate-400">—</span>
        ),
    },
    {
      key: "rank",
      header: "Rank",
      align: "right" as const,
      render: (row: CityOpportunityRow) =>
        row.rank !== null ? formatNumber(row.rank) : "—",
    },
  ];

  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse" style={{ minWidth: 360 }}>
        <thead>
          <tr>
            {columns.map((col) => (
              <th
                key={col.key}
                className={[
                  "table-header px-2",
                  col.align === "right" ? "text-right" : "text-left",
                ].join(" ")}
              >
                {col.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows
            .sort((a, b) => (a.rank ?? 99) - (b.rank ?? 99))
            .map((row) => {
              const key = `select-${row.city_id}`;
              return (
                <tr key={key}>
                  {columns.map((col) => (
                    <td
                      key={col.key}
                      className={[
                        "table-cell px-2",
                        col.align === "right" ? "text-right tabular-nums" : "",
                      ].join(" ")}
                    >
                      {col.render(row)}
                    </td>
                  ))}
                </tr>
              );
            })}
        </tbody>
      </table>
    </div>
  );
}
