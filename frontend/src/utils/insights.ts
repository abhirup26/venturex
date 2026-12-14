// Business insights derived from actual API responses with transparent rules.
// No values or statements are hardcoded: every number comes from the payload.

import type {
  CategoriesData,
  CitiesData,
  CustomerSummary,
  KpisData,
  ProfitabilityData,
  TrendData,
} from "@/types/api";
import {
  formatINR,
  formatMonth,
  formatNumber,
  formatPercent,
  pctChange,
} from "@/utils/format";

export interface Insight {
  id: string;
  title: string;
  body: string;
  tone: "positive" | "negative" | "neutral" | "warning";
}

interface InsightsInput {
  kpis: KpisData | null;
  cities: CitiesData | null;
  categories: CategoriesData | null;
  trend: TrendData | null;
  customers: CustomerSummary | null;
  profitability: ProfitabilityData | null;
}

function isCompleteMonth(period: string, end: string): boolean {
  const [year, month] = period.split("-").map(Number);
  if (!year || !month) return false;
  const lastDay = new Date(year, month, 0).getDate();
  const monthEnd = `${period}-${String(lastDay).padStart(2, "0")}`;
  return monthEnd <= end;
}

export function buildInsights({
  kpis,
  cities,
  categories,
  trend,
  customers,
  profitability,
}: InsightsInput): Insight[] {
  const insights: Insight[] = [];

  const topCity = cities?.cities?.[0];
  if (topCity) {
    insights.push({
      id: "top-city",
      title: `Highest revenue city: ${topCity.city}`,
      body: `${topCity.city} generated ${formatINR(topCity.revenue)} (${formatPercent(
        topCity.share_of_revenue_pct,
        2
      )} of city revenue) from ${formatNumber(
        topCity.orders
      )} completed orders, at an average order value of ${formatINR(
        topCity.avg_order_value
      )}.`,
      tone: "neutral",
    });
  }

  const topCategory = categories?.categories?.[0];
  if (topCategory) {
    insights.push({
      id: "top-category",
      title: `Best-performing category: ${topCategory.category}`,
      body: `${topCategory.category} leads with ${formatINR(
        topCategory.revenue
      )} in item revenue (${formatPercent(
        topCategory.share_of_revenue_pct,
        2
      )} of category revenue) across ${formatNumber(
        topCategory.units
      )} units, at a ${formatPercent(topCategory.gross_margin_pct, 2)} gross margin.`,
      tone: "positive",
    });
  }

  if (trend && trend.points.length > 0) {
    const completeMonths = trend.points.filter((point) =>
      isCompleteMonth(point.period, trend.period.end)
    );

    if (completeMonths.length >= 6) {
      const recent = completeMonths.slice(-3);
      const previous = completeMonths.slice(-6, -3);
      const recentRevenue = recent.reduce((sum, point) => sum + point.revenue, 0);
      const previousRevenue = previous.reduce((sum, point) => sum + point.revenue, 0);
      const change = pctChange(recentRevenue, previousRevenue);

      if (change !== null) {
        insights.push({
          id: "momentum",
          title: `Revenue momentum: ${change >= 0 ? "growing" : "declining"}`,
          body: `${formatMonth(recent[0].period)}–${formatMonth(
            recent[recent.length - 1].period
          )} revenue was ${formatINR(recentRevenue)}, ${
            change >= 0 ? "up" : "down"
          } ${formatPercent(Math.abs(change), 1)} versus ${formatINR(
            previousRevenue
          )} in ${formatMonth(previous[0].period)}–${formatMonth(
            previous[previous.length - 1].period
          )}. The last month is excluded while it is still incomplete.`,
          tone: change >= 0 ? "positive" : "negative",
        });
      }

      const latest = completeMonths[completeMonths.length - 1];
      const prior = completeMonths.slice(-4, -1);
      const priorAov =
        prior.length > 0
          ? prior.reduce((sum, point) => sum + (point.avg_order_value ?? 0), 0) /
            prior.length
          : null;
      const aovChange = pctChange(latest.avg_order_value, priorAov);

      if (aovChange !== null) {
        insights.push({
          id: "aov",
          title: `Average order value ${
            aovChange >= 0 ? "improved" : "softened"
          } in ${formatMonth(latest.period)}`,
          body: `AOV was ${formatINR(
            latest.avg_order_value
          )} in ${formatMonth(latest.period)}, ${
            aovChange >= 0 ? "up" : "down"
          } ${formatPercent(Math.abs(aovChange), 1)} against the prior three-month average of ${formatINR(
            priorAov
          )}.`,
          tone: aovChange >= 0 ? "positive" : "negative",
        });
      }
    }
  }

  const retention = kpis?.kpis.find((kpi) => kpi.id === "retention_rate");
  if (retention && !retention.available) {
    insights.push({
      id: "retention",
      title: "Retention is not measurable yet",
      body: `${
        retention.note ?? "No previous window is available."
      } Retention needs a comparable prior period in the dataset; the API reports it as null instead of inventing a value.`,
      tone: "warning",
    });
  } else if (retention && retention.value !== null) {
    const halves = kpis?.comparison?.basis === "window_halves";
    insights.push({
      id: "retention",
      title: `Retention rate: ${formatPercent(retention.value, 2)}`,
      body: halves
        ? `${formatPercent(
            retention.value,
            2
          )} of customers active in the first half of the period ordered again in the second half. The dataset has no earlier window to compare against.`
        : `${formatPercent(
            retention.value,
            2
          )} of customers active in the previous window also ordered in the current window.`,
      tone: retention.value >= 50 ? "positive" : "warning",
    });
  }

  if (profitability?.expense_data_status === "unavailable") {
    const grossMargin = kpis?.kpis.find((kpi) => kpi.id === "gross_margin");
    insights.push({
      id: "net-profit",
      title: "Net profit is not reported for this period",
      body: `Operating-expense records do not overlap the selected window, so the API returns net profit as null. Gross margin is ${formatPercent(
        grossMargin?.value ?? null,
        2
      )}${
        customers
          ? ` and repeat purchase rate is ${formatPercent(
              customers.repeat_purchase_rate_pct,
              2
            )}`
          : ""
      }.`,
      tone: "warning",
    });
  }

  return insights;
}
