import { useCallback, useMemo } from "react";
import { RefreshCw, RotateCcw, Info, AlertTriangle } from "lucide-react";
import type { LucideIcon } from "lucide-react";

import type { ScoreWeights } from "@/services/market";
import { MARKET_FACTORS, FACTOR_LABELS, FACTOR_DESCRIPTIONS, FACTOR_SOURCE } from "@/utils/marketFactors";
import { SliderField } from "@/components/common/SliderField";
import { ChartCard } from "@/components/charts/ChartCard";
import { formatNumber } from "@/utils/format";

interface ScoringControlsProps {
  weights: ScoreWeights;
  onWeightsChange: (weights: ScoreWeights) => void;
  onReset: () => void;
  onRecalc: () => void;
  recalcLoading: boolean;
}

function InfoChip({ Icon, children }: { Icon: LucideIcon; children: React.ReactNode }) {
  return (
    <span className="inline-flex items-start gap-1.5 rounded border border-slate-200 bg-slate-50 px-2 py-1 text-2xs leading-relaxed text-slate-600 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-300">
      <span className="mt-0.5 text-slate-400">
        <Icon size={11} />
      </span>
      <span>{children}</span>
    </span>
  );
}

export function ScoringControls({
  weights,
  onWeightsChange,
  onReset,
  onRecalc,
  recalcLoading,
}: ScoringControlsProps) {
  const handleSliderChange = useCallback(
    (key: keyof ScoreWeights, value: number) => {
      onWeightsChange({ ...weights, [key]: value });
    },
    [weights, onWeightsChange],
  );

  const total = useMemo(() => {
    return Object.values(weights).reduce((a, b) => a + b, 0);
  }, [weights]);

  const isWeightsOk = Math.abs(total - 100) < 0.5;

  return (
    <ChartCard
      title="Opportunity scoring controls"
      subtitle="Adjust the weight of each factor. Weights must total 100% to re-calculate scores."
      footer={
        <span className="flex items-center gap-2">
          <InfoChip Icon={Info}>
            Each factor is min-max normalized to 0–100 across the 10 cities, multiplied by its
            weight, and averaged. Negative factors (competition, delivery cost) are inverted so
            lower values improve the score.
          </InfoChip>
        </span>
      }
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2 pb-1">
          <span className="text-sm font-medium text-ink-900">Factor weights</span>
          <span
            className={[
              "text-xs font-medium",
              isWeightsOk
                ? "text-emerald-700 bg-emerald-50 border border-emerald-200 dark:border-emerald-500/20 dark:bg-emerald-500/10 dark:text-emerald-300"
                : "text-red-700 bg-red-50 border border-red-200 dark:border-red-500/20 dark:bg-red-500/10 dark:text-red-300",
            ].join(" ")}
          >
            Total: {formatNumber(total)}%
            {!isWeightsOk ? " (must be 100%)" : ""}
          </span>
          <button
            type="button"
            onClick={onReset}
            disabled={recalcLoading}
            className="btn-ghost text-xs"
          >
            <RotateCcw size={13} className={recalcLoading ? "animate-spin" : ""} />
            Reset defaults
          </button>
          <button
            type="button"
            onClick={onRecalc}
            disabled={!isWeightsOk || recalcLoading}
            className="btn-primary text-xs"
          >
            <RefreshCw
              size={13}
              className={`mr-1 ${recalcLoading ? "animate-spin" : ""}`}
            />
            Recalculate
          </button>
        </div>

        <div className="space-y-3">
          {MARKET_FACTORS.map((factor) => {
            const value = weights[factor.key];
            const isNegative = factor.negative;
            return (
              <div key={factor.key} className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    {isNegative && (
                      <span className="flex h-5 w-5 items-center justify-center rounded-full bg-rose-50 text-rose-600 dark:bg-rose-500/10 dark:text-rose-400">
                        <AlertTriangle size={11} />
                      </span>
                    )}
                    <span className="text-sm text-ink-900">{FACTOR_LABELS[factor.key]}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs tabular-nums text-slate-500 dark:text-slate-400">{value}%</span>
                    {isNegative && (
                      <span className="text-2xs text-rose-500 dark:text-rose-400">lower is better</span>
                    )}
                  </div>
                </div>
                <SliderField
                  value={value}
                  min={0}
                  max={100}
                  step={1}
                  onChange={(v) => handleSliderChange(factor.key, v)}
                  disabled={!isWeightsOk && value === 0}
                  negative={isNegative}
                />
                <p className="text-2xs leading-relaxed text-slate-400 pl-1">
                  {FACTOR_DESCRIPTIONS[factor.key]}
                  {FACTOR_SOURCE[factor.key] ? ` — ${FACTOR_SOURCE[factor.key]}` : ""}
                </p>
              </div>
            );
          })}
        </div>

        <div className="rounded-lg border border-amber-200 bg-amber-50/60 p-3 text-xs text-amber-800 dark:border-amber-500/20 dark:bg-amber-500/10 dark:text-amber-300">
          <span className="flex items-center gap-1.5 font-medium">
            <AlertTriangle size={13} className="text-amber-600 dark:text-amber-400" />
            Provisional score — not a market-size estimate
          </span>
          <p className="mt-1 leading-relaxed">
            Demand and revenue potential use the city's seeded population_estimate. Competition
            intensity counts seeded DEMO competitor records plus any user-imported competitors.
            Contribution margin is computed from real orders data. No external market-size figures
            are invented; import market research to add verified market data.
          </p>
        </div>
      </div>
    </ChartCard>
  );
}
