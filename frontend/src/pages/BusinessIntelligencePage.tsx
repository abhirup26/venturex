import { useEffect, useMemo, useRef, useState } from "react";



import { PageHeader } from "@/components/common/PageHeader";
import { errorMessage } from "@/services/api";
import { useFilters } from "@/context/filter-context";
import { toFilterParams } from "@/services/filters";
import {
  fetchInsights,
  fetchProfitability,
  fetchClv,
  fetchMarketingRoi,
  fetchComparisons,
  fetchAlerts,
  fetchExecutiveSummary,
} from "@/services/businessIntelligence";

type Tab = "overview" | "insights" | "profitability" | "clv" | "marketing" | "comparisons" | "alerts";

const TABS: { id: Tab; label: string }[] = [
  { id: "overview", label: "Executive summary" },
  { id: "insights", label: "Insights" },
  { id: "profitability", label: "Profitability" },
  { id: "clv", label: "CLV" },
  { id: "marketing", label: "Marketing ROI" },
  { id: "comparisons", label: "Comparisons" },
  { id: "alerts", label: "Alerts" },
];

function formatNumber(value: unknown): string {
  if (value === null || value === undefined) return "—";
  const number = Number(value);
  if (Number.isNaN(number)) return String(value);
  return number.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

export function BusinessIntelligencePage() {
  const { filters } = useFilters();
  const params = useMemo(() => toFilterParams(filters), [filters]);
  const [tab, setTab] = useState<Tab>("overview");
  const [loading, setLoading] = useState(true);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [refreshIndex, setRefreshIndex] = useState(0);
  const requestId = useRef(0);

  const [executive, setExecutive] = useState<any>(null);
  const [insights, setInsights] = useState<any>(null);
  const [profitability, setProfitability] = useState<any>(null);
  const [clv, setClv] = useState<any>(null);
  const [marketing, setMarketing] = useState<any>(null);
  const [comparisons, setComparisons] = useState<any>(null);
  const [alerts, setAlerts] = useState<any>(null);

  useEffect(() => {
    const controller = new AbortController();
    const current = ++requestId.current;
    setLoading(true);
    setErrors({});
    setExecutive(null);
    setInsights(null);
    setProfitability(null);
    setClv(null);
    setMarketing(null);
    setComparisons(null);
    setAlerts(null);

    const run = async () => {
      const results = await Promise.allSettled([
        fetchExecutiveSummary(params, controller.signal),
        fetchInsights(params, controller.signal),
        fetchProfitability(params, controller.signal),
        fetchClv(params, controller.signal),
        fetchMarketingRoi(params, controller.signal),
        fetchComparisons(params, controller.signal),
        fetchAlerts(params, controller.signal),
      ]);
      if (current !== requestId.current || controller.signal.aborted) return;
      const keys = ["executive", "insights", "profitability", "clv", "marketing", "comparisons", "alerts"] as const;
      const errs: Record<string, string> = {};
      results.forEach((result, i) => {
        if (result.status === "rejected") errs[keys[i]] = errorMessage(result.reason);
      });
      setExecutive(results[0].status === "fulfilled" ? results[0].value : null);
      setInsights(results[1].status === "fulfilled" ? results[1].value : null);
      setProfitability(results[2].status === "fulfilled" ? results[2].value : null);
      setClv(results[3].status === "fulfilled" ? results[3].value : null);
      setMarketing(results[4].status === "fulfilled" ? results[4].value : null);
      setComparisons(results[5].status === "fulfilled" ? results[5].value : null);
      setAlerts(results[6].status === "fulfilled" ? results[6].value : null);
      setErrors(errs);
      setLoading(false);
    };
    void run();
    return () => controller.abort();
  }, [params, refreshIndex]);

  const refresh = () => setRefreshIndex((i) => i + 1);
  const errorCount = Object.values(errors).filter(Boolean).length;

  return (
    <div className="space-y-4">
      <PageHeader
        title="Business Intelligence"
        description="Automated insights, profitability intelligence, customer lifetime value, marketing ROI, performance comparisons, alerts and an executive summary. All figures come from the VentureX database for the selected filters."
        period={executive?.period ?? null}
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

      {tab === "overview" && (
        <section className="space-y-4">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
            {[
              ["Revenue", executive?.overall_performance?.revenue],
              ["Revenue change %", executive?.overall_performance?.revenue_change_pct],
              ["Orders", executive?.overall_performance?.orders],
              ["Customers", executive?.overall_performance?.customers],
              ["Gross profit", executive?.revenue_profit_highlights?.gross_profit],
              ["Gross margin %", executive?.revenue_profit_highlights?.gross_margin_pct],
              ["Net profit", executive?.revenue_profit_highlights?.net_profit],
              ["At-risk customers", executive?.customer_performance?.at_risk_customers],
            ].map(([label, value]) => (
              <div key={String(label)} className="card p-4">
                <p className="text-xs text-slate-500 dark:text-slate-400">{label}</p>
                <p className="mt-1 text-lg font-semibold text-slate-900">{formatNumber(value)}</p>
              </div>
            ))}
          </div>
          <div className="card p-4">
            <h3 className="mb-2 text-sm font-semibold">Risks</h3>
            {(executive?.risks ?? []).length ? (
              <ul className="list-disc pl-5 text-sm text-slate-700 dark:text-slate-300">
                {executive.risks.map((risk: string, i: number) => (
                  <li key={i}>{risk}</li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-slate-500 dark:text-slate-400">No major risks detected for this window.</p>
            )}
          </div>
          <div className="card p-4">
            <h3 className="mb-2 text-sm font-semibold">Recommended actions</h3>
            {(executive?.recommended_actions ?? []).length ? (
              <ul className="list-disc pl-5 text-sm text-slate-700 dark:text-slate-300">
                {executive.recommended_actions.map((action: string, i: number) => (
                  <li key={i}>{action}</li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-slate-500 dark:text-slate-400">No actions suggested.</p>
            )}
          </div>
        </section>
      )}

      {tab === "insights" && (
        <section className="space-y-3">
          {(insights?.insights ?? []).length ? (
            insights.insights.map((insight: any) => (
              <div key={insight.id} className="card p-4">
                <div className="flex items-start justify-between gap-3">
                  <h3 className="text-sm font-semibold text-slate-900">{insight.title}</h3>
                  <span className="chip">{insight.severity}</span>
                </div>
                <p className="mt-1 text-sm text-slate-700 dark:text-slate-300">{insight.what_happened}</p>
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                  Metric: {insight.metric} · Change: {formatNumber(insight.change)} ({formatNumber(insight.change_pct)}%)
                </p>
                {insight.likely_reason && (
                  <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">Likely reason (association): {insight.likely_reason}</p>
                )}
                <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">Suggested action: {insight.suggested_action}</p>
              </div>
            ))
          ) : (
            <div className="card p-4 text-sm text-slate-500 dark:text-slate-400">No insights generated for this window.</div>
          )}
        </section>
      )}

      {tab === "profitability" && (
        <section className="space-y-4">
          <div className="card p-4">
            <h3 className="mb-2 text-sm font-semibold">Company profitability</h3>
            <div className="grid grid-cols-2 gap-2 text-sm md:grid-cols-4">
              {[
                ["Revenue", profitability?.company?.revenue],
                ["Gross profit", profitability?.company?.gross_profit],
                ["Gross margin %", profitability?.company?.gross_margin_pct],
                ["Net profit", profitability?.company?.net_profit],
              ].map(([label, value]) => (
                <div key={String(label)}>
                  <p className="text-xs text-slate-500 dark:text-slate-400">{label}</p>
                  <p className="font-semibold">{formatNumber(value)}</p>
                </div>
              ))}
            </div>
            <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
              Expense status: {profitability?.company?.expense_data_status ?? "—"}
            </p>
          </div>

          <div className="card p-4">
            <h3 className="mb-2 text-sm font-semibold">Low-margin products</h3>
            {(profitability?.low_margin_products ?? []).length ? (
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-slate-500 dark:text-slate-400">
                    <th className="py-1">Product</th>
                    <th className="py-1">Revenue</th>
                    <th className="py-1">Gross profit</th>
                    <th className="py-1">Margin %</th>
                  </tr>
                </thead>
                <tbody>
                  {profitability.low_margin_products.map((p: any) => (
                    <tr key={p.product_id} className="border-t border-slate-100">
                      <td className="py-1">{p.name ?? p.product_id}</td>
                      <td className="py-1">{formatNumber(p.revenue)}</td>
                      <td className="py-1">{formatNumber(p.gross_profit)}</td>
                      <td className="py-1">{formatNumber(p.gross_margin_pct)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="text-sm text-slate-500 dark:text-slate-400">No low-margin products identified.</p>
            )}
          </div>

          <div className="card p-4">
            <h3 className="mb-2 text-sm font-semibold">Loss-making products</h3>
            {(profitability?.loss_making_products ?? []).length ? (
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-slate-500 dark:text-slate-400">
                    <th className="py-1">Product</th>
                    <th className="py-1">Revenue</th>
                    <th className="py-1">Gross profit</th>
                  </tr>
                </thead>
                <tbody>
                  {profitability.loss_making_products.map((p: any) => (
                    <tr key={p.product_id} className="border-t border-slate-100">
                      <td className="py-1">{p.name ?? p.product_id}</td>
                      <td className="py-1">{formatNumber(p.revenue)}</td>
                      <td className="py-1">{formatNumber(p.gross_profit)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="text-sm text-slate-500 dark:text-slate-400">No loss-making products identified.</p>
            )}
          </div>

          <div className="card p-4">
            <h3 className="mb-2 text-sm font-semibold">Category profitability</h3>
            {(profitability?.categories ?? []).length ? (
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-slate-500 dark:text-slate-400">
                    <th className="py-1">Category</th>
                    <th className="py-1">Revenue</th>
                    <th className="py-1">Gross profit</th>
                    <th className="py-1">Margin %</th>
                  </tr>
                </thead>
                <tbody>
                  {profitability.categories.map((c: any) => (
                    <tr key={c.category} className="border-t border-slate-100">
                      <td className="py-1">{c.category}</td>
                      <td className="py-1">{formatNumber(c.revenue)}</td>
                      <td className="py-1">{formatNumber(c.gross_profit)}</td>
                      <td className="py-1">{formatNumber(c.gross_margin_pct)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="text-sm text-slate-500 dark:text-slate-400">No category data.</p>
            )}
          </div>
        </section>
      )}

      {tab === "clv" && (
        <section className="space-y-4">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            {[
              ["Average historical CLV", clv?.average_historical_clv],
              ["Median historical CLV", clv?.median_historical_clv],
              ["Predictive 12-month estimate", clv?.predictive?.average_12_month_estimate],
              ["Customers with orders", clv?.customers_with_orders],
              ["Repeat customer share %", clv?.repeat_customer_share_pct],
              ["Total historical value", clv?.total_historical_value],
            ].map(([label, value]) => (
              <div key={String(label)} className="card p-4">
                <p className="text-xs text-slate-500 dark:text-slate-400">{label}</p>
                <p className="mt-1 text-lg font-semibold">{formatNumber(value)}</p>
              </div>
            ))}
          </div>
          <div className="card p-4">
            <h3 className="mb-2 text-sm font-semibold">Top customers by historical CLV</h3>
            {(clv?.top_customers ?? clv?.top ?? []).length ? (
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-slate-500 dark:text-slate-400">
                    <th className="py-1">Customer</th>
                    <th className="py-1">City</th>
                    <th className="py-1">Orders</th>
                    <th className="py-1">Historical CLV</th>
                    <th className="py-1">Avg order value</th>
                  </tr>
                </thead>
                <tbody>
                  {(clv?.top_customers ?? clv?.top ?? []).map((c: any) => (
                    <tr key={c.customer_id} className="border-t border-slate-100">
                      <td className="py-1">{c.name ?? c.customer_id}</td>
                      <td className="py-1">{c.city ?? "—"}</td>
                      <td className="py-1">{formatNumber(c.lifetime_orders)}</td>
                      <td className="py-1">{formatNumber(c.historical_clv)}</td>
                      <td className="py-1">{formatNumber(c.avg_order_value)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="text-sm text-slate-500 dark:text-slate-400">No CLV data.</p>
            )}
          </div>
          <div className="card p-4 text-xs text-slate-600 dark:text-slate-300">
            <p className="font-semibold">Methodology</p>
            <p>{clv?.methodology?.historical_clv ?? "Historical CLV is observed revenue per customer."}</p>
            <p>{clv?.methodology?.predictive_12_month_estimate ?? ""}</p>
            <p>Limitations: {(clv?.methodology?.limitations ?? []).join(" ")}</p>
          </div>
        </section>
      )}

      {tab === "marketing" && (
        <section className="space-y-4">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            {[
              ["Campaign revenue (attributed)", marketing?.summary?.kpis?.campaign_revenue],
              ["Campaign ROI %", marketing?.summary?.kpis?.campaign_roi_pct],
              ["Programme ROI %", marketing?.roi?.programme?.roi_pct],
              ["Total discount expenditure", marketing?.summary?.kpis?.total_discount_expenditure],
              ["Total campaigns", marketing?.summary?.kpis?.total_campaigns],
              ["Customer acquisition cost", marketing?.customer_acquisition_cost?.value],
            ].map(([label, value]) => (
              <div key={String(label)} className="card p-4">
                <p className="text-xs text-slate-500 dark:text-slate-400">{label}</p>
                <p className="mt-1 text-lg font-semibold">{formatNumber(value)}</p>
                {label === "Customer acquisition cost" && (
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                    {marketing?.customer_acquisition_cost?.reason}
                  </p>
                )}
              </div>
            ))}
          </div>
          <div className="card p-4">
            <h3 className="mb-2 text-sm font-semibold">Campaign performance</h3>
            {(marketing?.roi?.per_campaign ?? []).length ? (
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-slate-500 dark:text-slate-400">
                    <th className="py-1">Campaign</th>
                    <th className="py-1">Spend</th>
                    <th className="py-1">Attributed revenue</th>
                    <th className="py-1">ROI %</th>
                  </tr>
                </thead>
                <tbody>
                  {marketing.roi.per_campaign.map((c: any) => (
                    <tr key={c.campaign_id ?? c.name} className="border-t border-slate-100">
                      <td className="py-1">{c.name ?? c.campaign_id}</td>
                      <td className="py-1">{formatNumber(c.spend ?? c.cost)}</td>
                      <td className="py-1">{formatNumber(c.attributed_revenue ?? c.revenue)}</td>
                      <td className="py-1">{formatNumber(c.roi_pct)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="text-sm text-slate-500 dark:text-slate-400">No campaign data.</p>
            )}
          </div>
        </section>
      )}

      {tab === "comparisons" && (
        <section className="space-y-4">
          {["month_comparison", "quarter_comparison", "year_comparison"].map((key) => {
            const data = comparisons?.[key];
            if (!data) return null;
            return (
              <div key={key} className="card p-4">
                <h3 className="mb-2 text-sm font-semibold">
                  {key.replace("_", " ")}: {data.current_period?.start} vs {data.previous_period?.start}
                </h3>
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-left text-slate-500 dark:text-slate-400">
                      <th className="py-1">Metric</th>
                      <th className="py-1">Current</th>
                      <th className="py-1">Previous</th>
                      <th className="py-1">Change</th>
                      <th className="py-1">%</th>
                      <th className="py-1">Trend</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(data.metrics ?? {}).map(([metric, block]: [string, any]) => (
                      <tr key={metric} className="border-t border-slate-100">
                        <td className="py-1">{metric}</td>
                        <td className="py-1">{formatNumber(block.current)}</td>
                        <td className="py-1">{formatNumber(block.previous)}</td>
                        <td className="py-1">{formatNumber(block.absolute_change)}</td>
                        <td className="py-1">{formatNumber(block.percentage_change)}</td>
                        <td className="py-1">{block.trend}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          })}

          {comparisons?.top_city_comparison && (
            <div className="card p-4">
              <h3 className="mb-2 text-sm font-semibold">City comparison (top two)</h3>
              <p className="text-xs text-slate-600 dark:text-slate-300">
                {comparisons.top_city_comparison.left?.name} vs {comparisons.top_city_comparison.right?.name}
              </p>
            </div>
          )}
          {comparisons?.top_category_comparison && (
            <div className="card p-4">
              <h3 className="mb-2 text-sm font-semibold">Category comparison (top two)</h3>
              <p className="text-xs text-slate-600 dark:text-slate-300">
                {comparisons.top_category_comparison.left?.name} vs {comparisons.top_category_comparison.right?.name}
              </p>
            </div>
          )}
        </section>
      )}

      {tab === "alerts" && (
        <section className="space-y-3">
          {(alerts?.alerts ?? []).length ? (
            alerts.alerts.map((alert: any) => (
              <div key={alert.id} className="card p-4">
                <div className="flex items-start justify-between gap-3">
                  <h3 className="text-sm font-semibold">{alert.type}</h3>
                  <span className="chip">{alert.severity}</span>
                </div>
                <p className="mt-1 text-sm text-slate-700 dark:text-slate-300">
                  {alert.affected_entity}: {formatNumber(alert.current_value)} (baseline {formatNumber(alert.baseline_value)})
                </p>
                <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">Threshold: {alert.threshold} · Change: {formatNumber(alert.change_pct)}%</p>
                <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">Suggested action: {alert.suggested_action}</p>
              </div>
            ))
          ) : (
            <div className="card p-4 text-sm text-slate-500 dark:text-slate-400">No alerts generated for this window.</div>
          )}
        </section>
      )}
    </div>
  );
}
