import { getJson, postJson } from "@/services/api";

export type DIParams = Record<string, unknown>;

function path(suffix: string) {
  return `/decision-intelligence/${suffix}`;
}

export function fetchOpportunities(params: DIParams, signal?: AbortSignal) {
  return getJson<any>(path("opportunities"), params, signal);
}

export function fetchSmartRecommendations(params: DIParams, signal?: AbortSignal) {
  return getJson<any>(path("recommendations"), params, signal);
}

export function fetchDataQuality(params: DIParams, signal?: AbortSignal) {
  return getJson<any>(path("data-quality"), params, signal);
}

export function runWhatIf(params: DIParams, body: Record<string, unknown>, signal?: AbortSignal) {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      query.set(key, String(value));
    }
  });
  const suffix = query.toString() ? `${path("what-if")}?${query.toString()}` : path("what-if");
  return postJson<any>(suffix, body, signal);
}
