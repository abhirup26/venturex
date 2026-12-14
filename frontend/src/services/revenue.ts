// Endpoint wrappers for the Part 5 revenue analytics APIs.

import { getJson, http } from "@/services/api";
import type { ApiParams, FilterState } from "@/types/api";
import type {
  CategoryRevenueData,
  CategoryTrendData,
  CityRevenueData,
  DailyData,
  GrowthData,
  HourData,
  InsightsData,
  MonthlyData,
  RevenueSummary,
  WeekdayData,
  WeeklyData,
} from "@/types/revenue";

export function toRevenueParams(filters: FilterState): ApiParams {
  const params: ApiParams = {};
  if (filters.startDate) params.start_date = filters.startDate;
  if (filters.endDate) params.end_date = filters.endDate;
  if (filters.cityId) params.city_id = Number(filters.cityId);
  if (filters.category) params.category = filters.category;
  if (filters.orderStatus) params.order_status = filters.orderStatus;
  return params;
}

export function fetchRevenueSummary(
  params: ApiParams,
  signal?: AbortSignal
): Promise<RevenueSummary> {
  return getJson<RevenueSummary>("/revenue/summary", params, signal);
}

export function fetchDailyRevenue(
  params: ApiParams,
  signal?: AbortSignal
): Promise<DailyData> {
  return getJson<DailyData>("/revenue/daily", params, signal);
}

export function fetchWeeklyRevenue(
  params: ApiParams,
  signal?: AbortSignal
): Promise<WeeklyData> {
  return getJson<WeeklyData>("/revenue/weekly", params, signal);
}

export function fetchMonthlyRevenue(
  params: ApiParams,
  signal?: AbortSignal
): Promise<MonthlyData> {
  return getJson<MonthlyData>("/revenue/monthly", params, signal);
}

export function fetchRevenueGrowth(
  params: ApiParams,
  signal?: AbortSignal
): Promise<GrowthData> {
  return getJson<GrowthData>("/revenue/growth", params, signal);
}

export function fetchRevenueByCity(
  params: ApiParams,
  signal?: AbortSignal
): Promise<CityRevenueData> {
  return getJson<CityRevenueData>("/revenue/by-city", params, signal);
}

export function fetchRevenueByCategory(
  params: ApiParams,
  signal?: AbortSignal
): Promise<CategoryRevenueData> {
  return getJson<CategoryRevenueData>("/revenue/by-category", params, signal);
}

export function fetchCategoryTrend(
  params: ApiParams,
  signal?: AbortSignal
): Promise<CategoryTrendData> {
  return getJson<CategoryTrendData>(
    "/revenue/by-category/trend",
    params,
    signal
  );
}

export function fetchRevenueByWeekday(
  params: ApiParams,
  signal?: AbortSignal
): Promise<WeekdayData> {
  return getJson<WeekdayData>("/revenue/by-weekday", params, signal);
}

export function fetchRevenueByHour(
  params: ApiParams,
  signal?: AbortSignal
): Promise<HourData> {
  return getJson<HourData>("/revenue/by-hour", params, signal);
}

export function fetchRevenueInsights(
  params: ApiParams,
  signal?: AbortSignal
): Promise<InsightsData> {
  return getJson<InsightsData>("/revenue/insights", params, signal);
}

export async function downloadRevenueCsv(filters: FilterState): Promise<string> {
  const params = toRevenueParams(filters);
  const response = await http.get("/revenue/export", {
    params,
    responseType: "blob",
  });
  const disposition = response.headers["content-disposition"] as
    | string
    | undefined;
  const match = disposition?.match(/filename="?([^";]+)"?/);
  const filename = match?.[1] ?? "venturex-revenue.csv";
  const url = URL.createObjectURL(response.data as Blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
  return filename;
}
