import { useState } from "react";

import { ChartCard } from "@/components/charts/ChartCard";
import { ErrorPanel } from "@/components/common/States";
import type { ScenarioBody, ScenarioData } from "@/types/finance";
import { postScenario } from "@/services/finance";
import { formatINR, formatNumber, formatPercent } from "@/utils/format";
import { SlidersHorizontal } from "lucide-react";

export function ScenarioSimulator() {
  const [values, setValues] = useState<ScenarioBody>({
    selling_price_pct: 1.0,
    order_volume_pct: 1.0,
    delivery_cost_pct: 1.0,
    discount_pct: 1.0,
    operating_expense_pct: 1.0,
  });
  const [result, setResult] = useState<ScenarioData | null>(null);
  const [calcError, setCalcError] = useState<string | null>(null);
  const [calcLoading, setCalcLoading] = useState(false);

  const compute = async () => {
    setCalcError(null);
    setCalcLoading(true);
    try {
      const r = await postScenario(values);
      setResult(r);
    } catch (e) {
      setCalcError(String(e));
      setResult(null);
    } finally {
      setCalcLoading(false);
    }
  };

  const PRESETS: { label: string; values: ScenarioBody; tone: string }[] = [
    {
      label: "Conservative",
      values: {
        selling_price_pct: 0.92,
        order_volume_pct: 0.85,
        delivery_cost_pct: 1.15,
        discount_pct: 1.25,
        operating_expense_pct: 1.08,
      },
      tone: "warning",
    },
    {
      label: "Base Case",
      values: {
        selling_price_pct: 1.0,
        order_volume_pct: 1.0,
        delivery_cost_pct: 1.0,
        discount_pct: 1.0,
        operating_expense_pct: 1.0,
      },
      tone: "neutral",
    },
    {
      label: "Optimistic",
      values: {
        selling_price_pct: 1.1,
        order_volume_pct: 1.15,
        delivery_cost_pct: 0.9,
        discount_pct: 0.8,
        operating_expense_pct: 1.0,
      },
      tone: "positive",
    },
  ];

  const setPreset = (v: ScenarioBody) => {
    setValues(v);
    setResult(null);
    setCalcError(null);
  };

  return (
    <ChartCard
      title="Scenario simulator"
      subtitle="Interactive scenario simulator — estimates, not forecasts or guaranteed outcomes"
      footer={
        <span className="text-2xs leading-relaxed text-slate-400">
          Revenue = baseline × selling price % × order volume %. Discounts, delivery cost and operating expenses are
          multiplied by their factors. COGS is held at the baseline (product costs are not changed by these levers).
          {result?.scenario.break_even_orders !== null
            ? ` Break-even orders = baseline fixed costs ÷ scenario contribution per order.`
            : " Break-even orders unavailable (no fixed-cost baseline in this window)."}
        </span>
      }
    >
      {calcError && !result ? (
        <ErrorPanel message={calcError} onRetry={compute} compact />
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            {PRESETS.map((p) => (
              <button
                key={p.label}
                type="button"
                onClick={() => setPreset(p.values)}
                className={`text-xs font-medium rounded-md px-2.5 py-1 transition ${
                  p.tone === "positive"
                    ? "bg-emerald-600 text-white hover:bg-emerald-700"
                    : p.tone === "warning"
                      ? "bg-red-600 text-white hover:bg-red-700"
                      : "bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-white/[0.07] dark:text-slate-200 dark:hover:bg-white/10"
                }`}
              >
                {p.label}
              </button>
            ))}
                          <button
                type="button"
                onClick={compute}
                disabled={calcLoading}
                className="btn-primary"
            >
              {calcLoading ? (
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-3 w-3 rounded-full bg-white/80 animate-pulse" />
                  Computing…
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5">
                  <SlidersHorizontal size={14} />
                  Show estimate
                </span>
              )}
            </button>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {[
              { key: "selling_price_pct", label: "Selling price", base: 1.0, min: 0, max: 1.5, step: 0.01 },
              { key: "order_volume_pct", label: "Order volume", base: 1.0, min: 0, max: 1.5, step: 0.01 },
              { key: "delivery_cost_pct", label: "Delivery cost", base: 1.0, min: 0, max: 2, step: 0.01 },
              { key: "discount_pct", label: "Discount spend", base: 1.0, min: 0, max: 2, step: 0.01 },
              { key: "operating_expense_pct", label: "Operating expense", base: 1.0, min: 0, max: 2, step: 0.01 },
            ].map((f) => (
              <label key={f.key} className="min-w-0">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-2xs font-medium uppercase tracking-wide text-slate-400">
                    {f.label}
                  </span>
                  <span className="text-xs font-semibold tabular-nums text-ink-900 dark:text-ink-50">
                    {formatPercent(values[f.key as keyof ScenarioBody] * 100, 0)}
                  </span>
                </div>
                <input
                  type="range"
                  min={f.min}
                  max={f.max}
                  step={f.step}
                  value={values[f.key as keyof ScenarioBody]}
                  onChange={(e) =>
                    setValues((prev) => ({ ...prev, [f.key as keyof ScenarioBody]: parseFloat(e.target.value) }))
                  }
                  className="mt-1 w-full h-1.5 appearance-none rounded-full bg-slate-200 accent-blue-600 cursor-pointer dark:bg-white/10"
                  disabled={calcLoading}
                  aria-label={f.label}
                />
                <div className="mt-0.5 flex justify-between text-2xs text-slate-400">
                  <span>{f.base === 1 ? "baseline" : `${f.min}`}</span>
                  <span>{f.max}</span>
                </div>
              </label>
            ))}
          </div>

          {result && (
            <div className="space-y-3">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {[
                  {
                    label: "Revenue",
                    value: result.scenario.revenue,
                    base: result.baseline.revenue,
                    fmt: formatINR,
                  },
                  {
                    label: "Gross profit",
                    value: result.scenario.gross_profit,
                    base: result.baseline.gross_profit,
                    fmt: formatINR,
                  },
                  {
                    label: "Delivery cost",
                    value: result.scenario.delivery_cost,
                    base: result.baseline.delivery_cost,
                    fmt: formatINR,
                  },
                  {
                    label: "Contribution profit",
                    value: result.scenario.contribution_profit,
                    base: result.baseline.contribution_profit,
                    fmt: formatINR,
                  },
                  {
                    label: "Contribution margin",
                    value: result.scenario.contribution_margin_pct,
                    base: result.baseline.contribution_margin_pct,
                    fmt: (v: number | null) => (v !== null ? formatPercent(v) : "—"),
                    isPercent: true,
                  },
                  {
                    label: "Operating expenses",
                    value: result.scenario.operating_expenses,
                    base: result.baseline.operating_expenses,
                    fmt: (v: number | null) => (v !== null ? formatINR(v) : "unavailable"),
                  },
                ].map((m) => (
                  <div key={m.label} className="card p-4">
                    <p className="text-2xs font-medium uppercase tracking-wide text-slate-400">
                      {m.label}
                    </p>
                    <div className="mt-0.5 flex items-baseline gap-2">
                      <p className="text-lg font-semibold tabular-nums text-ink-900 dark:text-ink-50">
                        {m.fmt(m.value)}
                      </p>
                      <span className="text-2xs text-slate-400">
                        vs {m.fmt(m.base)} baseline
                      </span>
                    </div>
                    {m.isPercent && m.base !== null && (
                      <span className="text-2xs text-slate-400">
                        {m.base !== null && m.value !== null
                          ? `Δ ${formatPercent(m.value - m.base)} pts`
                          : ""}
                      </span>
                    )}
                  </div>
                ))}

                {result.scenario.break_even_orders !== null && (
                  <div className="card p-4">
                    <p className="text-2xs font-medium uppercase tracking-wide text-slate-400">
                      Break-even orders / month
                    </p>
                    <p className="mt-1 text-lg font-semibold tabular-nums text-ink-900 dark:text-ink-50">
                      {formatNumber(result.scenario.break_even_orders)}
                    </p>
                    <p className="mt-1 text-2xs text-slate-400">scenario estimate</p>
                  </div>
                )}

                {result.scenario.operating_expenses === null && (
                  <div className="card col-span-1 p-4 text-xs text-slate-500 dark:text-slate-400">
                    Operating expenses are unavailable for this window (no expense records overlap it), so they
                    are not shown and break-even cannot be estimated from fixed costs.
                  </div>
                )}
              </div>

              <div className="border-t border-line/70 pt-2.5">
                <details className="group">
                  <summary className="cursor-pointer text-xs font-medium uppercase tracking-wide text-slate-400 list-none">
                    Formulas used
                  </summary>
                  <div className="mt-2 grid grid-cols-1 gap-1 sm:grid-cols-2 text-xs text-slate-500 dark:text-slate-400">
                    {Object.entries(result.formulas).map(([k, v]: [string, string]) => (
                      <div key={k} className="break-words">
                        <span className="font-medium text-slate-600 dark:text-slate-300">{k}:</span> {v}
                      </div>
                    ))}
                  </div>
                </details>
              </div>
            </div>
          )}
        </div>
      )}
    </ChartCard>
  );
}
