// API wrappers for the Part 9 Market Expansion endpoints.

import { getJson, http } from "./api";
import type {
  CityOpportunityData,
  CompetitorsData,
  CompetitorAnalysisData,
  ExpansionReportData,
  ImportedDataData,
  MarketOverviewData,
} from "@/types/market";
import type { ApiParams } from "@/types/api";
import type { ImportResult } from "@/types/market";

export async function getMarketOverview(
  params?: ApiParams,
  signal?: AbortSignal
): Promise<MarketOverviewData> {
  return getJson("/market/overview", params, signal);
}

export async function getCityOpportunity(
  params?: ApiParams,
  signal?: AbortSignal
): Promise<CityOpportunityData> {
  return getJson("/market/city-opportunity", params, signal);
}

export interface ScoreWeights {
  demand_potential: number;
  order_growth: number;
  revenue_potential: number;
  average_order_value: number;
  contribution_margin: number;
  competition_intensity: number;
  delivery_cost: number;
}

export async function calculateScores(
  weights: ScoreWeights,
  params?: ApiParams,
  signal?: AbortSignal
): Promise<CityOpportunityData> {
  return getJson("/market/calculate-scores", { ...params, weights }, signal);
}

export async function getCompetitors(
  params?: ApiParams,
  signal?: AbortSignal
): Promise<CompetitorsData> {
  return getJson("/market/competitors", params, signal);
}

export async function getCompetitorAnalysis(
  params?: ApiParams,
  signal?: AbortSignal
): Promise<CompetitorAnalysisData> {
  return getJson("/market/competitor-analysis", params, signal);
}

export async function getImportedData(
  params?: ApiParams,
  signal?: AbortSignal
): Promise<ImportedDataData> {
  return getJson("/market/imported-data", params, signal);
}

export async function getExpansionReport(
  cityId: number,
  signal?: AbortSignal
): Promise<ExpansionReportData> {
  return getJson(`/market/expansion-report/${cityId}`, undefined, signal);
}

export async function importMarketData(
  file: File,
  sourceName: string,
  signal?: AbortSignal
): Promise<ImportResult> {
  const form = new FormData();
  form.append("file", file);
  form.append("source_name", sourceName);
  const response = await http.post("/market/import", form, {
    signal,
    headers: { "Content-Type": "multipart/form-data" },
  });
  if (!response.data.success) {
    throw new Error(response.data.error?.message ?? "Import failed.");
  }
  return response.data.data as ImportResult;
}
