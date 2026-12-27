import { useState } from "react";

import { ChartCard } from "@/components/charts/ChartCard";
import { ErrorPanel } from "@/components/common/States";
import type { BreakEvenData } from "@/types/finance";
import { fetchBreakEven } from "@/services/finance";
import { formatINR, formatINRShort, formatNumber, formatPercent } from "@/utils/format";
import {
  Calculator,
  IndianRupee,
  Minus,
  Plus,
} from "lucide-react";

interface BreakEvenCalculatorProps {
  loading?: boolean;
  error?: string | null;
  onRetry: () => void;
}

export function BreakEvenCalculator({ loading: _loading, error: _error, onRetry: _onRetry }: BreakEvenCalculatorProps) {
  const [inputs, setInputs] = useState<{
    aov: string;
    variable: string;
    fixed: string;
    orders: string;
  }>({
    aov: "614.64",
    variable: "328.00",
    fixed: "200000",
    orders: "1500",
  });
  const [result, setResult] = useState<BreakEvenData | null>(null);
  const [calcError, setCalcError] = useState<string | null>(null);
  const [calcLoading, setCalcLoading] = useState(false);

  const parse = (): { aov: number; variable: number; fixed: number; orders: number } | null => {
    const aov = parseFloat(inputs.aov);
    const variable = parseFloat(inputs.variable);
    const fixed = parseFloat(inputs.fixed);
    const orders = parseInt(inputs.orders, 10);
    if (!Number.isFinite(aov) || !Number.isFinite(variable) || !Number.isFinite(fixed) || !Number.isFinite(orders)) {
      return null;
    }
    return { aov, variable, fixed, orders };
  };

  const compute = async () => {
    const p = parse();
    if (!p) {
      setCalcError("Enter valid numbers for all fields.");
      return;
    }
    setCalcError(null);
    setCalcLoading(true);
    try {
      const params = {
        average_order_value: p.aov,
        variable_cost_per_order: p.variable,
        fixed_costs: p.fixed,
        expected_monthly_orders: p.orders,
      };
      const r = await fetchBreakEven(params);
      setResult(r);
    } catch (e) {
      setCalcError(String(e));
      setResult(null);
    } finally {
      setCalcLoading(false);
    }
  };

  const baseline = result?.baseline;
  const current = result?.current;
  const cpo = baseline?.contribution_per_order;
  const cmr = baseline?.contribution_margin_ratio;
  const beOrders = current?.break_even_orders;
  const beRevenue = current?.break_even_revenue;
  const expectedRev = current?.expected_monthly_revenue;
  const surplusOrders = current?.surplus_orders;
  const surplusRevenue = current?.surplus_revenue;
  const reason = current?.reason;
  const actualAov = baseline?.actual_aov;
  const actualRevenue = baseline?.actual_revenue;
  const actualOrders = baseline?.actual_orders;

  return (
    <ChartCard
      title="Break-even calculator"
      subtitle="Scenario estimate from user-adjusted assumptions, not an accounting result"
      footer={
        <span className="text-2xs leading-relaxed text-slate-400">
          Contribution per order = AOV - variable cost per order. Break-even orders = fixed costs / contribution per order.
                              {cmr !== null && cmr !== undefined ? ` Contribution margin ratio = ${formatPercent(cmr * 100)}.` : ""}
          {actualAov !== null && actualOrders !== null && actualOrders !== undefined ? ` Baseline AOV is ${formatINR(actualAov)} on ${actualOrders.toLocaleString("en-IN")} orders (${formatINRShort(actualRevenue)}).` : ""}
        </span>
      }
    >
      {calcError && !result ? (
        <ErrorPanel message={calcError} onRetry={compute} compact />
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {[
              { label: "Average order value", field: "aov", suffix: "INR", value: inputs.aov },
              { label: "Variable cost / order", field: "variable", suffix: "INR", value: inputs.variable },
              { label: "Fixed costs (monthly)", field: "fixed", suffix: "INR", value: inputs.fixed },
              { label: "Expected monthly orders", field: "orders", suffix: "", value: inputs.orders },
            ].map((f) => (
              <label key={f.field} className="min-w-0">
                <span className="block text-2xs font-medium uppercase tracking-wide text-slate-400 mb-1">
                  {f.label}
                </span>
                <div className="relative">
                  <IndianRupee
                    size={14}
                    className="absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400"
                  />
                  <input
                    type="number"
                    min="0"
                    step={f.field === "orders" ? "1" : "0.01"}
                    value={f.value}
                    onChange={(e) =>
                      setInputs((prev) => ({ ...prev, [f.field]: e.target.value }))
                    }
                    className="input-field pr-7 pl-7"
                    disabled={calcLoading}
                    aria-label={f.label}
                  />
                  {f.suffix && (
                    <span className="absolute right-2.5 top-1/2 -translate-y-1/2 text-2xs text-slate-400">
                      {f.suffix}
                    </span>
                  )}
                </div>
              </label>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={compute}
              disabled={calcLoading}
              className="btn-primary"
            >
              {calcLoading ? (
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-3 w-3 rounded-full bg-white/80 animate-pulse" />
                  Calculating…
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5">
                  <Calculator size={14} />
                  Calculate break-even
                </span>
              )}
            </button>
            {inputs.aov && inputs.variable && (
              <button
                type="button"
                onClick={() =>
                  setInputs((prev) => ({
                    ...prev,
                    aov: String(actualAov ?? 614.64),
                    variable: "328.00",
                    fixed: "200000",
                    orders: String(actualOrders ?? 1500),
                  }))
                }
                className="btn-ghost"
              >
                Reset to baseline
              </button>
            )}
          </div>

          {result && (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {[
                {
                  label: "Contribution per order",
                  value: cpo ?? null,
                  sub: `INR per order`,
                  fmt: (v: number | null) => formatINR(v),
                },
                {
                  label: "Contribution margin ratio",
                  value: cmr ?? null,
                  sub: "of revenue",
                  fmt: (v: number | null) => (v !== null ? formatPercent(v * 100) : "—"),
                },
                {
                  label: "Break-even orders / month",
                  value: beOrders ?? null,
                  sub: "orders",
                  fmt: (v: number | null) => (v !== null ? formatNumber(v) : reason ?? "—"),
                },
                {
                  label: "Break-even revenue / month",
                  value: beRevenue ?? null,
                  sub: "INR",
                  fmt: (v: number | null) => (v !== null ? formatINR(v) : reason ?? "—"),
                },
              ].map((m) => (
                <div key={m.label} className="card p-4">
                  <p className="text-2xs font-medium uppercase tracking-wide text-slate-400">
                    {m.label}
                  </p>
                  <p className="mt-1 text-lg font-semibold tabular-nums text-ink-900 dark:text-ink-50">
                    {m.fmt(m.value)}
                  </p>
                  <p className="mt-1 text-2xs text-slate-400">{m.sub}</p>
                </div>
              ))}

              {typeof surplusOrders === "number" && typeof surplusRevenue === "number" && (
                <>
                  <div className="card p-4">
                    <p className="text-2xs font-medium uppercase tracking-wide text-slate-400">
                      Expected monthly revenue
                    </p>
                    <p className="mt-1 text-lg font-semibold tabular-nums text-ink-900 dark:text-ink-50">
                      {formatINR(expectedRev)}
                    </p>
                    <p className="mt-1 text-2xs text-slate-400">{actualOrders?.toLocaleString("en-IN") ?? "—"} orders × AOV</p>
                  </div>
                  <div className={`card p-4 ${surplusOrders >= 0 ? "border-emerald-200 bg-emerald-50/40 dark:border-emerald-500/20 dark:bg-emerald-500/10" : "border-red-200 bg-red-50/40 dark:border-red-500/20 dark:bg-red-500/10"}`}>
                    <p className="text-2xs font-medium uppercase tracking-wide text-slate-400">
                      Surplus / shortfall
                    </p>
                    <p className={`mt-1 text-lg font-semibold tabular-nums ${surplusOrders >= 0 ? "text-emerald-700 dark:text-emerald-300" : "text-red-700 dark:text-red-300"}`}>
                      {surplusOrders >= 0 ? (
                        <span className="inline-flex items-center gap-1">
                          <Plus size={14} />
                          {formatNumber(surplusOrders)} orders / {formatINR(surplusRevenue)}
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1">
                          <Minus size={14} />
                          {formatNumber(-surplusOrders)} orders / {formatINR(-surplusRevenue)}
                        </span>
                      )}
                    </p>
                    <p className="mt-1 text-2xs text-slate-400">
                      Expected vs break-even (scenario estimate)
                    </p>
                  </div>
                </>
              )}

              {reason && (
                <div className="col-span-full card border-red-200 bg-red-50/40 p-3 text-xs text-red-700 dark:border-red-500/20 dark:bg-red-500/10 dark:text-red-300">
                  {reason}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </ChartCard>
  );
}
