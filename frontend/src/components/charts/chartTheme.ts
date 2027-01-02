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
  primary: string;
  secondary: string;
  palette: string[];
}

/** Shared motion settings for chart series: short, consistent and non-looping. */
export const CHART_ANIMATION = {
  isAnimationActive: true,
  animationDuration: 450,
  animationEasing: "ease-out" as const,
};

export function useChartTheme(): ChartTheme {
  // Fall back to the light palette when no provider is mounted (for example a
  // component rendered outside App in a test) so charts never crash.
  const context = useContext(ThemeContext);
  const theme = context?.theme ?? "light";
  const dark = theme === "dark";

  return {
    grid: dark ? "rgba(148, 163, 184, 0.14)" : "#e5eaf1",
    axis: dark ? "#94a3b8" : "#64748b",
    cursor: dark ? "rgba(148, 163, 184, 0.16)" : "#e5eaf1",
    tooltipBorder: dark ? "#253449" : "#e5eaf1",
    tooltipSurface: dark ? "#19263a" : "#ffffff",
    tooltipText: dark ? "#f1f5f9" : "#172033",
    tooltipMuted: dark ? "#94a3b8" : "#64748b",
    tooltipTip: dark ? "#111c2e" : "#ffffff",
    tooltipShadow: dark
      ? "0 16px 40px -12px rgba(0, 0, 0, 0.55)"
      : "0 12px 32px -10px rgba(23, 32, 51, 0.18)",
    primary: dark ? "#818cf8" : "#6366f1",
    secondary: dark ? "#a5b4fc" : "#a5b4fc",
    palette: dark
      ? ["#818cf8", "#a5b4fc", "#38bdf8", "#34d399", "#fbbf24", "#f472b6", "#fb923c", "#94a3b8"]
      : ["#6366f1", "#818cf8", "#a5b4fc", "#0ea5e9", "#10b981", "#f59e0b", "#ec4899", "#64748b"],
  };
}
