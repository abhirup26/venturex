// Shared presentation helpers for the Customer Intelligence page.

export const SEGMENT_COLORS: Record<string, string> = {
  Champions: "#1d4ed8",
  "Loyal Customers": "#2563eb",
  "Potential Loyalists": "#3b82f6",
  "New Customers": "#38bdf8",
  "Promising Customers": "#22d3ee",
  "Need Attention": "#f59e0b",
  "At Risk": "#f97316",
  "Cannot Lose Them": "#dc2626",
  "Lost Customers": "#94a3b8",
};

export const SEGMENT_LABELS: Record<string, string> = {
  Champions: "Champions",
  "Loyal Customers": "Loyal",
  "Potential Loyalists": "Potential loyalists",
  "New Customers": "New",
  "Promising Customers": "Promising",
  "Need Attention": "Need attention",
  "At Risk": "At risk",
  "Cannot Lose Them": "Cannot lose them",
  "Lost Customers": "Lost",
};

export function segmentColor(segment: string | null | undefined): string {
  if (!segment) return "#cbd5e1";
  return SEGMENT_COLORS[segment] ?? "#64748b";
}

export const RISK_STYLES: Record<string, string> = {
  Low: "bg-emerald-50 text-emerald-700 border-emerald-100",
  Medium: "bg-amber-50 text-amber-700 border-amber-100",
  High: "bg-red-50 text-red-700 border-red-100",
};

export const RISK_COLORS: Record<string, string> = {
  Low: "#059669",
  Medium: "#d97706",
  High: "#dc2626",
};

export function riskStyle(level: string | null | undefined): string {
  if (!level) return "bg-slate-50 text-slate-500 border-line";
  return RISK_STYLES[level] ?? "bg-slate-50 text-slate-500 border-line";
}

export const RECOMMENDATION_TONES: Record<string, string> = {
  positive: "border-emerald-100 bg-emerald-50/40",
  warning: "border-amber-100 bg-amber-50/40",
  negative: "border-red-100 bg-red-50/40",
  neutral: "border-line bg-white",
};

export function heatColor(value: number | null): string {
  if (value === null) return "transparent";
  const ratio = Math.max(0, Math.min(value, 100)) / 100;
  // Solid blue ramp: light at low retention, saturated at high retention.
  const alpha = 0.06 + ratio * 0.82;
  return `rgba(37, 99, 235, ${alpha.toFixed(3)})`;
}

export function heatTextColor(value: number | null): string {
  if (value === null) return "#94a3b8";
  return value >= 55 ? "#ffffff" : "#0f172a";
}
