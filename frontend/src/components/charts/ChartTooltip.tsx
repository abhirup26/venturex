import { useChartTheme } from "@/components/charts/chartTheme";

interface TooltipEntry {
  name?: string;
  value?: number | string;
  color?: string;
  dataKey?: string | number;
}

interface ChartTooltipProps {
  active?: boolean;
  payload?: TooltipEntry[];
  label?: string | number;
  formatter?: (value: number) => string;
}

export function ChartTooltip({
  active,
  payload,
  label,
  formatter = (value) => String(value),
}: ChartTooltipProps) {
  const theme = useChartTheme();

  if (!active || !payload || payload.length === 0) return null;

  return (
    <div
      className="chart-tooltip min-w-[132px] rounded-lg border px-3 py-2 shadow-pop"
      style={{
        borderColor: theme.tooltipBorder,
        backgroundColor: theme.tooltipSurface,
        boxShadow: theme.tooltipShadow,
      }}
    >
      {label !== undefined && (
        <p
          className="mb-1 text-2xs font-semibold uppercase tracking-wide"
          style={{ color: theme.tooltipMuted }}
        >
          {label}
        </p>
      )}
      <div className="space-y-1">
        {payload.map((entry, index) => (
          <div
            key={`${entry.dataKey ?? index}`}
            className="flex items-center justify-between gap-5 text-xs"
          >
            <span className="flex items-center gap-1.5" style={{ color: theme.tooltipMuted }}>
              <span
                className="h-1.5 w-1.5 rounded-full"
                style={{ backgroundColor: entry.color ?? "#2563eb" }}
              />
              {entry.name}
            </span>
            <span
              className="font-semibold tabular-nums tracking-tight"
              style={{ color: theme.tooltipText }}
            >
              {typeof entry.value === "number" ? formatter(entry.value) : entry.value}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}