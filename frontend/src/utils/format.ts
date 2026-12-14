// Number, currency and date formatting helpers (Indian locale).

import type { Kpi } from "@/types/api";

const inr = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 2,
});

const inrCompact = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  notation: "compact",
  maximumFractionDigits: 2,
});

const number = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });

export function formatINR(
  value: number | null | undefined,
  options: { compact?: boolean } = {}
): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return options.compact ? inrCompact.format(value) : inr.format(value);
}

function trim(value: number): string {
  return String(Number(value.toFixed(2)));
}

export function formatINRShort(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  if (Math.abs(value) >= 10000000) return `₹${trim(value / 10000000)}Cr`;
  if (Math.abs(value) >= 100000) return `₹${trim(value / 100000)}L`;
  if (Math.abs(value) >= 1000) return `₹${trim(value / 1000)}K`;
  return `₹${trim(value)}`;
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return number.format(value);
}

export function formatPercent(
  value: number | null | undefined,
  digits = 1
): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${value.toFixed(digits)}%`;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(`${iso}T00:00:00`);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

export function formatMonth(period: string): string {
  const [year, month] = period.split("-");
  if (!year || !month) return period;
  const date = new Date(Number(year), Number(month) - 1, 1);
  return date.toLocaleDateString("en-IN", { month: "short", year: "2-digit" });
}

export function formatDateRange(start?: string, end?: string): string {
  if (!start || !end) return "All available data";
  return `${formatDate(start)} – ${formatDate(end)}`;
}

/**
 * Short note for a trend whose final month has not finished yet, so its last
 * point covers fewer days than the months before it. Null when the window ends
 * on a complete month.
 */
export function incompleteMonthNote(
  points: { period: string }[],
  periodEnd?: string
): string | null {
  if (!periodEnd || points.length === 0) return null;
  const last = points[points.length - 1].period;
  if (last !== periodEnd.slice(0, 7)) return null;
  const [year, month] = last.split("-").map(Number);
  const lastDay = new Date(year, month, 0).getDate();
  if (Number(periodEnd.slice(8, 10)) >= lastDay) return null;
  return `${formatMonth(last)} is still in progress (data through ${formatDate(
    periodEnd
  )}), so the last point is not comparable with a full month.`;
}

export function pctChange(
  current: number | null | undefined,
  previous: number | null | undefined
): number | null {
  if (
    current === null ||
    current === undefined ||
    previous === null ||
    previous === undefined ||
    previous === 0
  ) {
    return null;
  }
  return ((current - previous) / previous) * 100;
}

export function formatKpiValue(kpi: Kpi): string {
  if (!kpi.available || kpi.value === null) return "—";
  if (kpi.format === "currency") return formatINR(kpi.value, { compact: true });
  if (kpi.format === "percent") {
    return `${kpi.value.toFixed(2)}${kpi.suffix ?? "%"}`;
  }
  return formatNumber(kpi.value);
}

export function formatDelta(value: number | null): string {
  if (value === null) return "—";
  return `${value >= 0 ? "+" : ""}${value.toFixed(1)}%`;
}
