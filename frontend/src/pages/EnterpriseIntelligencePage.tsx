import { useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { PageHeader } from "@/components/common/PageHeader";
import { EmptyPanel } from "@/components/common/States";
import { useFilters } from "@/context/filter-context";
import { errorMessage } from "@/services/api";
import { toFilterParams } from "@/services/filters";
import {
  downloadEnterpriseComparisonCsv,
  fetchCommandCenter,
  fetchEnterpriseAlertConfig,
  fetchEnterpriseAlerts,
  fetchEnterpriseComparisons,
  fetchEnterpriseDecisions,
  fetchEnterpriseForecasts,
  runEnterpriseSimulation,
  saveEnterpriseAlertConfig,
} from "@/services/enterprise";
import { downloadReportFile, generateReport } from "@/services/reports";
import { useAuth } from "@/context/auth-context";

type Tab = "command" | "decisions" | "forecasts" | "alerts" | "simulator" | "comparisons" | "report";

const TABS: { id: Tab; label: string }[] = [
  { id: "command", label: "Command center" },
  { id: "decisions", label: "AI decisions" },
  { id: "forecasts", label: "Forecasts" },
  { id: "alerts", label: "Alerts" },
  { id: "simulator", label: "What-if simulator" },
  { id: "comparisons", label: "Comparisons" },
  { id: "report", label: "Executive report" },
];

function formatNumber(value: unknown): string {
  if (value === null || value === undefined) return "—";
  const number = Number(value);
  if (Number.isNaN(number)) return String(value);
  return number.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

function formatPercent(value: unknown): string {
  if (value === null || value === undefined) return "—";
  const number = Number(value);
  if (Number.isNaN(number)) return String(value);
  return `${number.toFixed(2)}%`;
}

function formatData(value: unknown): string {
  if (value === null || value === undefined) return "Not available";
  if (typeof value === "string") return value;
  return JSON.stringify(value);
}

function metricLabel(value: string): string {
  return value.replaceAll("_", " ");
}

function EntityComparisonView({ comparison }: { comparison: any }) {
  const metrics = comparison?.metrics;
  const metricKeys = metrics
    ? Object.keys(metrics).filter((key) => metrics[key] && typeof metrics[key] === "object" && "left" in metrics[key])
    : [];
  if (!comparison?.left || !comparison?.right || metricKeys.length === 0) {
    return <EmptyPanel message="No comparable data is available for this selection." />;
  }
  const chartMetric = metricKeys[0];
  const chartData = [
    { name: comparison.left?.name ?? "Left", value: Number(metrics[chartMetric]?.left ?? 0) },
    { name: comparison.right?.name ?? "Right", value: Number(metrics[chartMetric]?.right ?? 0) },
  ];
  return (
    <>
      <div style={{ height: 220 }} className="mb-3">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="name" tick={{ fontSize: 10 }} />
            <YAxis tick={{ fontSize: 10 }} />
            <Tooltip />
            <Bar dataKey="value" name={metricLabel(chartMetric)} fill="#2563eb" />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <p className="mb-2 text-slate-500 dark:text-slate-400">
        {comparison.left?.name} vs {comparison.right?.name} · {metricLabel(chartMetric)}
      </p>
      <div className="overflow-x-auto">
        <table className="w-full">
          <thead><tr className="text-left text-slate-500 dark:text-slate-400"><th>Metric</th><th>Left</th><th>Right</th><th>Change</th><th>Change %</th><th>Trend</th></tr></thead>
          <tbody>
            {metricKeys.map((metric) => {
              const block = metrics[metric];
              return (
                <tr key={metric} className="border-t border-slate-100">
                  <td>{metricLabel(metric)}</td><td>{formatNumber(block.left)}</td><td>{formatNumber(block.right)}</td>
                  <td>{formatNumber(block.absolute_change)}</td><td>{formatPercent(block.percentage_change)}</td><td>{block.trend ?? "—"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </>
  );
}

function PeriodComparisonBlock({ label, block }: { label: string; block: any }) {
  const metrics = block?.metrics;
  const metricKeys = metrics
    ? Object.keys(metrics).filter((key) => metrics[key] && typeof metrics[key] === "object" && "current" in metrics[key])
    : [];
  if (metricKeys.length === 0) return null;
  const chartMetric = metricKeys.find((key) => key === "revenue") ?? metricKeys[0];
  const chartData = [
    {
      metric: metricLabel(chartMetric),
      current: Number(metrics[chartMetric]?.current ?? 0),
      previous: Number(metrics[chartMetric]?.previous ?? 0),
    },
  ];
  return (
    <div className="card p-4 text-xs">
      <h3 className="mb-1 text-sm font-semibold">{label} comparison</h3>
      <p className="mb-2 text-slate-500 dark:text-slate-400">
        Current: {block.current_period?.start ?? "—"} to {block.current_period?.end ?? "—"} · Previous: {block.previous_period?.start ?? "—"} to {block.previous_period?.end ?? "—"}
      </p>
      <div style={{ height: 200 }} className="mb-3">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="metric" tick={{ fontSize: 10 }} />
            <YAxis tick={{ fontSize: 10 }} />
            <Tooltip />
            <Legend />
            <Bar dataKey="current" name="Current period" fill="#2563eb" />
            <Bar dataKey="previous" name="Previous period" fill="#94a3b8" />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full">
          <thead><tr className="text-left text-slate-500 dark:text-slate-400"><th>Metric</th><th>Current</th><th>Previous</th><th>Change</th><th>Change %</th><th>Trend</th></tr></thead>
          <tbody>
            {metricKeys.map((metric) => {
              const values = metrics[metric];
              return (
                <tr key={metric} className="border-t border-slate-100">
                  <td>{metricLabel(metric)}</td><td>{formatNumber(values.current)}</td><td>{formatNumber(values.previous)}</td>
                  <td>{formatNumber(values.absolute_change)}</td><td>{formatPercent(values.percentage_change)}</td><td>{values.trend ?? "—"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default function EnterpriseIntelligencePage() {
  useAuth();
  const { filters } = useFilters();
  const params = useMemo(() => toFilterParams(filters), [filters]);
  const [tab, setTab] = useState<Tab>("command");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [refreshIndex, setRefreshIndex] = useState(0);

  const [command, setCommand] = useState<any>(null);
  const [decisions, setDecisions] = useState<any>(null);
  const [forecasts, setForecasts] = useState<any>(null);
  const [alerts, setAlerts] = useState<any>(null);
  const [alertConfig, setAlertConfig] = useState<any>(null);
  const [alertSaved, setAlertSaved] = useState<string | null>(null);
  const [simulation, setSimulation] = useState<any>(null);
  const [comparison, setComparison] = useState<any>(null);

  const [horizon, setHorizon] = useState(30);
  const [comparisonKind, setComparisonKind] = useState("period");
  const [comparisonLeft, setComparisonLeft] = useState("");
  const [comparisonRight, setComparisonRight] = useState("");

  const [priceChange, setPriceChange] = useState(0);
  const [volumeChange, setVolumeChange] = useState(0);
  const [productCostChange, setProductCostChange] = useState(0);
  const [marketingChange, setMarketingChange] = useState(0);
  const [opexChange, setOpexChange] = useState(0);
  const [retentionChange, setRetentionChange] = useState(0);
  const [salesTargetChange, setSalesTargetChange] = useState(0);
  const [acquisitionChange, setAcquisitionChange] = useState(0);
  const [marketingOverride, setMarketingOverride] = useState("");
  const [opexOverride, setOpexOverride] = useState("");
  const [acquisitionOverride, setAcquisitionOverride] = useState("");

  const [reportFormat, setReportFormat] = useState<"pdf" | "csv">("pdf");
  const [reportLoading, setReportLoading] = useState(false);
  const [reportResult, setReportResult] = useState<any>(null);
  const [reportError, setReportError] = useState<string | null>(null);

  const refresh = () => setRefreshIndex((i) => i + 1);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    const run = async () => {
      try {
        if (tab === "command") {
          setCommand(await fetchCommandCenter(params, controller.signal));
        } else if (tab === "decisions") {
          setDecisions(await fetchEnterpriseDecisions(params, controller.signal));
        } else if (tab === "forecasts") {
          setForecasts(await fetchEnterpriseForecasts(horizon, controller.signal));
        } else if (tab === "alerts") {
          const [alertData, configData] = await Promise.all([
            fetchEnterpriseAlerts(params, controller.signal),
            fetchEnterpriseAlertConfig(controller.signal),
          ]);
          setAlerts(alertData);
          setAlertConfig(configData);
        } else if (tab === "simulator") {
          // Simulation is run with explicit button; keep last result.
        } else if (tab === "comparisons") {
          const query: Record<string, unknown> = { kind: comparisonKind };
          if (comparisonLeft) query.left = comparisonLeft;
          if (comparisonRight) query.right = comparisonRight;
          if (comparisonKind === "actual_vs_predicted") query.horizon_days = horizon;
          const result = await fetchEnterpriseComparisons({ ...params, ...query }, controller.signal);
          if (controller.signal.aborted) return;
          setComparison(result);
          const selection = result?.selection;
          if (selection && ["product", "campaign", "city"].includes(comparisonKind)) {
            const nextLeft = selection.left != null ? String(selection.left) : "";
            const nextRight = selection.right != null ? String(selection.right) : "";
            setComparisonLeft((current) => (current === nextLeft ? current : nextLeft));
            setComparisonRight((current) => (current === nextRight ? current : nextRight));
          }
        }
      } catch (err) {
        if (!controller.signal.aborted) setError(errorMessage(err));
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    };
    void run();
    return () => controller.abort();
  }, [tab, params, horizon, comparisonKind, comparisonLeft, comparisonRight, refreshIndex]);

  const runSimulation = async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await runEnterpriseSimulation(params, {
        price_change_pct: priceChange,
        volume_change_pct: volumeChange,
        product_cost_change_pct: productCostChange,
        marketing_spend_change_pct: marketingChange,
        operating_expense_change_pct: opexChange,
        retention_rate_change_pct: retentionChange,
        sales_target_change_pct: salesTargetChange,
        customer_acquisition_budget_change_pct: acquisitionChange,
        marketing_spend_override: marketingOverride === "" ? null : Number(marketingOverride),
        operating_expense_override: opexOverride === "" ? null : Number(opexOverride),
        customer_acquisition_budget_override: acquisitionOverride === "" ? null : Number(acquisitionOverride),
      });
      setSimulation(result);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const saveAlerts = async () => {
    if (!alertConfig) return;
    setLoading(true);
    setError(null);
    setAlertSaved(null);
    try {
      const thresholds = Object.fromEntries(
        Object.entries(alertConfig.thresholds ?? {}).map(([key, value]) => [
          key,
          value === "" || value === null || value === undefined ? "" : Number(value),
        ])
      );
      const result = await saveEnterpriseAlertConfig({
        thresholds,
        notifications: alertConfig.notifications,
      });
      if (!result?.saved || !result?.config) {
        throw new Error(result?.message ?? "Alert settings could not be saved.");
      }
      setAlertConfig(result.config);
      setAlertSaved("Alert settings saved.");
      setAlerts(await fetchEnterpriseAlerts(params));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const generateExecutiveReport = async () => {
    setReportLoading(true);
    setReportError(null);
    setReportResult(null);
    try {
      const body: Record<string, unknown> = { report_type: "executive", format: reportFormat, ...params };
      const result = await generateReport(body);
      if (!result?.data) throw new Error("Report generation returned no report data.");
      setReportResult(result.data);
    } catch (err) {
      setReportError(errorMessage(err));
    } finally {
      setReportLoading(false);
    }
  };

  const downloadComparison = async () => {
    setError(null);
    try {
      const query: Record<string, unknown> = { kind: comparisonKind };
      if (comparisonLeft) query.left = comparisonLeft;
      if (comparisonRight) query.right = comparisonRight;
      if (comparisonKind === "actual_vs_predicted") query.horizon_days = horizon;
      const blob = await downloadEnterpriseComparisonCsv({ ...params, ...query });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `venturex-comparison-${comparisonKind}.csv`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const updateThreshold = (key: string, value: string) => {
    setAlertConfig((current: any) => ({
      ...current,
      thresholds: { ...(current?.thresholds ?? {}), [key]: value },
    }));
  };

  const updateNotification = (key: string, value: any) => {
    setAlertConfig((current: any) => ({
      ...current,
      notifications: { ...(current?.notifications ?? {}), [key]: value },
    }));
  };

  const healthComponents = command?.health_score?.components ?? [];
  const healthChart = healthComponents
    .filter((c: any) => c.score !== null && c.score !== undefined)
    .map((c: any) => ({
      name: c.label,
      score: c.score,
    }));
  const forecastLimitations: string[] = Array.from(
    new Set([
      ...(forecasts?.sales_forecast?.data_limitations ?? []),
      ...(forecasts?.revenue_forecast?.data_limitations ?? []),
    ])
  );
  const dailyForecastRows = forecasts?.sales_forecast?.forecasts ?? [];

  const downloadExecutiveReport = async () => {
    if (!reportResult) return;
    setReportError(null);
    try {
      await downloadReportFile(reportResult.report_id, reportResult.filename);
    } catch (err) {
      setReportError(errorMessage(err));
    }
  };
  const backtestRows = (forecasts?.sales_forecast?.actual_vs_predicted ?? []).map((row: any) => ({
    date: String(row.date).slice(5),
    actual: row.actual,
    predicted: row.predicted,
  }));
  const actualVsPredicted = comparison?.comparison;
  const actualVsPredictedChart = (actualVsPredicted?.actual_vs_predicted ?? []).map((row: any) => ({
    date: String(row.date).slice(5),
    actual: row.actual,
    predicted: row.predicted,
  }));
  const predictedForwardRows = (actualVsPredicted?.forecast ?? []).slice(0, 12);

  return (
    <div className="space-y-4">
      <PageHeader
        title="Enterprise Intelligence"
        description="Executive command center, AI decisions, forecasts, alerts, simulation, comparisons and executive reports. Hidden or missing data is shown as unavailable, not estimated."
        period={null}
        loading={loading}
        errorCount={error ? 1 : 0}
        onRetry={refresh}
      />
      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">{error}</div>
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

      {tab === "command" && loading && !command && (
        <p className="text-sm text-slate-500 dark:text-slate-400">Loading command center…</p>
      )}
      {tab === "command" && !loading && !command && !error && (
        <EmptyPanel message="No command center data is available for the selected filters." />
      )}
      {tab === "command" && command && (
        <section className="space-y-4">
          <div className="grid gap-4 md:grid-cols-3">
            <div className="card p-4">
              <p className="text-xs uppercase text-slate-500 dark:text-slate-400">Business health score</p>
              <p className="mt-1 text-4xl font-bold">{formatNumber(command.health_score?.value)}</p>
              <p className="text-sm text-slate-600 dark:text-slate-300">{command.health_score?.label} · scale 0-100</p>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{command.health_score?.method}</p>
            </div>
            <div className="card p-4">
              <p className="text-xs uppercase text-slate-500 dark:text-slate-400">Revenue growth</p>
              <p className="mt-1 text-2xl font-bold">
                {formatPercent(command.revenue_growth_profitability?.revenue_growth_pct)}
              </p>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Basis: {command.revenue_growth_profitability?.comparison_basis ?? "—"}
              </p>
            </div>
            <div className="card p-4">
              <p className="text-xs uppercase text-slate-500 dark:text-slate-400">Gross margin</p>
              <p className="mt-1 text-2xl font-bold">
                {formatPercent(command.revenue_growth_profitability?.gross_margin_pct)}
              </p>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Gross profit: {formatNumber(command.revenue_growth_profitability?.gross_profit)}
              </p>
            </div>
          </div>

          <div className="card p-4">
            <h3 className="mb-2 text-sm font-semibold">Health score components</h3>
            {healthChart.length === 0 ? (
              <EmptyPanel message="No health score components are available." />
            ) : (
              <div style={{ height: 240 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={healthChart}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                    <YAxis domain={[0, 100]} />
                    <Tooltip />
                    <Bar dataKey="score" fill="#2563eb" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
            <ul className="mt-3 grid gap-2 text-xs sm:grid-cols-2">
              {healthComponents.map((c: any) => (
                <li key={c.key} className="rounded border border-line dark:border-white/10 p-2">
                  <span className="font-medium">{c.label}</span>:{" "}
                  {c.score === null || c.score === undefined ? "Unavailable" : formatNumber(c.score)}
                  <p className="text-slate-500 dark:text-slate-400">{c.note}</p>
                </li>
              ))}
            </ul>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <div className="card p-4">
              <h3 className="mb-2 text-sm font-semibold">Revenue and profitability</h3>
              <dl className="grid grid-cols-2 gap-2 text-xs">
                <dt className="text-slate-500 dark:text-slate-400">Revenue</dt><dd>{formatNumber(command.revenue_growth_profitability?.revenue)}</dd>
                <dt className="text-slate-500 dark:text-slate-400">Gross profit</dt><dd>{formatNumber(command.revenue_growth_profitability?.gross_profit)}</dd>
                <dt className="text-slate-500 dark:text-slate-400">Contribution profit</dt><dd>{formatNumber(command.revenue_growth_profitability?.contribution_profit)}</dd>
                <dt className="text-slate-500 dark:text-slate-400">Net profit</dt><dd>{formatNumber(command.revenue_growth_profitability?.net_profit)}</dd>
                <dt className="text-slate-500 dark:text-slate-400">Expense data</dt><dd>{command.revenue_growth_profitability?.expense_data_status ?? "—"}</dd>
              </dl>
            </div>
            <div className="card p-4">
              <h3 className="mb-2 text-sm font-semibold">Customers</h3>
              <dl className="grid grid-cols-2 gap-2 text-xs">
                <dt className="text-slate-500 dark:text-slate-400">New customers</dt><dd>{formatNumber(command.customer_acquisition_retention?.new_customers)}</dd>
                <dt className="text-slate-500 dark:text-slate-400">Active customers</dt><dd>{formatNumber(command.customer_acquisition_retention?.active_customers)}</dd>
                <dt className="text-slate-500 dark:text-slate-400">Retention rate</dt><dd>{formatPercent(command.customer_acquisition_retention?.retention_rate_pct)}</dd>
                <dt className="text-slate-500 dark:text-slate-400">Repeat purchase rate</dt><dd>{formatPercent(command.customer_acquisition_retention?.repeat_purchase_rate_pct)}</dd>
                <dt className="text-slate-500 dark:text-slate-400">At-risk customers</dt><dd>{formatNumber(command.customer_acquisition_retention?.at_risk_customers)}</dd>
              </dl>
            </div>
            <div className="card p-4">
              <h3 className="mb-2 text-sm font-semibold">Sales performance</h3>
              <dl className="grid grid-cols-2 gap-2 text-xs">
                <dt className="text-slate-500 dark:text-slate-400">Orders</dt><dd>{formatNumber(command.sales_performance?.orders)}</dd>
                <dt className="text-slate-500 dark:text-slate-400">Order growth</dt><dd>{formatPercent(command.sales_performance?.orders_growth_pct)}</dd>
                <dt className="text-slate-500 dark:text-slate-400">Avg order value</dt><dd>{formatNumber(command.sales_performance?.avg_order_value)}</dd>
                <dt className="text-slate-500 dark:text-slate-400">AOV growth</dt><dd>{formatPercent(command.sales_performance?.aov_growth_pct)}</dd>
                <dt className="text-slate-500 dark:text-slate-400">Top product</dt><dd>{command.sales_performance?.highest_revenue_product?.name ?? "—"}</dd>
              </dl>
            </div>
            <div className="card p-4">
              <h3 className="mb-2 text-sm font-semibold">Financial risk indicators</h3>
              <ul className="space-y-2 text-xs">
                {(command.financial_risk_indicators ?? []).map((item: any) => (
                  <li key={item.indicator} className="rounded border border-line dark:border-white/10 p-2">
                    <span className="font-medium">{item.indicator}</span>: {item.value === null ? "Unavailable" : `${formatNumber(item.value)}${item.unit ?? ""}`} · <span className="uppercase">{item.status}</span>
                    <p className="text-slate-500 dark:text-slate-400">{item.basis}</p>
                  </li>
                ))}
              </ul>
            </div>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <div className="card p-4">
              <h3 className="mb-2 text-sm font-semibold">Executive risks</h3>
              {(command.executive_summary?.risks ?? []).length === 0 ? (
                <EmptyPanel message="No executive risks are reported for this period." />
              ) : (
                <ul className="list-disc space-y-1 pl-5 text-xs text-slate-600 dark:text-slate-300">
                  {(command.executive_summary?.risks ?? []).map((risk: any) => <li key={String(risk)}>{String(risk)}</li>)}
                </ul>
              )}
            </div>
            <div className="card p-4">
              <h3 className="mb-2 text-sm font-semibold">Recommended actions</h3>
              {(command.executive_summary?.recommended_actions ?? []).length === 0 ? (
                <EmptyPanel message="No recommended actions are reported for this period." />
              ) : (
                <ul className="list-disc space-y-1 pl-5 text-xs text-slate-600 dark:text-slate-300">
                  {(command.executive_summary?.recommended_actions ?? []).map((action: any) => <li key={String(action)}>{String(action)}</li>)}
                </ul>
              )}
            </div>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <div className="card p-4">
              <h3 className="mb-2 text-sm font-semibold">Operational efficiency</h3>
              <dl className="grid grid-cols-2 gap-2 text-xs">
                <dt className="text-slate-500 dark:text-slate-400">Contribution margin</dt><dd>{formatPercent(command.operational_efficiency?.contribution_margin_pct)}</dd>
                <dt className="text-slate-500 dark:text-slate-400">Delivery cost share</dt><dd>{formatPercent(command.operational_efficiency?.delivery_cost_share_of_revenue_pct)}</dd>
                <dt className="text-slate-500 dark:text-slate-400">Discounted order share</dt><dd>{formatPercent(command.operational_efficiency?.discounted_order_share_pct)}</dd>
                <dt className="text-slate-500 dark:text-slate-400">Orders per active city</dt><dd>{formatNumber(command.operational_efficiency?.orders_per_active_city)}</dd>
              </dl>
            </div>
            <div className="card p-4">
              <h3 className="mb-2 text-sm font-semibold">Business growth opportunities</h3>
              {(command.business_growth_opportunities ?? []).length === 0 ? (
                <EmptyPanel message="No growth opportunities detected for the selected period." />
              ) : (
                <ul className="space-y-2 text-xs">
                  {command.business_growth_opportunities.map((item: any) => (
                    <li key={item.id} className="rounded border border-line dark:border-white/10 p-2">
                      <span className="font-medium">{item.title}</span> · {item.priority ?? item.priority_label ?? ""}
                      {item.supporting_data && <p className="break-words text-slate-500 dark:text-slate-400">Evidence: {formatData(item.supporting_data)}</p>}
                      {item.business_impact && <p className="text-slate-600 dark:text-slate-300">Impact: {formatData(item.business_impact)}</p>}
                      {item.recommended_action && <p className="text-slate-600 dark:text-slate-300">Action: {formatData(item.recommended_action)}</p>}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </section>
      )}

      {tab === "decisions" && loading && !decisions && (
        <p className="text-sm text-slate-500 dark:text-slate-400">Loading AI decisions…</p>
      )}
      {tab === "decisions" && !loading && !decisions && !error && (
        <EmptyPanel message="No AI decisions are available for the selected filters." />
      )}
      {tab === "decisions" && decisions && (
        <section className="space-y-4">
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="card p-4">
              <h3 className="mb-2 text-sm font-semibold">Profitable products</h3>
              {(decisions.profitable_products ?? []).length === 0 ? (
                <EmptyPanel message="No product revenue data is available." />
              ) : (
                <table className="w-full text-xs">
                  <thead><tr className="text-left text-slate-500 dark:text-slate-400"><th>Product</th><th>Revenue</th><th>Gross profit</th><th>Margin</th></tr></thead>
                  <tbody>
                    {decisions.profitable_products.map((p: any) => (
                      <tr key={p.product_id} className="border-t border-slate-100">
                        <td>{p.name}</td><td>{formatNumber(p.revenue)}</td><td>{formatNumber(p.gross_profit)}</td><td>{formatPercent(p.gross_margin_pct)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
            <div className="card p-4">
              <h3 className="mb-2 text-sm font-semibold">Lowest-revenue locations</h3>
              {(decisions.underperforming_locations ?? []).length === 0 ? (
                <EmptyPanel message="No city data is available." />
              ) : (
                <table className="w-full text-xs">
                  <thead><tr className="text-left text-slate-500 dark:text-slate-400"><th>City</th><th>Revenue</th><th>Orders</th><th>Margin</th></tr></thead>
                  <tbody>
                    {decisions.underperforming_locations.map((c: any) => (
                      <tr key={c.city_id} className="border-t border-slate-100">
                        <td>{c.city}</td><td>{formatNumber(c.revenue)}</td><td>{formatNumber(c.orders)}</td><td>{formatPercent(c.gross_margin_pct)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>
          <div className="space-y-3">
            <h3 className="text-sm font-semibold">Recommendations ({decisions.count})</h3>
            {(decisions.recommendations ?? []).length === 0 ? (
              <EmptyPanel message="No recommendations could be generated from available data." />
            ) : (
              decisions.recommendations.map((rec: any) => (
                <div key={rec.id} className="card p-4 text-xs">
                  <div className="mb-1 flex flex-wrap items-center gap-2">
                    <span className="font-semibold">{rec.title}</span>
                    <span className="rounded bg-slate-100 px-2 py-0.5">{rec.priority}</span>
                    <span className="rounded bg-slate-100 px-2 py-0.5">{rec.category}</span>
                  </div>
                  <p><strong>Problem:</strong> {rec.identified_problem}</p>
                  <p className="break-words"><strong>Supporting data:</strong> {formatData(rec.supporting_data)}</p>
                  <p><strong>Action:</strong> {rec.recommended_action}</p>
                  <p><strong>Expected impact:</strong> {rec.expected_business_impact}</p>
                </div>
              ))
            )}
          </div>
        </section>
      )}

      {tab === "forecasts" && (
        <section className="space-y-4">
          <div className="flex items-center gap-2">
            <label className="text-xs">Forecast period</label>
            <select value={horizon} onChange={(e) => setHorizon(Number(e.target.value))} className="rounded border border-line dark:border-white/10 px-2 py-1 text-xs">
              <option value={30}>30 days</option>
              <option value={60}>60 days</option>
              <option value={90}>90 days</option>
            </select>
          </div>
          {!forecasts && loading && <p className="text-sm text-slate-500 dark:text-slate-400">Loading forecasts…</p>}
          {!forecasts && !loading && !error && <EmptyPanel message="No forecast data is available." />}
          {forecasts && (
            <>
              <div className="grid gap-4 md:grid-cols-3">
                <div className="card p-4">
                  <p className="text-xs text-slate-500 dark:text-slate-400">Predicted revenue ({forecasts.horizon_days} days)</p>
                  <p className="text-2xl font-bold">{formatNumber(forecasts.sales_forecast?.forecast_total)}</p>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    Model: {forecasts.revenue_forecast?.model ?? "—"} · Type: {forecasts.sales_forecast?.output_type ?? "—"}
                  </p>
                </div>
                <div className="card p-4">
                  <p className="text-xs text-slate-500 dark:text-slate-400">Historical total (last {forecasts.sales_forecast?.historical_days ?? 0} days)</p>
                  <p className="text-2xl font-bold">{formatNumber(forecasts.sales_forecast?.historical_total)}</p>
                  <p className="text-xs text-slate-500 dark:text-slate-400">Actual historical revenue, not a prediction.</p>
                </div>
                <div className="card p-4">
                  <p className="text-xs text-slate-500 dark:text-slate-400">Model accuracy (MAE)</p>
                  <p className="text-2xl font-bold">{formatNumber(forecasts.sales_forecast?.metrics?.mae)}</p>
                  <p className="text-xs text-slate-500 dark:text-slate-400">MAPE: {formatPercent(forecasts.sales_forecast?.metrics?.mape)}</p>
                </div>
              </div>

              {forecastLimitations.length > 0 && (
                <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
                  <p className="font-medium">Forecast limitations</p>
                  <ul className="list-disc pl-4">
                    {forecastLimitations.map((item) => <li key={item}>{item}</li>)}
                  </ul>
                </div>
              )}

              <div className="card p-4">
                <h3 className="mb-2 text-sm font-semibold">Actual vs predicted (backtest)</h3>
                {backtestRows.length === 0 ? (
                  <EmptyPanel message="No backtest comparison is available." />
                ) : (
                  <div style={{ height: 260 }}>
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={backtestRows}>
                        <CartesianGrid strokeDasharray="3 3" />
                        <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                        <YAxis tick={{ fontSize: 10 }} />
                        <Tooltip />
                        <Legend />
                        <Line type="monotone" dataKey="actual" stroke="#2563eb" dot={false} />
                        <Line type="monotone" dataKey="predicted" stroke="#f59e0b" dot={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>

              <div className="card p-4">
                <h3 className="mb-2 text-sm font-semibold">Daily revenue forecast (estimates)</h3>
                {dailyForecastRows.length === 0 ? (
                  <EmptyPanel message="No daily forecast rows are available." />
                ) : (
                  <div className="max-h-72 overflow-auto">
                    <table className="w-full text-xs">
                      <thead><tr className="text-left text-slate-500 dark:text-slate-400"><th>Date</th><th>Predicted revenue</th><th>Lower bound</th><th>Upper bound</th></tr></thead>
                      <tbody>
                        {dailyForecastRows.map((row: any) => (
                          <tr key={row.date} className="border-t border-slate-100">
                            <td>{row.date}</td><td>{formatNumber(row.predicted_revenue)}</td><td>{formatNumber(row.lower_bound)}</td><td>{formatNumber(row.upper_bound)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              <div className="grid gap-4 lg:grid-cols-2">
                <div className="card p-4">
                  <h3 className="mb-2 text-sm font-semibold">Profitability forecast</h3>
                  {forecasts.profitability_forecast?.status === "ready" ? (
                    <>
                      <p className="text-xs text-slate-500 dark:text-slate-400">Model: {forecasts.profitability_forecast.model} · {forecasts.profitability_forecast.note}</p>
                      <table className="mt-2 w-full text-xs">
                        <thead><tr className="text-left text-slate-500 dark:text-slate-400"><th>Month</th><th>Gross profit</th><th>Lower</th><th>Upper</th></tr></thead>
                        <tbody>
                          {(forecasts.profitability_forecast.forecast ?? []).map((row: any) => (
                            <tr key={row.month} className="border-t border-slate-100">
                              <td>{row.month}</td><td>{formatNumber(row.value)}</td><td>{formatNumber(row.lower_bound)}</td><td>{formatNumber(row.upper_bound)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </>
                  ) : (
                    <p className="text-xs text-amber-700">{forecasts.profitability_forecast?.reason ?? "Profitability forecast unavailable."}</p>
                  )}
                </div>
                <div className="card p-4">
                  <h3 className="mb-2 text-sm font-semibold">Expense trend prediction</h3>
                  {forecasts.expense_trend_prediction?.status === "ready" ? (
                    <>
                      <p className="text-xs text-slate-500 dark:text-slate-400">{forecasts.expense_trend_prediction.note}</p>
                      <table className="mt-2 w-full text-xs">
                        <thead><tr className="text-left text-slate-500 dark:text-slate-400"><th>Month</th><th>Predicted expenses</th><th>Lower</th><th>Upper</th></tr></thead>
                        <tbody>
                          {(forecasts.expense_trend_prediction.forecast ?? []).map((row: any) => (
                            <tr key={row.month} className="border-t border-slate-100"><td>{row.month}</td><td>{formatNumber(row.value)}</td><td>{formatNumber(row.lower_bound)}</td><td>{formatNumber(row.upper_bound)}</td></tr>
                          ))}
                        </tbody>
                      </table>
                    </>
                  ) : (
                    <p className="text-xs text-amber-700">{forecasts.expense_trend_prediction?.reason ?? "Expense trend unavailable."}</p>
                  )}
                </div>
                <div className="card p-4">
                  <h3 className="mb-2 text-sm font-semibold">Customer churn prediction</h3>
                  <p className="text-xs text-slate-500 dark:text-slate-400">Status: {forecasts.churn_prediction?.status ?? "unavailable"} · Model: {forecasts.churn_prediction?.model ?? "—"}</p>
                  {(forecasts.churn_prediction?.predictions ?? []).slice(0, 8).map((p: any) => (
                    <div key={p.customer_id} className="mt-1 flex justify-between text-xs">
                      <span>{p.name ?? p.customer_id}</span><span>{formatNumber(p.churn_probability)} · {p.risk_category}</span>
                    </div>
                  ))}
                </div>
                <div className="card p-4">
                  <h3 className="mb-2 text-sm font-semibold">Demand forecast</h3>
                  <p className="text-xs text-slate-500 dark:text-slate-400">Status: {forecasts.demand_forecast?.status ?? "unavailable"} · Model: {forecasts.demand_forecast?.model ?? "—"}</p>
                  {(forecasts.demand_forecast?.predictions ?? []).slice(0, 8).map((p: any) => (
                    <div key={p.product_id} className="mt-1 flex justify-between text-xs">
                      <span>{p.name}</span><span>{formatNumber(p.total_predicted)}</span>
                    </div>
                  ))}
                  {forecasts.demand_forecast?.note && <p className="mt-2 text-xs text-amber-700">{forecasts.demand_forecast.note}</p>}
                </div>
              </div>
            </>
          )}
        </section>
      )}

      {tab === "alerts" && (
        <section className="space-y-4">
          {!alerts && loading && <p className="text-sm text-slate-500 dark:text-slate-400">Loading alerts and settings…</p>}
          {!alerts && !loading && !error && <EmptyPanel message="No alert data is available for the selected filters." />}
          {alerts && (
            <>
              <div className="card p-4">
                <h3 className="mb-2 text-sm font-semibold">Active alerts ({alerts.count})</h3>
                {(alerts.alerts ?? []).length === 0 ? (
                  <EmptyPanel message="No alerts triggered for the current thresholds." />
                ) : (
                  <ul className="space-y-2 text-xs">
                    {alerts.alerts.map((a: any) => (
                      <li key={a.id} className="rounded border border-line dark:border-white/10 p-2">
                        <span className="font-medium uppercase">{a.severity}</span> · {a.type} · {a.affected_entity}
                        <p>{a.suggested_action}</p>
                        <p className="break-words text-slate-500 dark:text-slate-400">
                          Current: {formatData(a.current_value)} · Baseline: {formatData(a.baseline_value)} · Threshold: {formatData(a.threshold)}
                        </p>
                      </li>
                    ))}
                  </ul>
                )}
                {(alerts.unavailable ?? []).length > 0 && (
                  <div className="mt-3 text-xs text-amber-700">
                    <p className="font-medium">Unavailable alerts</p>
                    {alerts.unavailable.map((u: any) => (
                      <p key={u.type}>{u.label}: {u.reason}</p>
                    ))}
                  </div>
                )}
              </div>

              {alertConfig && (
                <div className="card p-4">
                  <h3 className="mb-2 text-sm font-semibold">Alert thresholds and notification preferences</h3>
                  <div className="grid gap-3 md:grid-cols-3">
                    {Object.entries(alertConfig.thresholds ?? {}).map(([key, value]) => (
                      <label key={key} className="text-xs">
                        <span className="block text-slate-500 dark:text-slate-400">{key.replaceAll("_", " ")}</span>
                        <input
                          type="number"
                          className="input-field mt-1 w-full"
                          value={String(value)}
                          onChange={(e) => updateThreshold(key, e.target.value)}
                        />
                      </label>
                    ))}
                  </div>
                  <div className="mt-3 flex flex-wrap items-center gap-4 text-xs">
                    <label className="flex items-center gap-2">
                      <input type="checkbox" checked={Boolean(alertConfig.notifications?.in_app)} onChange={(e) => updateNotification("in_app", e.target.checked)} />
                      In-app alerts
                    </label>
                    <label className="flex items-center gap-2">
                      <input type="checkbox" checked={Boolean(alertConfig.notifications?.email)} onChange={(e) => updateNotification("email", e.target.checked)} />
                      Email alerts
                    </label>
                    <label className="flex items-center gap-2">
                      Minimum severity
                      <select
                        value={alertConfig.notifications?.minimum_severity ?? "info"}
                        onChange={(e) => updateNotification("minimum_severity", e.target.value)}
                        className="rounded border border-line dark:border-white/10 px-2 py-1"
                      >
                        <option value="info">Info</option>
                        <option value="warning">Warning</option>
                        <option value="critical">Critical</option>
                      </select>
                    </label>
                    <label className="flex items-center gap-2">
                      Email recipients
                      <input
                        type="text"
                        value={alertConfig.notifications?.email_recipients ?? ""}
                        onChange={(e) => updateNotification("email_recipients", e.target.value)}
                        className="rounded border border-line dark:border-white/10 px-2 py-1"
                        placeholder="ops@example.com"
                      />
                    </label>
                    <button
                      type="button"
                      className="btn-primary"
                      onClick={saveAlerts}
                      disabled={loading}
                    >
                      Save alert settings
                    </button>
                  </div>
                  {alertSaved && <p className="mt-2 text-xs text-green-700">{alertSaved}</p>}
                  {alertConfig.notifications?.email && (
                    <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                      Email delivery is stored as a preference. This deployment does not send email messages itself.
                    </p>
                  )}
                </div>
              )}
            </>
          )}
        </section>
      )}

      {tab === "simulator" && (
        <section className="space-y-4">
          <div className="card p-4">
            <div className="mb-3 rounded border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
              Simulated results are estimates only. They are not actual business results or guaranteed forecasts.
            </div>
            <div className="grid gap-3 md:grid-cols-3">
              {[
                ["Price change %", priceChange, setPriceChange],
                ["Sales volume change %", volumeChange, setVolumeChange],
                ["Product cost change %", productCostChange, setProductCostChange],
                ["Marketing budget change %", marketingChange, setMarketingChange],
                ["Operating expense change %", opexChange, setOpexChange],
                ["Retention change %", retentionChange, setRetentionChange],
                ["Sales target change %", salesTargetChange, setSalesTargetChange],
                ["Customer acquisition budget change %", acquisitionChange, setAcquisitionChange],
              ].map(([label, value, setter]: any) => (
                <label key={label} className="text-xs">
                  <span className="block text-slate-500 dark:text-slate-400">{label}</span>
                  <input
                    type="number"
                    className="input-field mt-1 w-full"
                    value={value}
                    onChange={(e) => setter(Number(e.target.value))}
                  />
                </label>
              ))}
              <label className="text-xs">
                <span className="block text-slate-500 dark:text-slate-400">Marketing spend override</span>
                <input type="number" className="input-field mt-1 w-full" value={marketingOverride} onChange={(e) => setMarketingOverride(e.target.value)} placeholder="Use historical" />
              </label>
              <label className="text-xs">
                <span className="block text-slate-500 dark:text-slate-400">Operating expense override</span>
                <input type="number" className="input-field mt-1 w-full" value={opexOverride} onChange={(e) => setOpexOverride(e.target.value)} placeholder="Use historical" />
              </label>
              <label className="text-xs">
                <span className="block text-slate-500 dark:text-slate-400">Customer acquisition budget override</span>
                <input type="number" className="input-field mt-1 w-full" value={acquisitionOverride} onChange={(e) => setAcquisitionOverride(e.target.value)} placeholder="Not tracked historically" />
              </label>
            </div>
            <button
              type="button"
              className="btn-primary mt-3"
              onClick={runSimulation}
              disabled={loading}
            >
              Run simulation
            </button>
          </div>
          {!simulation && (
            <div className="card p-4 text-xs text-slate-500 dark:text-slate-400">
              Set the inputs and select Run simulation to see estimated results. No values are shown until the backend returns a simulation.
            </div>
          )}
          {simulation && (
            <div className="card p-4 text-xs">
              <h3 className="mb-2 text-sm font-semibold">{simulation.label}</h3>
              <table className="w-full">
                <thead>
                  <tr className="text-left text-slate-500 dark:text-slate-400"><th>Metric</th><th>Actual baseline</th><th>Simulated</th><th>Change</th></tr>
                </thead>
                <tbody>
                  {["revenue", "gross_profit", "marketing_spend", "operating_expenses", "customer_acquisition_budget", "total_expenses", "net_profit", "sales_target"].map((key) => (
                    <tr key={key} className="border-t border-slate-100">
                      <td>{key.replaceAll("_", " ")}</td>
                      <td>{formatNumber(simulation.baseline?.[key])}</td>
                      <td>{formatNumber(simulation.simulated?.[key])}</td>
                      <td>{formatNumber(simulation.change?.[key] ?? simulation.change?.[`${key}_pct`])}</td>
                    </tr>
                  ))}
                  <tr className="border-t border-slate-100">
                    <td>sales target gap</td>
                    <td>—</td>
                    <td>{formatNumber(simulation.simulated?.sales_target_gap)}</td>
                    <td>—</td>
                  </tr>
                </tbody>
              </table>
              <p className="mt-2 text-slate-500 dark:text-slate-400">
                Marketing source: {simulation.baseline_sources?.marketing_spend} · Operating expense source: {simulation.baseline_sources?.operating_expenses} · Acquisition source: {simulation.baseline_sources?.customer_acquisition_budget}
              </p>
            </div>
          )}
        </section>
      )}

      {tab === "comparisons" && (
        <section className="space-y-4">
          <div className="card p-4">
            <div className="flex flex-wrap items-end gap-3 text-xs">
              <label>
                <span className="block text-slate-500 dark:text-slate-400">Comparison type</span>
                <select value={comparisonKind} onChange={(e) => { setComparisonKind(e.target.value); setComparisonLeft(""); setComparisonRight(""); setComparison(null); }} className="mt-1 rounded border border-line dark:border-white/10 px-2 py-1">
                  <option value="period">Current vs previous periods</option>
                  <option value="product">Product vs product</option>
                  <option value="city">City vs city</option>
                  <option value="campaign">Campaign vs campaign</option>
                  <option value="actual_vs_predicted">Actual vs predicted</option>
                </select>
              </label>
              {comparisonKind === "product" && (
                <>
                  <label>
                    <span className="block text-slate-500 dark:text-slate-400">Left product</span>
                    <select value={comparisonLeft} onChange={(e) => { const value = e.target.value; setComparisonLeft(value); if (comparisonRight === value) setComparisonRight(""); }} className="mt-1 rounded border border-line dark:border-white/10 px-2 py-1">
                      <option value="">Top by revenue</option>
                      {(comparison?.options?.products ?? []).map((p: any) => <option key={p.id} value={p.id}>{p.name}</option>)}
                    </select>
                  </label>
                  <label>
                    <span className="block text-slate-500 dark:text-slate-400">Right product</span>
                    <select value={comparisonRight} onChange={(e) => setComparisonRight(e.target.value)} className="mt-1 rounded border border-line dark:border-white/10 px-2 py-1">
                      <option value="">Next by revenue</option>
                      {(comparison?.options?.products ?? []).filter((p: any) => p.id !== comparisonLeft).map((p: any) => <option key={p.id} value={p.id}>{p.name}</option>)}
                    </select>
                  </label>
                </>
              )}
              {comparisonKind === "campaign" && (
                <>
                  <label>
                    <span className="block text-slate-500 dark:text-slate-400">Left campaign</span>
                    <select value={comparisonLeft} onChange={(e) => { const value = e.target.value; setComparisonLeft(value); if (comparisonRight === value) setComparisonRight(""); }} className="mt-1 rounded border border-line dark:border-white/10 px-2 py-1">
                      <option value="">Top by attributed revenue</option>
                      {(comparison?.options?.campaigns ?? []).map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}
                    </select>
                  </label>
                  <label>
                    <span className="block text-slate-500 dark:text-slate-400">Right campaign</span>
                    <select value={comparisonRight} onChange={(e) => setComparisonRight(e.target.value)} className="mt-1 rounded border border-line dark:border-white/10 px-2 py-1">
                      <option value="">Next by attributed revenue</option>
                      {(comparison?.options?.campaigns ?? []).filter((c: any) => c.id !== comparisonLeft).map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}
                    </select>
                  </label>
                </>
              )}
              {comparisonKind === "city" && (
                <>
                  <label>
                    <span className="block text-slate-500 dark:text-slate-400">Left city</span>
                    <select value={comparisonLeft} onChange={(e) => { const value = e.target.value; setComparisonLeft(value); if (comparisonRight === value) setComparisonRight(""); }} className="mt-1 rounded border border-line dark:border-white/10 px-2 py-1">
                      <option value="">Top by revenue</option>
                      {(comparison?.options?.cities ?? []).map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}
                    </select>
                  </label>
                  <label>
                    <span className="block text-slate-500 dark:text-slate-400">Right city</span>
                    <select value={comparisonRight} onChange={(e) => setComparisonRight(e.target.value)} className="mt-1 rounded border border-line dark:border-white/10 px-2 py-1">
                      <option value="">Next by revenue</option>
                      {(comparison?.options?.cities ?? []).filter((c: any) => String(c.id) !== comparisonLeft).map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}
                    </select>
                  </label>
                </>
              )}
              {comparisonKind === "actual_vs_predicted" && (
                <label>
                  <span className="block text-slate-500 dark:text-slate-400">Forecast horizon</span>
                  <select value={horizon} onChange={(e) => setHorizon(Number(e.target.value))} className="mt-1 rounded border border-line dark:border-white/10 px-2 py-1">
                    <option value={30}>30 days</option>
                    <option value={60}>60 days</option>
                    <option value={90}>90 days</option>
                  </select>
                </label>
              )}
              <button type="button" className="btn-primary" onClick={downloadComparison}>Download CSV</button>
            </div>
          </div>
          {!comparison && loading && <p className="text-sm text-slate-500 dark:text-slate-400">Loading comparison…</p>}
          {!comparison && !loading && !error && <EmptyPanel message="No comparison data is available for this selection." />}
          {comparison && comparisonKind === "period" && (
            <div className="space-y-4">
              {[
                ["month_comparison", "Month"],
                ["quarter_comparison", "Quarter"],
                ["year_comparison", "Year"],
              ].map(([key, label]) =>
                comparison.comparison?.[key] ? (
                  <PeriodComparisonBlock key={key} label={label as string} block={comparison.comparison[key]} />
                ) : null,
              )}
              {comparison.comparison?.top_city_comparison && (
                <div className="card p-4 text-xs">
                  <h3 className="mb-2 text-sm font-semibold">Top cities comparison</h3>
                  <EntityComparisonView comparison={comparison.comparison.top_city_comparison} />
                </div>
              )}
              {comparison.comparison?.top_category_comparison && (
                <div className="card p-4 text-xs">
                  <h3 className="mb-2 text-sm font-semibold">Top categories comparison</h3>
                  <EntityComparisonView comparison={comparison.comparison.top_category_comparison} />
                </div>
              )}
            </div>
          )}
          {comparison && comparisonKind === "actual_vs_predicted" && actualVsPredicted && (
            <div className="card p-4 text-xs">
              <h3 className="mb-1 text-sm font-semibold">Actual vs predicted ({comparison.horizon_days ?? horizon} days)</h3>
              <p className="text-slate-500 dark:text-slate-400">Model: {actualVsPredicted.model ?? "—"}</p>
              {actualVsPredicted.note && <p className="mt-1 text-slate-500 dark:text-slate-400">{actualVsPredicted.note}</p>}
              <div className="mt-3 grid gap-3 sm:grid-cols-3">
                <div className="rounded border border-line dark:border-white/10 p-2"><p className="text-slate-500 dark:text-slate-400">MAE</p><p className="font-semibold">{formatNumber(actualVsPredicted.metrics?.mae)}</p></div>
                <div className="rounded border border-line dark:border-white/10 p-2"><p className="text-slate-500 dark:text-slate-400">RMSE</p><p className="font-semibold">{formatNumber(actualVsPredicted.metrics?.rmse)}</p></div>
                <div className="rounded border border-line dark:border-white/10 p-2"><p className="text-slate-500 dark:text-slate-400">MAPE</p><p className="font-semibold">{formatPercent(actualVsPredicted.metrics?.mape)}</p></div>
              </div>
              <h4 className="mb-2 mt-4 text-sm font-semibold">Backtest: actual vs predicted</h4>
              {actualVsPredictedChart.length === 0 ? (
                <EmptyPanel message="No backtest comparison is available." />
              ) : (
                <div style={{ height: 240 }} className="mb-4">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={actualVsPredictedChart}>
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                      <YAxis tick={{ fontSize: 10 }} />
                      <Tooltip />
                      <Legend />
                      <Line type="monotone" dataKey="actual" name="Actual" stroke="#2563eb" dot={false} />
                      <Line type="monotone" dataKey="predicted" name="Predicted" stroke="#f59e0b" dot={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              )}
              <h4 className="mb-2 text-sm font-semibold">Forward forecast (first {predictedForwardRows.length} rows, estimates)</h4>
              {predictedForwardRows.length === 0 ? (
                <EmptyPanel message="No forward forecast rows are available." />
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full">
                    <thead><tr className="text-left text-slate-500 dark:text-slate-400"><th>Date</th><th>Predicted revenue</th><th>Lower bound</th><th>Upper bound</th></tr></thead>
                    <tbody>
                      {predictedForwardRows.map((row: any) => (
                        <tr key={row.date} className="border-t border-slate-100">
                          <td>{row.date}</td><td>{formatNumber(row.predicted_revenue)}</td><td>{formatNumber(row.lower_bound)}</td><td>{formatNumber(row.upper_bound)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              {(actualVsPredicted.data_limitations ?? []).length > 0 && (
                <div className="mt-3 text-amber-700">
                  <p className="font-medium">Data limitations</p>
                  <ul className="list-disc pl-4">
                    {(actualVsPredicted.data_limitations ?? []).map((item: string) => <li key={item}>{item}</li>)}
                  </ul>
                </div>
              )}
            </div>
          )}
          {comparison && comparisonKind !== "period" && comparisonKind !== "actual_vs_predicted" && (
            <div className="card p-4 text-xs">
              <h3 className="mb-2 text-sm font-semibold">Comparison result</h3>
              <EntityComparisonView comparison={comparison.comparison} />
            </div>
          )}
        </section>
      )}

      {tab === "report" && (
        <section className="space-y-4">
          <div className="card p-4 text-xs">
            <h3 className="mb-2 text-sm font-semibold">Executive report generator</h3>
            <p className="mb-3 text-slate-500 dark:text-slate-400">
              Generates the existing executive report from actual database records, including executive summary, KPIs, financial performance, customer insights, growth opportunities, risks and AI recommendations.
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <label>
                Format
                <select value={reportFormat} onChange={(e) => setReportFormat(e.target.value as "pdf" | "csv")} className="ml-2 rounded border border-line dark:border-white/10 px-2 py-1">
                  <option value="pdf">PDF</option>
                  <option value="csv">CSV</option>
                </select>
              </label>
              <button type="button" className="btn-primary" onClick={generateExecutiveReport} disabled={reportLoading}>
                {reportLoading ? "Generating..." : "Generate executive report"}
              </button>
            </div>
            {reportError && <p className="mt-2 text-red-700">{reportError}</p>}
            {reportResult && (
              <div className="mt-3 rounded border border-line dark:border-white/10 p-3">
                <p className="font-medium">{reportResult.report_name}</p>
                <p className="text-slate-500 dark:text-slate-400">{reportResult.filename} · {formatNumber(reportResult.file_size_bytes)} bytes</p>
                <button
                  type="button"
                  className="btn-primary mt-2"
                  onClick={() => void downloadExecutiveReport()}
                >
                  Download report
                </button>
              </div>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
