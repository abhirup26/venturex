import { useState } from "react";
import { MapPin, Database, ChevronDown } from "lucide-react";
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
import { PageHeader } from "@/components/common/PageHeader";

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
      <PageHeader
        title="Market Expansion & Competitive Intelligence"
        description="Expansion opportunity scoring for the 10 cities, real QuickBite performance data, competitive intelligence and market-research import. All figures come from the VentureX database or user imports."
        period={data.overview?.scored_cities?.length ? { start: "2025-12-04", end: "2026-12-04" } : null}
        loading={loading}
        errorCount={error ? 1 : 0}
        onRetry={handleRefresh}
        actions={
          <span className="chip">
            <Database size={12} className="text-slate-400" />
            Source: SQLite + user imports
          </span>
        }
      />

      <div className="flex flex-wrap gap-1 border-b border-line/70">
        {navItems.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setSection(item.id)}
            aria-pressed={section === item.id}
            className={[
              "-mb-px flex items-center gap-1.5 border-b-2 px-3 py-2 text-sm font-medium transition-colors",
              section === item.id
                ? "border-blue-500 text-ink-900 dark:text-ink-50"
                : "border-transparent text-slate-500 hover:text-ink-900 dark:text-slate-400 dark:hover:text-slate-200",
            ].join(" ")}
          >
            <item.icon size={14} />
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
          <h4 className="mb-2 text-sm font-semibold text-ink-900 dark:text-ink-50">Select a city for report</h4>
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
                      ? "border-blue-600 bg-blue-600 text-white"
                      : "border-line text-slate-600 hover:border-blue-400 hover:text-blue-700 dark:text-slate-300 dark:hover:text-blue-300",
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
