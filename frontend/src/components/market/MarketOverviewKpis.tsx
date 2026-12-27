import { MapPin, TrendingUp, DollarSign, Award, Building, AlertCircle } from "lucide-react";
import type { LucideIcon } from "lucide-react";

import type { MarketOverviewKpis } from "@/types/market";
import { formatINR, formatNumber } from "@/utils/format";

interface KpiCardProps {
  icon: LucideIcon;
  label: string;
  value: string;
  note: string;
  available: boolean;
}

function KpiCard({ icon: Icon, label, value, note, available }: KpiCardProps) {
  return (
    <div className="kpi-card">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="truncate text-xs font-medium text-slate-500 dark:text-slate-400">{label}</p>
          <p
            className={[
              "mt-1.5 text-[26px] font-semibold leading-none tracking-tight tabular-nums",
              available ? "text-ink-900 dark:text-ink-50" : "text-slate-400",
            ].join(" ")}
          >
            {value}
          </p>
          <p className="mt-2 text-2xs leading-relaxed text-slate-400">{note}</p>
        </div>
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-600 dark:bg-blue-500/15 dark:text-blue-400">
          <Icon size={17} strokeWidth={1.9} />
        </span>
      </div>
    </div>
  );
}

interface MarketOverviewKpisProps {
  kpis: MarketOverviewKpis;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}

export function MarketOverviewKpis({ kpis, loading, error, onRetry }: MarketOverviewKpisProps) {
  const chips = [
    {
      label: "Cities analysed",
      value: formatNumber(kpis.cities_analysed),
      note: "10 Indian cities in the dataset.",
      icon: MapPin,
      available: true,
    },
    {
      label: "Highest opportunity city",
      value: kpis.highest_opportunity_city.city ?? "—",
      note: kpis.highest_opportunity_city.score
        ? `Provisional score ${kpis.highest_opportunity_city.score.toFixed(1)}/100`
        : "No score available",
      icon: TrendingUp,
      available: kpis.highest_opportunity_city.city !== null,
    },
    {
      label: "Average opportunity score",
      value: kpis.average_opportunity_score
        ? `${kpis.average_opportunity_score.toFixed(1)} / 100`
        : "—",
      note: "Internal-performance-based provisional score.",
      icon: Award,
      available: kpis.average_opportunity_score !== null,
    },
    {
      label: "Highest revenue city",
      value: kpis.highest_revenue_city.city ?? "—",
      note: kpis.highest_revenue_city.revenue
        ? `${formatINR(kpis.highest_revenue_city.revenue, { compact: true })} net`
        : "No revenue data",
      icon: DollarSign,
      available: kpis.highest_revenue_city.city !== null,
    },
    {
      label: "Highest contribution margin",
      value: kpis.highest_contribution_margin_city.city ?? "—",
      note: kpis.highest_contribution_margin_city.margin
        ? `${kpis.highest_contribution_margin_city.margin.toFixed(1)}% gross margin`
        : "No margin data",
      icon: Building,
      available: kpis.highest_contribution_margin_city.city !== null,
    },
    {
      label: "Cities needing research",
      value: formatNumber(kpis.cities_requiring_further_research.length),
      note: "No imported market research on file.",
      icon: AlertCircle,
      available: kpis.cities_requiring_further_research.length > 0,
    },
  ];

  return (
    <section className="card p-5">
      <header className="mb-4">
        <h3 className="section-title">Market overview</h3>
        <p className="section-subtitle">
          QuickBite expansion picture across the 10 cities, from real database records and
          imported market research where available.
        </p>
      </header>

      {error && (
        <div className="mb-4">
          <p className="text-xs text-red-700 dark:text-red-300">{error}</p>
          <button type="button" onClick={onRetry} className="btn-ghost">
            Retry
          </button>
        </div>
      )}

      {loading && !error ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="kpi-card">
              <div className="flex items-start justify-between gap-3">
                <div className="flex flex-col gap-2">
                  <div className="skeleton h-3 w-28" />
                  <div className="skeleton h-8 w-28" />
                  <div className="skeleton h-3 w-40" />
                </div>
                <div className="skeleton h-9 w-9 shrink-0 rounded-lg" />
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {chips.map((chip) => (
            <KpiCard
              key={chip.label}
              icon={chip.icon}
              label={chip.label}
              value={chip.value}
              note={chip.note}
              available={chip.available}
            />
          ))}
        </div>
      )}

      {kpis.imported_market_research_records > 0 && (
        <p data-visual-mask="import-summary" className="mt-3 text-2xs leading-relaxed text-slate-400">
          {kpis.imported_market_research_records} imported market-research record
          {kpis.imported_market_research_records === 1 ? "" : "s"} ·{" "}
          {kpis.imported_competitor_records} imported competitor record
          {kpis.imported_competitor_records === 1 ? "" : "s"}. Synthetic demo data is
          used for all other figures.
        </p>
      )}
    </section>
  );
}
