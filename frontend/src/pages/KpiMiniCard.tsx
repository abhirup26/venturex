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

  return (
    <div className="rounded-lg border border-line bg-white p-3">
      <p className="text-2xs font-medium text-slate-500">{label}</p>
      <p className={`mt-1 text-lg font-semibold tabular-nums ${color}`}>{isNaN(numericValue) ? value : numericValue}</p>
    </div>
  );
}
