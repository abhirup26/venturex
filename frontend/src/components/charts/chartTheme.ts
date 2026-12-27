import { useContext } from "react";

import { ThemeContext } from "@/context/theme-context";

/** Colours every chart should use, resolved for the active theme. */
export interface ChartTheme {
  grid: string;
  axis: string;
  cursor: string;
  tooltipBorder: string;
  tooltipSurface: string;
  tooltipText: string;
  tooltipMuted: string;
  tooltipTip: string;
  tooltipShadow: string;
}

export function useChartTheme(): ChartTheme {
  // Fall back to the light palette when no provider is mounted (for example a
  // component rendered outside App in a test) so charts never crash.
  const context = useContext(ThemeContext);
  const theme = context?.theme ?? "light";
  const dark = theme === "dark";

  return {
    grid: dark ? "rgba(148, 163, 184, 0.16)" : "#eef2f7",
    axis: dark ? "#94a3b8" : "#64748b",
    cursor: dark ? "rgba(148, 163, 184, 0.18)" : "#cbd5e1",
    tooltipBorder: dark ? "rgba(148, 163, 184, 0.18)" : "#e5e9f2",
    tooltipSurface: dark ? "#16203a" : "#ffffff",
    tooltipText: dark ? "#e2e8f0" : "#0f172a",
    tooltipMuted: dark ? "#94a3b8" : "#64748b",
    tooltipTip: dark ? "#111a2b" : "#ffffff",
    tooltipShadow: dark
      ? "0 12px 32px -8px rgba(0, 0, 0, 0.55)"
      : "0 12px 32px -8px rgba(15, 23, 42, 0.18)",
  };
}