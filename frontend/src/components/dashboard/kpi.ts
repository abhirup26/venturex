import type { LucideIcon } from "lucide-react";

import type { Kpi } from "@/types/api";

export interface KpiCardSpec {
  kpi: Kpi;
  icon: LucideIcon;
  hint: string;
}

/** Build one KPI payload; percent KPIs get a "%" suffix automatically. */
export function makeKpi(
  id: string,
  label: string,
  value: number | null,
  format: Kpi["format"],
  note: string | null = null
): Kpi {
  return {
    id,
    label,
    value,
    format,
    suffix: format === "percent" ? "%" : null,
    available: value !== null,
    note,
  };
}
