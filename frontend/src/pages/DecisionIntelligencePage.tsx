import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { PageHeader } from "@/components/common/PageHeader";
import { EmptyPanel } from "@/components/common/States";
import { errorMessage } from "@/services/api";
import { useFilters } from "@/context/filter-context";
import { toFilterParams } from "@/services/filters";
import {
  fetchOpportunities,
  fetchSmartRecommendations,
  fetchDataQuality,
  runWhatIf,
} from "@/services/decisionIntelligence";

function formatNumber(value: unknown): string {
  if (value === null || value === undefined) return "—";
  const number = Number(value);
  if (Number.isNaN(number)) return String(value);
  return number.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

type Tab = "opportunities" | "recommendations" | "whatif" | "dataquality";

const TABS: { id: Tab; label: string }[] = [
  { id: "opportunities", label: "Opportunities" },
  { id: "recommendations", label: "Smart recommendations" },
  { id: "whatif", label: "What-if simulator" },
  { id: "dataquality", label: "Data quality" },
];

export function DecisionIntelligencePage() {
  const { filters } = useFilters();
  const params = useMemo(() => toFilterParams(filters), [filters]);
  const [tab, setTab] = useState<Tab>("opportunities");
  const [loading, setLoading] = useState(true);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [refreshIndex, setRefreshIndex] = useState(0);
  const requestId = useRef(0);

  const [opportunities, setOpportunities] = useState<any>(null);
  const [recommendations, setRecommendations] = useState<any>(null);
  const [dataQuality, setDataQuality] = useState<any>(null);
  const [whatIf, setWhatIf] = useState<any>(null);
  const [whatIfLoading, setWhatIfLoading] = useState(false);
  const [whatIfError, setWhatIfError] = useState<string | null>(null);

  const [priceChange, setPriceChange] = useState(0);
  const [volumeChange, setVolumeChange] = useState(0);
  const [productCostChange, setProductCostChange] = useState(0);
  const [marketingChange, setMarketingChange] = useState(0);
  const [opexChange, setOpexChange] = useState(0);
  const [retentionChange, setRetentionChange] = useState(0);
  const [marketingOverride, setMarketingOverride] = useState("");
  const [opexOverride, setOpexOverride] = useState("");

  const refresh = () => setRefreshIndex((i) => i + 1);

  // The simulator reads the latest slider values through a ref so the baseline
  // effect can stay keyed to the active filters (params) and refresh ticks only.
  const simulationInputs = useRef({
    priceChange: 0,
    volumeChange: 0,
    productCostChange: 0,
    marketingChange: 0,
    opexChange: 0,
    retentionChange: 0,
    marketingOverride: "",
    opexOverride: "",
  });

  useEffect(() => {
    simulationInputs.current = {
      priceChange,
      volumeChange,
      productCostChange,
      marketingChange,
      opexChange,
      retentionChange,
      marketingOverride,
      opexOverride,
    };
  });

  const runSimulation = useCallback(
    async (signal?: AbortSignal) => {
      const current = requestId.current;
      const inputs = simulationInputs.current;
      setWhatIfLoading(true);
      setWhatIfError(null);
      try {
        const result = await runWhatIf(
          params,
          {
            price_change_pct: inputs.priceChange,
            volume_change_pct: inputs.volumeChange,
            product_cost_change_pct: inputs.productCostChange,
            marketing_spend_change_pct: inputs.marketingChange,
            operating_expense_change_pct: inputs.opexChange,
            retention_rate_change_pct: inputs.retentionChange,
            marketing_spend_override:
              inputs.marketingOverride === "" ? null : Number(inputs.marketingOverride),
            operating_expense_override:
              inputs.opexOverride === "" ? null : Number(inputs.opexOverride),
          },
          signal
        );
        if (current !== requestId.current || signal?.aborted) return;
        setWhatIf(result);
      } catch (error) {
        if (current !== requestId.current || signal?.aborted) return;
        setWhatIfError(errorMessage(error));
      } finally {
        if (current === requestId.current && !signal?.aborted) setWhatIfLoading(false);
      }
    },
    [params]
  );

  useEffect(() => {
    const controller = new AbortController();
    const current = ++requestId.current;
    setLoading(true);
    setErrors({});
    setOpportunities(null);
    setRecommendations(null);
    setDataQuality(null);

    const run = async () => {
      const results = await Promise.allSettled([
        fetchOpportunities(params, controller.signal),
        fetchSmartRecommendations(params, controller.signal),
        fetchDataQuality(params, controller.signal),
      ]);
      if (current !== requestId.current || controller.signal.aborted) return;
      const keys = ["opportunities", "recommendations", "dataQuality"] as const;
      const errs: Record<string, string> = {};
      results.forEach((result, i) => {
        if (result.status === "rejected") errs[keys[i]] = errorMessage(result.reason);
      });
      setOpportunities(results[0].status === "fulfilled" ? results[0].value : null);
      setRecommendations(results[1].status === "fulfilled" ? results[1].value : null);
      setDataQuality(results[2].status === "fulfilled" ? results[2].value : null);
      setErrors(errs);
      setLoading(false);
    };
    void run();
    // Baseline for the simulator follows the active filters.
    void runSimulation(controller.signal);
    return () => controller.abort();
  }, [params, refreshIndex, runSimulation]);

  const errorCount = Object.values(errors).filter(Boolean).length;
  const opportunityItems = opportunities?.opportunities ?? [];
  const chartData = [...opportunityItems]
    .sort((a: any, b: any) => (b.priority_score ?? 0) - (a.priority_score ?? 0))
    .slice(0, 10)
    .map((item: any) => ({ name: item.title, score: item.priority_score }));

  return (
    <div className="space-y-4">
      <PageHeader
        title="Decision Intelligence"
        description="Opportunity detection, smart recommendations and what-if simulation. All figures come from the VentureX database for the selected filters; simulations are estimates, not actual results."
        period={null}
        loading={loading}
        errorCount={errorCount}
        onRetry={refresh}
      />

      {errorCount > 0 && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
          {errorCount} section{errorCount === 1 ? "" : "s"} could not be loaded.
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        {TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setTab(item.id)}
            className={tab === item.id ? "btn-primary" : "btn-ghost"}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === "opportunities" && (
        <section className="space-y-4">
          <div className="card p-4">
            <h3 className="mb-2 text-sm font-semibold">Opportunity priority</h3>
            {loading && opportunityItems.length === 0 ? (
              <p className="text-sm text-slate-500 dark:text-slate-400">Loading…</p>
            ) : opportunityItems.length === 0 ? (
              <EmptyPanel message="No opportunities detected for the selected filters." />
            ) : (
              <div className="h-[260px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} layout="vertical" margin={{ left: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis type="number" domain={[0, 100]} />
                    <YAxis type="category" dataKey="name" width={180} tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Bar dataKey="score" fill="#2563eb" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          <div className="card p-4">
            <h3 className="mb-2 text-sm font-semibold">Detected opportunities</h3>
            {opportunityItems.length ? (
              <div className="space-y-3">
                {opportunityItems.map((item: any) => (
                  <div key={item.id} className="rounded-lg border border-line dark:border-white/10 p-3">
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <p className="text-sm font-semibold text-slate-900">{item.title}</p>
                        <p className="text-xs text-slate-500 dark:text-slate-400">{item.type}</p>
                      </div>
                      <span className="chip">
                        {item.priority} · {formatNumber(item.priority_score)}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-slate-700 dark:text-slate-300">{item.supporting_data}</p>
                    <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">Impact: {item.business_impact}</p>
                    <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">Action: {item.recommended_action}</p>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-slate-500 dark:text-slate-400">No opportunities detected.</p>
            )}
          </div>
        </section>
      )}

      {tab === "recommendations" && (
        <section className="space-y-3">
          {(recommendations?.recommendations ?? []).length ? (
            recommendations.recommendations.map((rec: any) => (
              <div key={rec.id} className="card p-4">
                <div className="flex items-start justify-between gap-3">
                  <h3 className="text-sm font-semibold text-slate-900">{rec.title}</h3>
                  <span className="chip">
                    {rec.priority} · {rec.confidence}
                  </span>
                </div>
                <p className="mt-1 text-sm text-slate-700 dark:text-slate-300">What: {rec.what_is_happening}</p>
                <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">Why: {rec.why_is_it_happening}</p>
                <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">Action: {rec.recommended_action}</p>
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                  Metric: {rec.supporting_metric ?? "—"} · Score: {formatNumber(rec.overall_score)}
                </p>
                {rec.expected_impact && (
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">Expected impact: {rec.expected_impact}</p>
                )}
              </div>
            ))
          ) : (
            <div className="card p-4 text-sm text-slate-500 dark:text-slate-400">No recommendations generated for this window.</div>
          )}
        </section>
      )}

      {tab === "whatif" && (
        <section className="space-y-4">
          <div className="card p-4">
            <h3 className="mb-3 text-sm font-semibold">Adjust inputs</h3>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-5">
              {[
                ["Price change %", priceChange, setPriceChange],
                ["Volume change %", volumeChange, setVolumeChange],
                ["Product cost change %", productCostChange, setProductCostChange],
                ["Marketing spend change %", marketingChange, setMarketingChange],
                ["Operating expense change %", opexChange, setOpexChange],
                ["Retention rate change %", retentionChange, setRetentionChange],
              ].map(([label, value, setter]: any) => (
                <label key={label} className="text-xs text-slate-600 dark:text-slate-300">
                  {label}
                  <input
                    type="number"
                    className="mt-1 w-full rounded border border-line dark:border-white/10 px-2 py-1 text-sm"
                    value={value}
                    onChange={(e) => setter(Number(e.target.value))}
                  />
                </label>
              ))}
            </div>
            <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2">
              <label className="text-xs text-slate-600 dark:text-slate-300">
                Hypothetical marketing spend (optional)
                <input
                  type="number"
                  className="mt-1 w-full rounded border border-line dark:border-white/10 px-2 py-1 text-sm"
                  value={marketingOverride}
                  onChange={(e) => setMarketingOverride(e.target.value)}
                  placeholder="Leave blank to use historical data"
                />
              </label>
              <label className="text-xs text-slate-600 dark:text-slate-300">
                Hypothetical operating expenses (optional)
                <input
                  type="number"
                  className="mt-1 w-full rounded border border-line dark:border-white/10 px-2 py-1 text-sm"
                  value={opexOverride}
                  onChange={(e) => setOpexOverride(e.target.value)}
                  placeholder="Leave blank to use historical data"
                />
              </label>
            </div>
            <div className="mt-3 flex gap-2">
              <button type="button" className="btn-primary" onClick={() => void runSimulation()}>
                Run simulation
              </button>
            </div>
            {whatIf?.baseline_sources && (
              <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                Baseline sources: marketing {whatIf.baseline_sources.marketing_spend}, operating expenses{" "}
                {whatIf.baseline_sources.operating_expenses}, total expenses {whatIf.baseline_sources.total_expenses}.
              </p>
            )}
            {whatIfError && <p className="mt-2 text-xs text-red-600">{whatIfError}</p>}
            {whatIfLoading && <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">Running simulation…</p>}
          </div>

          {whatIf && (
            <>
              <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
                {whatIf.label}
              </div>
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <div className="card p-4">
                  <h3 className="mb-2 text-sm font-semibold">Baseline</h3>
                  <table className="w-full text-xs">
                    <tbody>
                      {Object.entries(whatIf.baseline ?? {}).map(([key, value]) => (
                        <tr key={key} className="border-t border-slate-100">
                          <td className="py-1 text-slate-500 dark:text-slate-400">{key}</td>
                          <td className="py-1 text-right font-semibold">{formatNumber(value)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="card p-4">
                  <h3 className="mb-2 text-sm font-semibold">Simulated</h3>
                  <table className="w-full text-xs">
                    <tbody>
                      {Object.entries(whatIf.simulated ?? {}).map(([key, value]) => (
                        <tr key={key} className="border-t border-slate-100">
                          <td className="py-1 text-slate-500 dark:text-slate-400">{key}</td>
                          <td className="py-1 text-right font-semibold">{formatNumber(value)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
              <div className="card p-4">
                <h3 className="mb-2 text-sm font-semibold">Change</h3>
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-left text-slate-500 dark:text-slate-400">
                      <th className="py-1">Metric</th>
                      <th className="py-1">Absolute</th>
                      <th className="py-1">Percent</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[
                      ["Revenue", whatIf.change?.revenue, whatIf.change?.revenue_pct],
                      ["Gross profit", whatIf.change?.gross_profit, whatIf.change?.gross_profit_pct],
                      ["Net profit", whatIf.change?.net_profit, whatIf.change?.net_profit_pct],
                      ["Total expenses", whatIf.change?.total_expenses, whatIf.change?.total_expenses_pct],
                    ].map(([label, abs, pct]) => (
                      <tr key={String(label)} className="border-t border-slate-100">
                        <td className="py-1">{label}</td>
                        <td className="py-1">{formatNumber(abs)}</td>
                        <td className="py-1">{formatNumber(pct)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                  Data availability: marketing spend{" "}
                  {whatIf.data_availability?.marketing_spend_available ? "available" : "unavailable"}; expenses{" "}
                  {whatIf.data_availability?.expense_data_available ? "available" : "unavailable"}.
                </p>
              </div>
            </>
          )}
        </section>
      )}

      {tab === "dataquality" && (
        <section className="space-y-4">
          <div className="card p-4">
            <h3 className="mb-2 text-sm font-semibold">Data completeness</h3>
            <p className="text-sm text-slate-700 dark:text-slate-300">
              Overall completeness: {formatNumber(dataQuality?.completeness_pct)}%
            </p>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Customer: {formatNumber(dataQuality?.customer_completeness_pct)}% · Product:{" "}
              {formatNumber(dataQuality?.product_completeness_pct)}%
            </p>
          </div>
          <div className="card p-4">
            <h3 className="mb-2 text-sm font-semibold">Available analytics</h3>
            {(dataQuality?.available_analytics ?? []).length ? (
              <ul className="space-y-1 text-xs text-slate-700 dark:text-slate-300">
                {dataQuality.available_analytics.map((item: any) => (
                  <li key={item.name}>
                    {item.name}: {item.available ? "Available" : "Unavailable"} ({item.requires})
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-slate-500 dark:text-slate-400">No data quality information.</p>
            )}
          </div>
          <div className="card p-4">
            <h3 className="mb-2 text-sm font-semibold">Issues and missing data</h3>
            <pre className="overflow-auto text-xs text-slate-600 dark:text-slate-300">
              {JSON.stringify(
                {
                  duplicates: dataQuality?.duplicates,
                  missing_relationships: dataQuality?.missing_relationships,
                  data_issues: dataQuality?.data_issues,
                  additional_data_needed: dataQuality?.additional_data_needed,
                },
                null,
                2
              )}
            </pre>
          </div>
        </section>
      )}
    </div>
  );
}
