// Endpoint wrappers used by the overview dashboard.

import { getJson } from "@/services/api";
import type {
  ApiParams,
  CategoriesData,
  CitiesData,
  CitiesOptionsData,
  CustomerSummary,
  FilterState,
  KpisData,
  ProfitabilityData,
  TrendData,
} from "@/types/api";

export function toApiParams(filters: FilterState): ApiParams {
  const params: ApiParams = {};
  if (filters.startDate) params.start_date = filters.startDate;
  if (filters.endDate) params.end_date = filters.endDate;
  if (filters.cityId) params.city_id = Number(filters.cityId);
  return params;
}

export function fetchKpis(
  params: ApiParams,
  signal?: AbortSignal
): Promise<KpisData> {
  return getJson<KpisData>("/overview/kpis", params, signal);
}

export function fetchRevenueTrend(
  params: ApiParams,
  signal?: AbortSignal
): Promise<TrendData> {
  return getJson<TrendData>("/overview/revenue-trend", params, signal);
}

export function fetchCityPerformance(
  params: ApiParams,
  signal?: AbortSignal
): Promise<CitiesData> {
  return getJson<CitiesData>("/overview/city-performance", params, signal);
}

export function fetchCategoryPerformance(
  params: ApiParams,
  signal?: AbortSignal
): Promise<CategoriesData> {
  return getJson<CategoriesData>("/overview/category-performance", params, signal);
}

export function fetchCustomerSummary(
  params: ApiParams,
  signal?: AbortSignal
): Promise<CustomerSummary> {
  return getJson<CustomerSummary>("/customers/summary", params, signal);
}

export function fetchProfitability(
  params: ApiParams,
  signal?: AbortSignal
): Promise<ProfitabilityData> {
  return getJson<ProfitabilityData>("/finance/profitability", params, signal);
}

export function fetchCities(): Promise<CitiesOptionsData> {
  return getJson<CitiesOptionsData>("/cities");
}
