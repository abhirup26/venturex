import { useState } from "react";
import { MapPin, Database, RefreshCw, ChevronDown } from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { useMarketData } from "@/hooks/useMarketData";
import {
  MarketOverviewKpis,
  CityOpportunityTable,
  OpportunityScoreChart,
  RevenueVsGrowthChart,
  CityProfitabilityChart,
  ScoringControls,
  CityComparison,
  CompetitiveIntelligence,
  MarketResearchImport,
  ExpansionReport,
} from "@/components/market";
import { formatDateRange } from "@/utils/format";

type Section = "overview" | "ranking" | "scoring" | "comparison" | "competitive" | "import" | "report";

export function ExpansionPage() {
  const {
    data,
    refresh,
    refreshReport,
    setWeights,
    weights,
    recalc,
    recalcLoading,
    importResult,
    importData,
  } = useMarketData();

  const [section, setSection] = useState<Section>("overview");
  const [selectedCityId, setSelectedCityId] = useState<number | null>(null);

  const loading = data.loading;
  const error = data.error;

  const handleRefresh = () => {
    refresh();
  };

  const handleReportRefresh = () => {
    if (selectedCityId !== null) {
      refreshReport(selectedCityId);
    }
  };

  const handleImport = async (file: File, sourceName: string) => {
    await importData(file, sourceName);
  };

  const navItems: { id: Section; label: string; icon: LucideIcon }[] = [
    { id: "overview", label: "Overview", icon: Database },
    { id: "ranking", label: "City ranking", icon: MapPin },
    { id: "scoring", label: "Scoring", icon: ChevronDown },
    { id: "comparison", label: "City comparison", icon: MapPin },
    { id: "competitive", label: "Competitive", icon: MapPin },
    { id: "import", label: "Import", icon: MapPin },
    { id: "report", label: "Report", icon: MapPin },
  ];

  const cities = data.opportunity?.scored_cities ?? [];

  return (
    <div className="space-y-3">
      <header className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-xl font-semibold tracking-tight text-ink-900">
              Market Expansion &amp; Competitive Intelligence
            </h2>
            <span
              className={[
                "badge",
                error
                  ? "bg-red-50 text-red-700"
                  : loading
                  ? "bg-slate-100 text-slate-500"
                  : "bg-emerald-50 text-emerald-700",
              ].join(" ")}
            >
              <span className="h-1.5 w-1.5 rounded-full bg-current" />
              {error ? "Error" : loading ? "Refreshing" : "Live API"}
            </span>
          </div>
          <p className="mt-1 max-w-3xl text-sm leading-relaxed text-slate-500">
            Expansion opportunity scoring for the 10 cities, real QuickBite performance data,
            competitive intelligence and market-research import.
          </p>
          <p className="mt-1 text-xs text-slate-400">
            {data.overview?.scored_cities?.length ? formatDateRange("2025-12-04", "2026-12-04") : "Loading reporting period…"}
            {" · "}
            All figures from the VentureX database or user imports · Amounts in INR
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="chip">
            <Database size={12} className="text-slate-400" />
            Source: SQLite + user imports
          </span>
          <button
            type="button"
            onClick={handleRefresh}
            disabled={loading}
            className="btn-ghost disabled:opacity-60"
          >
            <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
            {loading ? "Refreshing" : "Refresh"}
          </button>
        </div>
      </header>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {error}
          <button type="button" onClick={handleRefresh} className="font-medium ml-2 underline">
            Retry
          </button>
        </div>
      )}

      <div className="flex flex-wrap gap-1 border-b border-line/70 pb-2">
        {navItems.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setSection(item.id)}
            className={[
              "flex items-center gap-1.5 rounded-t px-3 py-1.5 text-xs font-medium transition-colors",
              section === item.id
                ? "bg-ink-900 text-white"
                : "text-slate-500 hover:text-ink-900 hover:bg-slate-100",
            ].join(" ")}
          >
            <item.icon size={13} />
            {item.label}
          </button>
        ))}
      </div>

      <section aria-label="Market overview">
        <MarketOverviewKpis
          kpis={data.overview?.kpis ?? { cities_analysed: 0, highest_opportunity_city: { city: null, score: null }, average_opportunity_score: null, highest_revenue_city: { city: null, revenue: null }, highest_contribution_margin_city: { city: null, margin: null }, cities_requiring_further_research: [], imported_market_research_records: 0, imported_competitor_records: 0 }}
          loading={loading}
          error={error}
          onRetry={handleRefresh}
        />
      </section>

      {section === "ranking" && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <CityOpportunityTable
              rows={cities}
              loading={loading}
              error={error}
              onRetry={handleRefresh}
            />
            <OpportunityScoreChart
              rows={cities}
              loading={loading}
              error={error}
              onRetry={handleRefresh}
            />
          </div>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <RevenueVsGrowthChart
              rows={cities}
              loading={loading}
              error={error}
              onRetry={handleRefresh}
            />
            <CityProfitabilityChart
              rows={cities}
              loading={loading}
              error={error}
              onRetry={handleRefresh}
            />
          </div>
        </div>
      )}

      {section === "scoring" && (
        <ScoringControls
          weights={weights}
          onWeightsChange={setWeights}
          onReset={() => setWeights({
            demand_potential: 20,
            order_growth: 18,
            revenue_potential: 15,
            average_order_value: 12,
            contribution_margin: 15,
            competition_intensity: 10,
            delivery_cost: 10,
          })}
          onRecalc={recalc}
          recalcLoading={recalcLoading}
        />
      )}

      {section === "comparison" && (
                  <CityComparison
            rows={cities}
            loading={loading}
            onRetry={handleRefresh}
          />
      )}

      {section === "competitive" && (
        <CompetitiveIntelligence
          competitors={data.competitors?.demo_competitors ?? []}
          analysis={data.competitorAnalysis?.by_city ?? []}
          loading={loading}
          error={error}
          onRetry={handleRefresh}
        />
      )}

      {section === "import" && (
        <MarketResearchImport
          importedData={data.importedData ?? null}
          importResult={importResult}
          onImport={handleImport}
          onRefresh={handleRefresh}
          loading={loading}
        />
      )}

      {section === "report" && (
        <ExpansionReport
          report={
            selectedCityId !== null
              ? data.expansionReport ?? null
              : null
          }
          loading={loading}
          error={error}
          onRetry={handleRefresh}
          onRefresh={handleReportRefresh}
        />
      )}

      {section === "report" && cities.length > 0 && (
        <div className="card px-5 py-3">
          <h4 className="text-sm font-semibold text-ink-900 mb-2">Select a city for report</h4>
          <div className="flex flex-wrap gap-2">
            {cities
              .sort((a, b) => (a.rank ?? 99) - (b.rank ?? 99))
              .map((city) => (
                <button
                  key={city.city_id}
                  type="button"
                  onClick={() => {
                    setSelectedCityId(city.city_id);
                    refreshReport(city.city_id);
                  }}
                  className={[
                    "rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors",
                    selectedCityId === city.city_id
                      ? "border-ink-900 bg-ink-900 text-white"
                      : "border-slate-300 text-slate-600 hover:border-ink-400",
                  ].join(" ")}
                >
                  #{city.rank ?? "?"} {city.city}
                </button>
              ))}
          </div>
        </div>
      )}

      <p className="pb-2 text-2xs leading-relaxed text-slate-400">
        Opportunity scores are provisional and based on internal QuickBite performance indicators
        and seeded demo city/competitor figures. External market data is included only when imported
        by the user. Entering a city is not guaranteed to be profitable.
      </p>
    </div>
  );
}
