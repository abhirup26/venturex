import { useEffect, useMemo, useState } from "react";
import { PageHeader } from "@/components/common/PageHeader";
import { errorMessage } from "@/services/api";
import { useFilters } from "@/context/filter-context";
import { toFilterParams } from "@/services/filters";
import {
  fetchSalesForecast,
  fetchChurn,
  fetchPurchase,
  fetchDemand,
  fetchModels,
  fetchPredictiveRecommendations,
} from "@/services/ml";

type Tab = "sales" | "churn" | "demand" | "purchase" | "models" | "recommendations";

const TABS: { id: Tab; label: string }[] = [
  { id: "sales", label: "Sales forecast" },
  { id: "churn", label: "Churn" },
  { id: "demand", label: "Product demand" },
  { id: "purchase", label: "Purchase probability" },
  { id: "models", label: "Model performance" },
  { id: "recommendations", label: "Recommendations" },
];

function formatNumber(value: unknown): string {
  if (value === null || value === undefined) return "—";
  const number = Number(value);
  if (Number.isNaN(number)) return String(value);
  return number.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

export function PredictiveIntelligencePage() {
  const { filters } = useFilters();
  const params = useMemo(() => toFilterParams(filters), [filters]);
  const [tab, setTab] = useState<Tab>("sales");
  const [horizon, setHorizon] = useState(7);
  const [loading, setLoading] = useState(true);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [refreshIndex, setRefreshIndex] = useState(0);

  const [sales, setSales] = useState<any>(null);
  const [churn, setChurn] = useState<any>(null);
  const [demand, setDemand] = useState<any>(null);
  const [purchase, setPurchase] = useState<any>(null);
  const [models, setModels] = useState<any>(null);
  const [recommendations, setRecommendations] = useState<any>(null);

  useEffect(() => {
    setLoading(true);
    setErrors({});
    const run = async () => {
      // Run the calls one after another. On a small server (free plan: 0.1 CPU,
      // 512 MB) six parallel ML calls at once can exhaust memory and restart
      // the service. Sequential calls also reuse the models trained by the
      // first request.
      const requests: Array<() => Promise<unknown>> = [
        () => fetchSalesForecast({ ...params, horizon }),
        () => fetchChurn({ ...params, limit: 25 }),
        () => fetchDemand({ ...params, horizon }),
        () => fetchPurchase({ ...params, limit: 25 }),
        () => fetchModels(),
        () => fetchPredictiveRecommendations(),
      ];
      const results: PromiseSettledResult<any>[] = [];
      for (const request of requests) {
        try {
          results.push({ status: "fulfilled", value: await request() });
        } catch (reason) {
          results.push({ status: "rejected", reason });
        }
      }
      const keys = ["sales", "churn", "demand", "purchase", "models", "recommendations"] as const;
      const errs: Record<string, string> = {};
      results.forEach((result, i) => {
        if (result.status === "rejected") errs[keys[i]] = errorMessage(result.reason);
      });
      setSales(results[0].status === "fulfilled" ? results[0].value : null);
      setChurn(results[1].status === "fulfilled" ? results[1].value : null);
      setDemand(results[2].status === "fulfilled" ? results[2].value : null);
      setPurchase(results[3].status === "fulfilled" ? results[3].value : null);
      setModels(results[4].status === "fulfilled" ? results[4].value : null);
      setRecommendations(results[5].status === "fulfilled" ? results[5].value : null);
      setErrors(errs);
      setLoading(false);
    };
    void run();
  }, [params, horizon, refreshIndex]);

  const refresh = () => setRefreshIndex((i) => i + 1);
  const errorCount = Object.values(errors).filter(Boolean).length;

  return (
    <div className="space-y-4">
      <PageHeader
        title="Predictive Intelligence"
        description="Machine learning forecasts and predictions from the VentureX database. Models are trained on historical data; predictions are estimates, not guarantees."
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
        <select value={horizon} onChange={(e) => setHorizon(Number(e.target.value))} className="rounded border border-line dark:border-white/10 px-2 py-1 text-xs">
          <option value={7}>7 days</option>
          <option value={30}>30 days</option>
          <option value={90}>90 days</option>
        </select>
      </div>

      {tab === "sales" && (
        <section className="space-y-4">
          <div className="card p-4">
            <h3 className="mb-2 text-sm font-semibold">Sales forecast ({sales?.model})</h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">MAE: {formatNumber(sales?.metrics?.mae)} · RMSE: {formatNumber(sales?.metrics?.rmse)} · MAPE: {formatNumber(sales?.metrics?.mape)}%</p>
            <p className="text-xs text-slate-500 dark:text-slate-400">Model: {sales?.model ?? "—"} · Version: {sales?.model_version ?? "—"} · Trained: {sales?.trained_at ?? "—"} · Predicted: {sales?.prediction_date ?? "—"} · Output: {sales?.output_type ?? "—"}</p>
            {Array.isArray(sales?.data_limitations) && sales.data_limitations.length > 0 && (
              <p className="text-xs text-amber-700">Limitations: {sales.data_limitations.join("; ")}</p>
            )}
            <table className="mt-2 w-full text-xs">
              <thead>
                <tr className="text-left text-slate-500 dark:text-slate-400"><th className="py-1">Date</th><th className="py-1">Predicted revenue</th><th className="py-1">Lower</th><th className="py-1">Upper</th></tr>
              </thead>
              <tbody>
                {(sales?.forecasts ?? []).map((f: any) => (
                  <tr key={f.date} className="border-t border-slate-100">
                    <td className="py-1">{f.date}</td>
                    <td className="py-1">{formatNumber(f.predicted_revenue)}</td>
                    <td className="py-1">{formatNumber(f.lower_bound)}</td>
                    <td className="py-1">{formatNumber(f.upper_bound)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="card p-4">
            <h3 className="mb-2 text-sm font-semibold">Actual vs predicted (recent)</h3>
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-500 dark:text-slate-400"><th className="py-1">Date</th><th className="py-1">Actual</th><th className="py-1">Predicted</th></tr>
              </thead>
              <tbody>
                {(sales?.actual_vs_predicted ?? []).map((r: any) => (
                  <tr key={r.date} className="border-t border-slate-100">
                    <td className="py-1">{r.date}</td>
                    <td className="py-1">{formatNumber(r.actual)}</td>
                    <td className="py-1">{formatNumber(r.predicted)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === "churn" && (
        <section className="space-y-4">
          <div className="card p-4">
            <h3 className="mb-2 text-sm font-semibold">Churn risk (next {churn?.horizon_days} days)</h3>
            <p className="mb-2 text-xs text-slate-500 dark:text-slate-400">Model: {churn?.model ?? "—"} · Version: {churn?.model_version ?? "—"} · Output: {churn?.output_type ?? "—"} · Predicted: {churn?.prediction_date ?? "—"}</p>
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-500 dark:text-slate-400"><th className="py-1">Customer</th><th className="py-1">Churn probability</th><th className="py-1">Risk</th><th className="py-1">Recency</th><th className="py-1">Orders</th></tr>
              </thead>
              <tbody>
                {(churn?.predictions ?? []).map((p: any) => (
                  <tr key={p.customer_id} className="border-t border-slate-100">
                    <td className="py-1">{p.name ?? p.customer_id}</td>
                    <td className="py-1">{formatNumber(p.churn_probability)}</td>
                    <td className="py-1">{p.risk_category}</td>
                    <td className="py-1">{formatNumber(p.recency_days)}</td>
                    <td className="py-1">{formatNumber(p.frequency)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {churn?.feature_importance && (
              <div className="mt-2 text-xs text-slate-600 dark:text-slate-300">
                Top features: {Object.entries(churn.feature_importance).sort((a: any, b: any) => Math.abs(b[1]) - Math.abs(a[1])).slice(0, 5).map(([k, v]) => `${k}: ${formatNumber(v)}`).join(", ")}
              </div>
            )}
          </div>
        </section>
      )}

      {tab === "demand" && (
        <section className="space-y-4">
          <div className="card p-4">
            <h3 className="mb-2 text-sm font-semibold">Product demand forecast (next {demand?.horizon_days} days)</h3>
            {demand?.note && <p className="mb-2 text-xs text-amber-700">{demand.note}</p>}
            <p className="mb-2 text-xs text-slate-500 dark:text-slate-400">Model: {demand?.model ?? "—"} · Version: {demand?.model_version ?? "—"} · Output: {demand?.output_type ?? "—"} · Predicted: {demand?.prediction_date ?? "—"}</p>
            {Array.isArray(demand?.data_limitations) && demand.data_limitations.length > 0 && (
              <p className="mb-2 text-xs text-amber-700">Limitations: {demand.data_limitations.join("; ")}</p>
            )}
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-500 dark:text-slate-400"><th className="py-1">Product</th><th className="py-1">Category</th><th className="py-1">Total predicted</th></tr>
              </thead>
              <tbody>
                {(demand?.predictions ?? []).slice(0, 20).map((p: any) => (
                  <tr key={p.product_id} className="border-t border-slate-100">
                    <td className="py-1">{p.name}</td>
                    <td className="py-1">{p.category}</td>
                    <td className="py-1">{formatNumber(p.total_predicted)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === "purchase" && (
        <section className="space-y-4">
          <div className="card p-4">
            <h3 className="mb-2 text-sm font-semibold">Purchase probability (next {purchase?.horizon_days} days)</h3>
            <p className="mb-2 text-xs text-slate-500 dark:text-slate-400">Model: {purchase?.model ?? "—"} · Version: {purchase?.model_version ?? "—"} · Output: {purchase?.output_type ?? "—"} · Predicted: {purchase?.prediction_date ?? "—"}</p>
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-500 dark:text-slate-400"><th className="py-1">Customer</th><th className="py-1">Probability</th><th className="py-1">Recency</th><th className="py-1">Orders</th></tr>
              </thead>
              <tbody>
                {(purchase?.predictions ?? []).map((p: any) => (
                  <tr key={p.customer_id} className="border-t border-slate-100">
                    <td className="py-1">{p.name ?? p.customer_id}</td>
                    <td className="py-1">{formatNumber(p.purchase_probability)}</td>
                    <td className="py-1">{formatNumber(p.recency_days)}</td>
                    <td className="py-1">{formatNumber(p.frequency)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === "models" && (
        <section className="space-y-4">
          {models && Object.entries(models).map(([name, info]: [string, any]) => (
            <div key={name} className="card p-4">
              <h3 className="mb-2 text-sm font-semibold">{name}</h3>
              <p className="text-xs text-slate-600 dark:text-slate-300">Status: {info?.metadata?.status ?? "unknown"} · Algorithm: {info?.metadata?.algorithm ?? "—"} · Version: {info?.metadata?.version ?? "—"} · Trained: {info?.metadata?.trained_at ?? "—"} · Rows: {formatNumber(info?.metadata?.row_count)}</p>
            {info?.metadata?.quality_reason && <p className="mt-1 text-xs text-amber-700">Reason: {info.metadata.quality_reason}</p>}
              {info?.metadata?.best_metrics && (
                <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
                  {Object.entries(info.metadata.best_metrics).map(([k, v]) => `${k}: ${formatNumber(v)}`).join(" · ")}
                </p>
              )}
            </div>
          ))}
        </section>
      )}

      {tab === "recommendations" && (
        <section className="space-y-3">
          {(recommendations?.recommendations ?? []).length ? (
            recommendations.recommendations.map((r: any, i: number) => (
              <div key={i} className="card p-4">
                <div className="flex items-start justify-between gap-3">
                  <h3 className="text-sm font-semibold">{r.issue}</h3>
                  <span className="chip">{r.priority}</span>
                </div>
                <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">Prediction: {r.prediction}</p>
                <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">Action: {r.action}</p>
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">Expected impact: {r.expected_impact}</p>
              </div>
            ))
          ) : (
            <div className="card p-4 text-sm text-slate-500 dark:text-slate-400">No predictive recommendations generated.</div>
          )}
        </section>
      )}
    </div>
  );
}
