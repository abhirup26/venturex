import { getJson } from "@/services/api";

export function fetchSalesForecast(params: Record<string, unknown> = {}, signal?: AbortSignal) {
  return getJson<any>("/ml/sales-forecast", params, signal);
}
export function fetchChurn(params: Record<string, unknown> = {}, signal?: AbortSignal) {
  return getJson<any>("/ml/churn", params, signal);
}
export function fetchPurchase(params: Record<string, unknown> = {}, signal?: AbortSignal) {
  return getJson<any>("/ml/purchase-probability", params, signal);
}
export function fetchDemand(params: Record<string, unknown> = {}, signal?: AbortSignal) {
  return getJson<any>("/ml/demand", params, signal);
}
export function fetchModels(signal?: AbortSignal) {
  return getJson<any>("/ml/models", {}, signal);
}
export function fetchPredictiveRecommendations(signal?: AbortSignal) {
  return getJson<any>("/ml/recommendations", {}, signal);
}
