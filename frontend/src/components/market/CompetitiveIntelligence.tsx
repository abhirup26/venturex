import type { CompetitorRow, CompetitorAnalysisRow } from "@/types/market";
import { formatINR } from "@/utils/format";
import { ChartCard } from "@/components/charts/ChartCard";
import { useChartTheme } from "@/components/charts/chartTheme";
import { DataTable, TableCard } from "@/components/common/DataTable";
import { EmptyPanel } from "@/components/common/States";
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from "recharts";

interface CompetitiveIntelligenceProps {
  competitors: CompetitorRow[];
  analysis: CompetitorAnalysisRow[];
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}

export function CompetitiveIntelligence({
  competitors,
  analysis,
  loading,
  error,
  onRetry,
}: CompetitiveIntelligenceProps) {
  const chart = useChartTheme();
  const demoCompetitors = competitors.filter((c) => c.source === "DEMO ESTIMATE");
  const importedCompetitors = competitors.filter((c) => c.source === "USER_PROVIDED");

  const columns = [
    {
      key: "name",
      header: "Competitor",
      align: "left" as const,
      render: (row: CompetitorRow) => (
        <div className="flex flex-col">
          <span className="font-medium text-ink-900">{row.name}</span>
          <span className="text-2xs text-slate-400">{row.city}</span>
        </div>
      ),
    },
    {
      key: "source",
      header: "Data source",
      align: "left" as const,
      render: (row: CompetitorRow) => {
        if (row.source === "DEMO ESTIMATE") {
          return (
            <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600 dark:bg-white/[0.07] dark:text-slate-300">
              <span className="h-1.5 w-1.5 rounded-full bg-slate-400" />
              Synthetic demo
            </span>
          );
        }
        return (
          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
              Imported
          </span>
        );
      },
    },
    {
      key: "pricing",
      header: "Pricing",
      align: "right" as const,
      render: (row: CompetitorRow) => {
        if (row.delivery_fee !== null && row.delivery_fee > 0) {
          return (
            <span className="tabular-nums">
              Delivery fee: {formatINR(row.delivery_fee)}
            </span>
          );
        }
        if (row.pricing_position) {
          return <span className="text-slate-600 dark:text-slate-300">{row.pricing_position}</span>;
        }
        return <span className="text-slate-400">—</span>;
      },
    },
    {
      key: "rating",
      header: "Rating",
      align: "right" as const,
      render: (row: CompetitorRow) =>
        row.customer_rating !== null ? (
          <span className="tabular-nums">
            {row.customer_rating.toFixed(1)} / 5.0
          </span>
        ) : (
          <span className="text-slate-400">—</span>
        ),
    },
    {
      key: "deliveryTime",
      header: "Est. delivery",
      align: "right" as const,
      render: (row: CompetitorRow) =>
        row.estimated_delivery_time !== null ? (
          <span className="tabular-nums">{row.estimated_delivery_time} min</span>
        ) : (
          <span className="text-slate-400">—</span>
        ),
    },
    {
      key: "marketShare",
      header: "Est. market share",
      align: "right" as const,
      render: (row: CompetitorRow) =>
        row.estimated_market_share !== null ? (
          <span className="tabular-nums">{row.estimated_market_share.toFixed(1)}%</span>
        ) : (
          <span className="text-slate-400">—</span>
        ),
    },
  ];

  const countColumns = [
    {
      key: "city",
      header: "City",
      align: "left" as const,
      render: (row: CompetitorAnalysisRow) => (
        <span className="font-medium text-ink-900">{row.city}</span>
      ),
    },
    {
      key: "demo",
      header: "Demo competitors",
      align: "right" as const,
      render: (row: CompetitorAnalysisRow) =>
        row.demo_competitor_count > 0 ? (
          <span className="tabular-nums">{row.demo_competitor_count}</span>
        ) : (
          <span className="text-slate-400">0</span>
        ),
    },
    {
      key: "imported",
      header: "Imported",
      align: "right" as const,
      render: (row: CompetitorAnalysisRow) =>
        row.imported_competitor_count > 0 ? (
          <span className="tabular-nums text-emerald-700 dark:text-emerald-300">
            {row.imported_competitor_count}
          </span>
        ) : (
          <span className="text-slate-400">0</span>
        ),
    },
    {
      key: "total",
      header: "Total records",
      align: "right" as const,
      render: (row: CompetitorAnalysisRow) => (
        <span className="tabular-nums font-medium">{row.total_competitor_records}</span>
      ),
    },
    {
      key: "maxShare",
      header: "Max est. share",
      align: "right" as const,
      render: (row: CompetitorAnalysisRow) =>
        row.demo_max_market_share !== null ? (
          <span className="tabular-nums">{row.demo_max_market_share.toFixed(1)}%</span>
        ) : (
          <span className="text-slate-400">—</span>
        ),
    },
    {
      key: "avgRating",
      header: "Avg rating",
      align: "right" as const,
      render: (row: CompetitorAnalysisRow) =>
        row.demo_avg_rating !== null ? (
          <span className="tabular-nums">{row.demo_avg_rating.toFixed(1)}</span>
        ) : (
          <span className="text-slate-400">—</span>
        ),
    },
  ];

  const pricingChartData = analysis
    .filter((r) => r.demo_pricing_fees.length > 0)
    .map((r) => ({
      city: r.city,
      fees: r.demo_pricing_fees.length,
    }));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h3 className="section-title">Competitive intelligence</h3>
          <p className="section-subtitle">
            Competitor records: seeded synthetic demo data (not real competitors) and any
            user-imported competitor data, labelled separately.
          </p>
        </div>
        <span className="chip">
          <span className="h-1.5 w-1.5 rounded-full bg-slate-400" />
          {demoCompetitors.length} demo · {importedCompetitors.length} imported
        </span>
      </div>

      {error && (
        <div className="rounded-lg border border-red-100 bg-red-50/60 px-3 py-2 text-xs text-red-700 dark:border-red-500/20 dark:bg-red-500/10 dark:text-red-300">
          {error}
          <button type="button" onClick={onRetry} className="font-medium ml-2 underline">
            Retry
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <TableCard
          title="Competitor details"
          subtitle="Each row is one competitor record. Demo data is synthetic; imported data is user-provided."
          count={`${demoCompetitors.length + importedCompetitors.length} records`}
          loading={loading}
          isEmpty={!competitors.length && !loading && !error}
          emptyMessage="No competitor records available."
          footnote="Demo market shares are estimates, not verified competitor intelligence."
        >
          {competitors.length === 0 && !loading && !error ? (
            <EmptyPanel message="No competitor records." />
          ) : (
            <DataTable
              columns={columns}
              rows={competitors}
              rowKey={(row) => `${row.source}-${row.city_id}-${row.name}`}
              minWidth={600}
            />
          )}
        </TableCard>

        <TableCard
          title="Competitor count by city"
          subtitle="Number of demo and imported competitor records per city."
          loading={loading}
          isEmpty={!analysis.length && !loading && !error}
          emptyMessage="No analysis data."
        >
          {analysis.length === 0 && !loading && !error ? (
            <EmptyPanel message="No city analysis data." />
          ) : (
            <DataTable
              columns={countColumns}
              rows={analysis}
              rowKey={(row) => `analysis-${row.city_id}`}
              minWidth={420}
            />
          )}
        </TableCard>
      </div>

      <ChartCard
        title="Demo competitor pricing fees"
        subtitle="Delivery fee bands from seeded demo competitor records."
        footer="Displayed as the number of demo competitor records at each delivery fee."
      >
        {pricingChartData.length === 0 ? (
          <div className="flex items-center justify-center h-40 text-sm text-slate-400">
            No demo pricing fees to display.
          </div>
        ) : (
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={pricingChartData} margin={{ top: 8, right: 8, bottom: 8, left: 8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={chart.grid} />
              <XAxis dataKey="city" tick={{ fontSize: 11, fill: chart.axis }} />
              <YAxis
                tick={{ fontSize: 11, fill: chart.axis }}
                label={{ value: "Records", angle: -90, position: "insideLeft", fontSize: 11, fill: chart.axis }}
              />
              <Tooltip
                content={({ active, payload }) => {
                  if (!active || !payload || !payload.length) return null;
                  const d = payload[0].payload;
                  return (
                    <div className="rounded-lg border border-line/80 bg-[var(--vx-surface)] p-2 text-xs shadow-pop dark:border-white/10">
                      <p className="font-medium text-ink-900 dark:text-ink-50">{d.city}</p>
                      <p>{d.fees} demo competitor record{d.fees === 1 ? "" : "s"}</p>
                    </div>
                  );
                }}
              />
              <Bar dataKey="fees" fill="#64748b" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        )}
      </ChartCard>

      <div className="rounded-lg border border-amber-200 bg-amber-50/60 p-3 text-xs text-amber-800 dark:border-amber-500/20 dark:bg-amber-500/10 dark:text-amber-300">
        <p className="font-medium">Important</p>
        <p className="mt-1 leading-relaxed">
          Synthetic demo competitor records are seeded figures for illustration, not verified
          real-world competitor intelligence. Import competitor data through the market research
          upload to add user-provided competitor records. Market shares shown here are estimates,
          not verified facts.
        </p>
      </div>
    </div>
  );
}
