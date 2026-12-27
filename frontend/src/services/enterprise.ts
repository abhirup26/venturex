import { getJson, http, postJson } from "@/services/api";

export type EnterpriseParams = Record<string, unknown>;

function path(suffix: string) {
  return `/enterprise/${suffix}`;
}

export function fetchCommandCenter(params: EnterpriseParams, signal?: AbortSignal) {
  return getJson<any>(path("command-center"), params, signal);
}

export function fetchEnterpriseDecisions(params: EnterpriseParams, signal?: AbortSignal) {
  return getJson<any>(path("decisions"), params, signal);
}

export function fetchEnterpriseForecasts(horizonDays: number, signal?: AbortSignal) {
  return getJson<any>(path("forecasts"), { horizon_days: horizonDays }, signal);
}

export function fetchEnterpriseAlerts(params: EnterpriseParams, signal?: AbortSignal) {
  return getJson<any>(path("alerts"), params, signal);
}

export function fetchEnterpriseAlertConfig(signal?: AbortSignal) {
  return getJson<any>(path("alerts/config"), {}, signal);
}

export function saveEnterpriseAlertConfig(body: Record<string, unknown>, signal?: AbortSignal) {
  const request = http.put<any>(path("alerts/config"), body, { signal });
  return request.then((response) => response.data.data);
}

export function runEnterpriseSimulation(
  params: EnterpriseParams,
  body: Record<string, unknown>,
  signal?: AbortSignal
) {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      query.set(key, String(value));
    }
  });
  const suffix = query.toString() ? `${path("simulate")}?${query.toString()}` : path("simulate");
  return postJson<any>(suffix, body, signal);
}

export function fetchEnterpriseComparisons(params: EnterpriseParams, signal?: AbortSignal) {
  return getJson<any>(path("comparisons"), params, signal);
}

export async function downloadEnterpriseComparisonCsv(params: EnterpriseParams) {
  const response = await http.get(path("comparisons/export"), {
    params,
    responseType: "blob",
  });
  return response.data as Blob;
}
