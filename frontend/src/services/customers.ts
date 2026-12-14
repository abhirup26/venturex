// Endpoint wrappers for the Part 6 customer intelligence APIs.

import { getJson } from "@/services/api";
import type { ApiParams, FilterState } from "@/types/api";
import type {
  ChurnRiskData,
  ClvData,
  CohortData,
  CustomerProfile,
  CustomerSummaryData,
  DirectoryData,
  RecommendationsData,
  RfmData,
} from "@/types/customers";

export function toCustomerParams(filters: FilterState): ApiParams {
  const params: ApiParams = {};
  if (filters.startDate) params.start_date = filters.startDate;
  if (filters.endDate) params.end_date = filters.endDate;
  if (filters.cityId) params.city_id = Number(filters.cityId);
  return params;
}

export interface DirectoryQuery {
  page: number;
  limit: number;
  search: string;
  segment: string;
  sort: string;
}

export function fetchCustomerSummary(
  params: ApiParams,
  signal?: AbortSignal
): Promise<CustomerSummaryData> {
  return getJson<CustomerSummaryData>("/customers/summary", params, signal);
}

export function fetchRfm(
  params: ApiParams,
  signal?: AbortSignal
): Promise<RfmData> {
  return getJson<RfmData>("/customers/rfm", params, signal);
}

export function fetchCohorts(
  params: ApiParams,
  signal?: AbortSignal
): Promise<CohortData> {
  return getJson<CohortData>("/customers/cohorts", params, signal);
}

export function fetchClv(
  params: ApiParams,
  signal?: AbortSignal
): Promise<ClvData> {
  return getJson<ClvData>("/customers/clv", params, signal);
}

export function fetchChurnRisk(
  params: ApiParams,
  signal?: AbortSignal
): Promise<ChurnRiskData> {
  return getJson<ChurnRiskData>("/customers/churn-risk", params, signal);
}

export function fetchRecommendations(
  params: ApiParams,
  signal?: AbortSignal
): Promise<RecommendationsData> {
  return getJson<RecommendationsData>("/customers/recommendations", params, signal);
}

export function fetchCustomerDirectory(
  params: ApiParams,
  query: DirectoryQuery,
  signal?: AbortSignal
): Promise<DirectoryData> {
  const request: ApiParams = { ...params, page: query.page, limit: query.limit, sort: query.sort };
  if (query.search.trim()) request.q = query.search.trim();
  if (query.segment) request.rfm_segment = query.segment;
  return getJson<DirectoryData>("/customers", request, signal);
}

export function fetchCustomerProfile(
  customerId: string,
  params: ApiParams,
  signal?: AbortSignal
): Promise<CustomerProfile> {
  return getJson<CustomerProfile>(`/customers/${encodeURIComponent(customerId)}`, params, signal);
}
