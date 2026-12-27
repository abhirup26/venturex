import { BarChart3, TrendingUp } from "lucide-react";
import type { CityOpportunityRow } from "@/types/market";
import { formatINR, formatNumber } from "@/utils/format";
import { DataTable, TableCard } from "@/components/common/DataTable";

interface CityOpportunityTableProps {
  rows: CityOpportunityRow[];
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}

export function CityOpportunityTable({
  rows,
  loading,
  error,
  onRetry,
}: CityOpportunityTableProps) {
  const columns = [
    {
      key: "rank",
      header: "#",
      align: "left" as const,
      render: (row: CityOpportunityRow) =>
        row.rank !== null ? formatNumber(row.rank) : "—",
      cellClassName: "text-slate-400",
    },
    {
      key: "city",
      header: "City",
      align: "left" as const,
      render: (row: CityOpportunityRow) => (
        <div className="font-medium text-ink-900">{row.city}</div>
      ),
    },
    {
      key: "revenue",
      header: "Net revenue",
      align: "right" as const,
      render: (row: CityOpportunityRow) =>
        row.revenue !== null ? (
          <span className="tabular-nums text-ink-900">
            {formatINR(row.revenue, { compact: true })}
          </span>
        ) : (
          <span className="text-slate-400">—</span>
        ),
    },
    {
      key: "orders",
      header: "Orders",
      align: "right" as const,
      render: (row: CityOpportunityRow) =>
        row.orders !== null ? (
          <span className="tabular-nums">{formatNumber(row.orders)}</span>
        ) : (
          <span className="text-slate-400">—</span>
        ),
    },
    {
      key: "aov",
      header: "AOV",
      align: "right" as const,
      render: (row: CityOpportunityRow) =>
        row.average_order_value !== null ? (
          <span className="tabular-nums">
            {formatINR(row.average_order_value, { compact: true })}
          </span>
        ) : (
          <span className="text-slate-400">—</span>
        ),
    },
    {
      key: "growth",
      header: "Growth",
      align: "right" as const,
      render: (row: CityOpportunityRow) =>
        row.order_growth_rate !== null ? (
          <span className="tabular-nums text-emerald-600 dark:text-emerald-400">
            {row.order_growth_rate.toFixed(1)}%
          </span>
        ) : (
          <span className="text-slate-400">—</span>
        ),
    },
    {
      key: "margin",
      header: "Gross margin",
      align: "right" as const,
      render: (row: CityOpportunityRow) =>
        row.gross_margin_pct !== null ? (
          <span className="tabular-nums">
            {row.gross_margin_pct.toFixed(1)}%
          </span>
        ) : (
          <span className="text-slate-400">—</span>
        ),
    },
    {
      key: "competitors",
      header: "Competitors",
      align: "right" as const,
      render: (row: CityOpportunityRow) =>
        row.competitor_count !== null ? (
          <span className="tabular-nums">{formatNumber(row.competitor_count)}</span>
        ) : (
          <span className="text-slate-400">—</span>
        ),
    },
    {
      key: "score",
      header: "Opportunity score",
      align: "right" as const,
      render: (row: CityOpportunityRow) =>
        row.opportunity_score !== null ? (
          <span className="tabular-nums font-medium text-ink-900">
            {row.opportunity_score.toFixed(1)} / 100
          </span>
        ) : (
          <span className="text-slate-400">—</span>
        ),
    },
    {
      key: "confidence",
      header: "Data confidence",
      align: "left" as const,
      render: (row: CityOpportunityRow) => {
        if (row.data_confidence === "imported research available") {
          return (
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300">
              Imported research
            </span>
          );
        }
        if (row.data_confidence === "internal performance data only") {
          return (
            <span className="inline-flex items-center gap-1 rounded-full bg-blue-50 px-2 py-0.5 text-xs font-medium text-blue-700 dark:bg-blue-500/15 dark:text-blue-300">
              Internal data
            </span>
          );
        }
        return <span className="text-slate-400">—</span>;
      },
    },
  ];

  return (
    <TableCard
      title="City opportunity ranking"
      subtitle="10 cities ranked by provisional opportunity score. Real QuickBite performance data and seeded demo indicators."
      count={rows.length ? `10 cities` : undefined}
      loading={loading}
      error={error}
      onRetry={onRetry}
      isEmpty={!rows.length && !loading && !error}
      emptyMessage="No city opportunity data available."
      footnote={
        <>
          <span className="flex items-center gap-1">
            <TrendingUp size={11} className="text-emerald-600 dark:text-emerald-400" />
            Higher score = stronger expansion opportunity.
          </span>
          {" · "}
          <span className="flex items-center gap-1">
            <BarChart3 size={11} className="text-blue-600 dark:text-blue-400" />
            Scores are provisional and re-calculated on each request.
          </span>
        </>
      }
    >
      <DataTable
        columns={columns}
        rows={rows}
        rowKey={(row) => `${row.city_id}-${row.rank}`}
        minWidth={820}
      />
    </TableCard>
  );
}
