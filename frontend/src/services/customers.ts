// Endpoint wrappers for the Part 6 customer intelligence APIs.

import { getJson, http } from "@/services/api";
import type { ApiEnvelope } from "@/types/api";
import type { ApiParams, FilterState } from "@/types/api";
import type {
  ChurnRiskData,
  ClvData,
  CohortData,
  CustomerNote,
  CustomerProfile,
  CustomerSummaryData,
  CustomerTag,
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

export async function updateCustomerProfile(
  customerId: string,
  payload: { name: string; email: string; city_id: number },
  signal?: AbortSignal
): Promise<CustomerProfile> {
  const response = await http.patch<ApiEnvelope<CustomerProfile>>(
    `/customers/${encodeURIComponent(customerId)}`,
    payload,
    { signal, headers: { "Content-Type": "application/json" } }
  );
  return response.data.data;
}

export async function addCustomerNote(
  customerId: string,
  author: string,
  note: string,
  signal?: AbortSignal
): Promise<{ note: CustomerNote; notes: CustomerNote[] }> {
  const response = await http.post<ApiEnvelope<{ note: CustomerNote; notes: CustomerNote[] }>>(
    `/customers/${encodeURIComponent(customerId)}/notes`,
    { author, note },
    { signal, headers: { "Content-Type": "application/json" } }
  );
  return response.data.data;
}

export async function deleteCustomerNote(
  customerId: string,
  noteId: number,
  signal?: AbortSignal
): Promise<{ notes: CustomerNote[] }> {
  const response = await http.delete<ApiEnvelope<{ notes: CustomerNote[] }>>(
    `/customers/${encodeURIComponent(customerId)}/notes/${noteId}`,
    { signal }
  );
  return response.data.data;
}

export async function addCustomerTag(
  customerId: string,
  tag: string,
  signal?: AbortSignal
): Promise<{ tag: CustomerTag; tags: CustomerTag[] }> {
  const response = await http.post<ApiEnvelope<{ tag: CustomerTag; tags: CustomerTag[] }>>(
    `/customers/${encodeURIComponent(customerId)}/tags`,
    { tag },
    { signal, headers: { "Content-Type": "application/json" } }
  );
  return response.data.data;
}

export async function deleteCustomerTag(
  customerId: string,
  tagId: number,
  signal?: AbortSignal
): Promise<{ tags: CustomerTag[] }> {
  const response = await http.delete<ApiEnvelope<{ tags: CustomerTag[] }>>(
    `/customers/${encodeURIComponent(customerId)}/tags/${tagId}`,
    { signal }
  );
  return response.data.data;
}

export function fetchCustomerProfile(
  customerId: string,
  params: ApiParams,
  signal?: AbortSignal
): Promise<CustomerProfile> {
  return getJson<CustomerProfile>(`/customers/${encodeURIComponent(customerId)}`, params, signal);
}
