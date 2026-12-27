import { getJson } from "@/services/api";

export type BIParams = Record<string, unknown>;

function path(suffix: string) {
  return `/business-intelligence/${suffix}`;
}

export function fetchInsights(params: BIParams, signal?: AbortSignal) {
  return getJson<any>(path("insights"), params, signal);
}
export function fetchProfitability(params: BIParams, signal?: AbortSignal) {
  return getJson<any>(path("profitability"), params, signal);
}
export function fetchClv(params: BIParams, signal?: AbortSignal) {
  return getJson<any>(path("clv"), params, signal);
}
export function fetchMarketingRoi(params: BIParams, signal?: AbortSignal) {
  return getJson<any>(path("marketing-roi"), params, signal);
}
export function fetchComparisons(params: BIParams, signal?: AbortSignal) {
  return getJson<any>(path("comparisons"), params, signal);
}
export function fetchAlerts(params: BIParams, signal?: AbortSignal) {
  return getJson<any>(path("alerts"), params, signal);
}
export function fetchExecutiveSummary(params: BIParams, signal?: AbortSignal) {
  return getJson<any>(path("executive-summary"), params, signal);
}
