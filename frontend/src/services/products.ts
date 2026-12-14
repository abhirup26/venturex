// Endpoint wrappers for the Part 7 product performance APIs.

import { getJson } from "@/services/api";
import type { ApiParams, FilterState } from "@/types/api";
import type {
  ClassificationData,
  ProductSummaryData,
  ProductTopData,
  ProfitabilityData,
  TrendsData,
} from "@/types/products";

export function toProductParams(filters: FilterState): ApiParams {
  const params: ApiParams = {};
  if (filters.startDate) params.start_date = filters.startDate;
  if (filters.endDate) params.end_date = filters.endDate;
  if (filters.cityId) params.city_id = Number(filters.cityId);
  if (filters.category) params.category = filters.category;
  if (filters.orderStatus) params.order_status = filters.orderStatus;
  return params;
}

export function fetchProductSummary(
  params: ApiParams,
  signal?: AbortSignal
): Promise<ProductSummaryData> {
  return getJson<ProductSummaryData>("/products/summary", params, signal);
}

export function fetchProductTop(
  params: ApiParams,
  sort: string,
  limit: number,
  signal?: AbortSignal
): Promise<ProductTopData> {
  return getJson<ProductTopData>(
    "/products/top",
    { ...params, sort, limit },
    signal
  );
}

export function fetchProfitability(
  params: ApiParams,
  sort: string,
  limit: number,
  signal?: AbortSignal
): Promise<ProfitabilityData> {
  return getJson<ProfitabilityData>(
    "/products/profitability",
    { ...params, sort, limit },
    signal
  );
}

export function fetchClassification(
  params: ApiParams,
  signal?: AbortSignal
): Promise<ClassificationData> {
  return getJson<ClassificationData>("/products/classification", params, signal);
}

export function fetchProductTrends(
  params: ApiParams,
  signal?: AbortSignal
): Promise<TrendsData> {
  return getJson<TrendsData>("/products/trends", params, signal);
}
