// Endpoint wrappers for the Part 7 marketing intelligence APIs.

import { getJson } from "@/services/api";
import type { ApiParams, FilterState } from "@/types/api";
import type {
  CustomerSegmentsData,
  MarketingSummaryData,
  RoiData,
} from "@/types/marketing";

export function toMarketingParams(filters: FilterState): ApiParams {
  const params: ApiParams = {};
  if (filters.startDate) params.start_date = filters.startDate;
  if (filters.endDate) params.end_date = filters.endDate;
  if (filters.cityId) params.city_id = Number(filters.cityId);
  if (filters.orderStatus) params.order_status = filters.orderStatus;
  return params;
}

export function fetchMarketingSummary(
  params: ApiParams,
  signal?: AbortSignal
): Promise<MarketingSummaryData> {
  return getJson<MarketingSummaryData>("/marketing/summary", params, signal);
}

export function fetchMarketingRoi(
  params: ApiParams,
  signal?: AbortSignal
): Promise<RoiData> {
  return getJson<RoiData>("/marketing/roi", params, signal);
}

export function fetchCustomerSegments(
  params: ApiParams,
  signal?: AbortSignal
): Promise<CustomerSegmentsData> {
  return getJson<CustomerSegmentsData>(
    "/marketing/customer-segments",
    params,
    signal
  );
}
