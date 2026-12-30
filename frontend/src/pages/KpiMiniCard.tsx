import { useAnimatedNumber } from "@/hooks/useAnimatedNumber";

export function KpiMiniCard({
  label,
  value,
  color,
}: {
  label: string;
  value: number | string;
  color: string;
}) {
  const numericValue = Number(value);
  const isNumeric = value !== "" && Number.isFinite(numericValue);
  const animated = useAnimatedNumber(isNumeric ? numericValue : null);
  const display = isNumeric
    ? Math.abs(numericValue) >= 1
      ? Math.round(animated ?? numericValue).toLocaleString("en-IN")
      : (animated ?? numericValue).toFixed(2)
    : value;

  return (
    <div className="rounded-xl border border-line bg-surface p-3 transition-colors hover:border-blue-300/60 dark:hover:border-blue-500/40">
      <p className="text-2xs font-medium text-slate-500 dark:text-slate-400">{label}</p>
      <p className={`mt-1 text-lg font-semibold tabular-nums ${color}`}>{display}</p>
    </div>
  );
}
