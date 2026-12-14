import { useState, useEffect, useMemo, useRef } from "react";

import { BarChart3, Download } from "lucide-react";

import { FinancialKpis } from "@/components/finance/FinancialKpis";
import { MonthlyExpenseChart } from "@/components/finance/MonthlyExpenseChart";
import { PnLBreakdown } from "@/components/finance/PnLBreakdown";
import { ExpenseBreakdown } from "@/components/finance/ExpenseBreakdown";
import { CityProfitabilityTable } from "@/components/finance/CityProfitabilityTable";
import { BreakEvenCalculator } from "@/components/finance/BreakEvenCalculator";
import { ScenarioSimulator } from "@/components/finance/ScenarioSimulator";
import { FinanceInsights } from "@/components/finance/FinanceInsights";
import { RevenueProfitChart } from "@/components/charts/RevenueProfitChart";
import { PageHeader } from "@/components/common/PageHeader";
import {
  fetchFinanceSummary,
  fetchProfitabilityBreakdown,
  fetchProfitability,
  fetchMonthlyExpenses,
  fetchExpensesByCategory,
  fetchCityProfitability,
  fetchFinanceInsights,
  downloadFinanceCsv,
  financeCsvFilename,
} from "@/services/finance";
import type {
  FinanceSummaryData,
  PnLBreakdownData,
  ProfitabilityData,
  MonthlyExpensesData,
  ExpensesByCategoryData,
  CityProfitabilityData,
  FinanceInsightsData,
} from "@/types/finance";
import { errorMessage } from "@/services/api";
import { useFilters } from "@/context/FilterContext";

export function FinancialPage() {
  const { filters } = useFilters();
  const params = useMemo(() => ({
    start_date: filters.startDate,
    end_date: filters.endDate,
    city_id: filters.cityId ? Number(filters.cityId) : undefined,
    category: filters.category || undefined,
  }), [filters]);

  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  const [summary, setSummary] = useState<FinanceSummaryData | null>(null);
  const [breakdown, setBreakdown] = useState<PnLBreakdownData | null>(null);
  const [profitability, setProfitability] = useState<ProfitabilityData | null>(null);
  const [monthlyExpenses, setMonthlyExpenses] = useState<MonthlyExpensesData | null>(null);
  const [expensesByCategory, setExpensesByCategory] = useState<ExpensesByCategoryData | null>(null);
  const [cityProfitability, setCityProfitability] = useState<CityProfitabilityData | null>(null);
  const [insights, setInsights] = useState<FinanceInsightsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [refreshIndex, setRefreshIndex] = useState(0);
  const requestId = useRef(0);

  const period = summary?.period ?? profitability?.period ?? null;
  const errorCount = Object.values(errors).filter(Boolean).length;

  useEffect(() => {
    const controller = new AbortController();
    const current = ++requestId.current;
    setLoading(true);
    setErrors({});

    const run = async () => {
      const results = await Promise.allSettled([
        fetchFinanceSummary(params, controller.signal),
        fetchProfitabilityBreakdown(params, controller.signal),
        fetchProfitability(params, controller.signal),
        fetchMonthlyExpenses(params, controller.signal),
        fetchExpensesByCategory(params, controller.signal),
        fetchCityProfitability(params, controller.signal),
        fetchFinanceInsights(params, controller.signal),
      ]);

      if (current !== requestId.current || controller.signal.aborted) return;

      const keys = [
        "summary",
        "breakdown",
        "profitability",
        "monthlyExpenses",
        "expensesByCategory",
        "cityProfitability",
        "insights",
      ] as const;
      const errs: Record<string, string> = {};

      results.forEach((result, i) => {
        if (result.status === "rejected") {
          errs[keys[i]] = errorMessage(result.reason);
        }
      });

      setSummary(results[0].status === "fulfilled" ? (results[0].value as FinanceSummaryData) : null);
      setBreakdown(results[1].status === "fulfilled" ? (results[1].value as PnLBreakdownData) : null);
      setProfitability(results[2].status === "fulfilled" ? (results[2].value as ProfitabilityData) : null);
      setMonthlyExpenses(results[3].status === "fulfilled" ? (results[3].value as MonthlyExpensesData) : null);
      setExpensesByCategory(results[4].status === "fulfilled" ? (results[4].value as ExpensesByCategoryData) : null);
      setCityProfitability(results[5].status === "fulfilled" ? (results[5].value as CityProfitabilityData) : null);
      setInsights(results[6].status === "fulfilled" ? (results[6].value as FinanceInsightsData) : null);
      setErrors(errs);
      setLoading(false);
    };

    void run();
    return () => controller.abort();
  }, [params, refreshIndex]);

  const refresh = () => setRefreshIndex((i) => i + 1);

  const handleExport = async () => {
    setExporting(true);
    setExportError(null);
    try {
      const csv = downloadFinanceCsv(breakdown, monthlyExpenses, cityProfitability);
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = financeCsvFilename(period ?? undefined);
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (e) {
      setExportError(errorMessage(e));
    } finally {
      setExporting(false);
    }
  };

  const expenseStatus = summary?.expense_data_status ?? "unavailable";

  return (
    <div className="space-y-4">
      <PageHeader
        title="Financial Analysis"
        description="Profit and loss summary, monthly profitability, operating-expense breakdown, city contribution economics, break-even analysis and scenario simulation. Every figure is calculated from the VentureX database for the selected filters; metrics the dataset cannot support are shown as unavailable, never estimated."
        period={period ?? null}
        loading={loading}
        errorCount={errorCount}
        onRetry={refresh}
        actions={
          <>
            <span className="chip">
              <BarChart3 size={12} className="text-slate-400" />
              Source: SQLite orders, order_item, delivery, expense
            </span>
            <button
              type="button"
              onClick={handleExport}
              disabled={exporting || (!breakdown && !monthlyExpenses && !cityProfitability)}
              className="btn-ghost disabled:cursor-not-allowed disabled:opacity-60"
            >
              <Download size={14} />
              {exporting ? "Exporting…" : "Export CSV"}
            </button>
          </>
        }
      />

      {exportError && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          Export failed: {exportError}
        </div>
      )}

      {errorCount > 0 && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
          {errorCount} section{errorCount === 1 ? "" : "s"} could not be loaded. Sections that succeeded are still
          shown.{" "}
          <button type="button" onClick={refresh} className="font-medium underline decoration-amber-400 underline-offset-2">
            Retry
          </button>
        </div>
      )}

      <section aria-label="Financial key performance indicators">
        <FinancialKpis data={summary} error={errors.summary} onRetry={refresh} />
      </section>

      <RevenueProfitChart
        months={profitability?.months ?? []}
        loading={loading}
        error={errors.profitability}
        expenseStatus={expenseStatus as "complete" | "partial" | "unavailable"}
        onRetry={refresh}
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <MonthlyExpenseChart
          data={monthlyExpenses}
          loading={loading}
          error={errors.monthlyExpenses}
          onRetry={refresh}
        />
        <ExpenseBreakdown
          data={expensesByCategory}
          loading={loading}
          error={errors.expensesByCategory}
          onRetry={refresh}
        />
      </div>

      <PnLBreakdown data={breakdown} loading={loading} error={errors.breakdown} onRetry={refresh} />

      <CityProfitabilityTable
        data={cityProfitability}
        loading={loading}
        error={errors.cityProfitability}
        onRetry={refresh}
      />

      <BreakEvenCalculator loading={loading} error={errors.breakdown} onRetry={refresh} />

      <ScenarioSimulator />

      <FinanceInsights data={insights} error={errors.insights} onRetry={refresh} />

      <p className="pb-2 text-2xs leading-relaxed text-slate-400">
        Net revenue = SUM(orders.order_value) for completed, non-returned orders (post-discount amount charged).
        Gross sales = net revenue + recorded discounts. Refunds / Returns = SUM(order_value) for returned orders,
        excluded from net revenue. COGS = SUM(order_item.line_cost). Contribution profit = gross profit -
        delivery cost. Operating expenses and net profit are null when the expense table does not overlap the
        selected window. Scenario and break-even figures are user-adjusted estimates, not accounting results.
      </p>
    </div>
  );
}
