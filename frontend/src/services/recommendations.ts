// API wrappers for the Part 10 Business Recommendation Engine.

import { getJson, http } from "./api";
import type {
  RecommendationsData,
  PaginatedRecommendations,
  RecommendationsSummary,
  RecommendationDetail,
  RecommendationRow,
  PriorityAnalysisRow,
  ImpactAnalysisRow,
  InsightRow,
} from "@/types/recommendations";
import type { ApiParams } from "@/types/api";

export async function getRecommendations(
  params?: ApiParams,
  signal?: AbortSignal
): Promise<PaginatedRecommendations> {
  return getJson("/recommendations", params, signal);
}

export async function getRecommendationsSummary(
  params?: ApiParams,
  signal?: AbortSignal
): Promise<RecommendationsSummary> {
  return getJson("/recommendations/summary", params, signal);
}

export async function getRecommendationsInsights(
  params?: ApiParams,
  signal?: AbortSignal
): Promise<{ insights: InsightRow[] }> {
  return getJson("/recommendations/insights", params, signal);
}

export async function getPriorityAnalysis(
  params?: ApiParams,
  signal?: AbortSignal
): Promise<{ priority_analysis: PriorityAnalysisRow[] }> {
  return getJson("/recommendations/priority-analysis", params, signal);
}

export async function getImpactAnalysis(
  params?: ApiParams,
  signal?: AbortSignal
): Promise<{ impact_analysis: ImpactAnalysisRow[] }> {
  return getJson("/recommendations/impact-analysis", params, signal);
}

export async function getRecommendation(
  id: string,
  signal?: AbortSignal
): Promise<RecommendationDetail> {
  return getJson(`/recommendations/${id}`, undefined, signal);
}

export async function generateRecommendations(
  params?: ApiParams,
  signal?: AbortSignal
): Promise<RecommendationsData> {
  const response = await http.post(
    "/recommendations/generate",
    null,
    { params, signal }
  );
  return response.data.data;
}

export interface StatusUpdateRequest {
  status: string;
}

export async function updateRecommendationStatus(
  id: string,
  status: string,
  signal?: AbortSignal
): Promise<{ recommendation: RecommendationRow }> {
  return http.patch(`/recommendations/${id}/status`, { status }, {
    signal,
    headers: { "Content-Type": "application/json" },
  }).then((r) => r.data.data) as Promise<{ recommendation: RecommendationRow }>;
}

export interface AssignRequest {
  owner: string;
  target_date?: string;
}

export async function assignRecommendation(
  id: string,
  owner: string,
  targetDate?: string,
  signal?: AbortSignal
): Promise<{ recommendation: RecommendationRow }> {
  const body: AssignRequest = { owner, target_date: targetDate };
  return http.patch(`/recommendations/${id}/assign`, body, {
    signal,
    headers: { "Content-Type": "application/json" },
  }).then((r) => r.data.data) as Promise<{ recommendation: RecommendationRow }>;
}

export interface NoteRequest {
  author: string;
  note: string;
}

export async function addNote(
  id: string,
  author: string,
  note: string,
  signal?: AbortSignal
): Promise<{ note: import("@/types/recommendations").RecommendationNote }> {
  const body: NoteRequest = { author, note };
  return http.post(`/recommendations/${id}/notes`, body, {
    signal,
    headers: { "Content-Type": "application/json" },
  }).then((r) => r.data.data);
}
