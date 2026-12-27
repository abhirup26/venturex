import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  generateRecommendations,
  getRecommendations,
  getRecommendationsSummary,
  getRecommendationsInsights,
  getPriorityAnalysis,
  getImpactAnalysis,
  updateRecommendationStatus,
  assignRecommendation,
  addNote as apiAddNote,
  getRecommendation as apiGetRecommendation,
} from "@/services/recommendations";
import type {
  RecommendationDetail,
  RecommendationsData,
  RecommendationsSummary,
  PriorityAnalysisRow,
  ImpactAnalysisRow,
  InsightRow,
} from "@/types/recommendations";
import { errorMessage } from "@/services/api";
import { toDateFilterParams } from "@/services/filters";
import type { FilterState } from "@/types/api";

const EMPTY_FILTERS: FilterState = {
  startDate: "",
  endDate: "",
  cityId: "",
  category: "",
  orderStatus: "completed",
};

interface RecommendationsState {
  data: RecommendationsData | null;
  summary: RecommendationsSummary | null;
  insights: { insights: InsightRow[] } | null;
  priorityAnalysis: { priority_analysis: PriorityAnalysisRow[] } | null;
  impactAnalysis: { impact_analysis: ImpactAnalysisRow[] } | null;
  loading: boolean;
  error: string | null;
}

interface UseRecommendationsReturn {
  data: RecommendationsData | null;
  summary: RecommendationsSummary | null;
  insights: InsightRow[] | null;
  priorityAnalysis: PriorityAnalysisRow[] | null;
  impactAnalysis: ImpactAnalysisRow[] | null;
  loading: boolean;
  error: string | null;
  refresh: () => void;
  refreshSummary: () => void;
  refreshInsights: () => void;
  refreshPriorityAnalysis: () => void;
  refreshImpactAnalysis: () => void;
  generate: () => void;
  updateStatus: (id: string, status: string) => Promise<boolean>;
  assign: (id: string, owner: string, targetDate?: string) => Promise<boolean>;
  addNote: (id: string, author: string, note: string) => Promise<boolean>;
  getRecommendation: (id: string) => Promise<RecommendationDetail | null>;
}

const DEFAULT_STATE: RecommendationsState = {
  data: null,
  summary: null,
  insights: null,
  priorityAnalysis: null,
  impactAnalysis: null,
  loading: false,
  error: null,
};

export function useRecommendations(filters: FilterState = EMPTY_FILTERS): UseRecommendationsReturn {
  const [state, setState] = useState<RecommendationsState>(DEFAULT_STATE);
  const { startDate, endDate } = filters;
  const dateParams = useMemo(
    () => toDateFilterParams({ ...EMPTY_FILTERS, startDate, endDate }),
    [startDate, endDate]
  );
  const dateKey = `${dateParams.start_date ?? ""}|${dateParams.end_date ?? ""}`;
  const lastDateKey = useRef<string | null>(null);
  const mountedRef = useRef(true);
  const abortRef = useRef<AbortController | null>(null);

  const setLoading = useCallback((loading: boolean) => {
    setState((s) => ({ ...s, loading, error: loading ? null : s.error }));
  }, []);

  const setError = useCallback((error: string | null) => {
    setState((s) => ({ ...s, error, loading: false }));
  }, []);

  const refresh = useCallback(() => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    if (lastDateKey.current !== dateKey) {
      lastDateKey.current = dateKey;
      setState({ ...DEFAULT_STATE, loading: true, error: null });
    } else {
      setLoading(true);
    }

    Promise.all([
      getRecommendations({ ...dateParams, limit: 500 }, controller.signal),
      getRecommendationsSummary(dateParams, controller.signal),
      getPriorityAnalysis(dateParams, controller.signal),
      getImpactAnalysis(dateParams, controller.signal),
      getRecommendationsInsights(dateParams, controller.signal),
    ])
      .then(
        ([
          data,
          summary,
          priorityAnalysis,
          impactAnalysis,
          insights,
        ]) => {
          if (!mountedRef.current) return;
          setState({
            data,
            summary,
            insights: insights as { insights: InsightRow[] },
            priorityAnalysis: priorityAnalysis as { priority_analysis: PriorityAnalysisRow[] },
            impactAnalysis: impactAnalysis as { impact_analysis: ImpactAnalysisRow[] },
            loading: false,
            error: null,
          });
        },
      )
      .catch((error) => {
        if (!mountedRef.current || error.name === "AbortError") return;
        setError(errorMessage(error));
      });
  }, [setLoading, setError, dateParams, dateKey]);

  const refreshSummary = useCallback(() => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setLoading(true);

    getRecommendationsSummary(dateParams, controller.signal)
      .then((summary) => {
        if (!mountedRef.current) return;
        setState((s) => ({ ...s, summary, loading: false, error: null }));
      })
      .catch((error) => {
        if (!mountedRef.current || error.name === "AbortError") return;
        setError(errorMessage(error));
      });
  }, [setLoading, setError, dateParams]);

  const refreshInsights = useCallback(() => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    getRecommendationsInsights(dateParams, controller.signal)
      .then((data: any) => {
        if (!mountedRef.current) return;
        setState((s) => ({
          ...s,
          insights: { insights: data.insights as InsightRow[] },
          loading: false,
          error: null,
        }));
      })
      .catch((error: any) => {
        if (!mountedRef.current || error.name === "AbortError") return;
        setError(errorMessage(error));
      });
  }, [setError, dateParams]);

  const refreshPriorityAnalysis = useCallback(() => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    getPriorityAnalysis(dateParams, controller.signal)
      .then((data: any) => {
        if (!mountedRef.current) return;
        setState((s) => ({
          ...s,
          priorityAnalysis: { priority_analysis: data.priority_analysis as PriorityAnalysisRow[] },
          loading: false,
          error: null,
        }));
      })
      .catch((error: any) => {
        if (!mountedRef.current || error.name === "AbortError") return;
        setError(errorMessage(error));
      });
  }, [setError, dateParams]);

  const refreshImpactAnalysis = useCallback(() => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    getImpactAnalysis(dateParams, controller.signal)
      .then((data: any) => {
        if (!mountedRef.current) return;
        setState((s) => ({
          ...s,
          impactAnalysis: { impact_analysis: data.impact_analysis as ImpactAnalysisRow[] },
          loading: false,
          error: null,
        }));
      })
      .catch((error: any) => {
        if (!mountedRef.current || error.name === "AbortError") return;
        setError(errorMessage(error));
      });
  }, [setError, dateParams]);

  const generate = useCallback(() => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setLoading(true);

    generateRecommendations(dateParams, controller.signal)
      .then((data) => {
        if (!mountedRef.current) return;
        setState({
          data,
          summary: data.summary ?? null,
          insights: null,
          priorityAnalysis: null,
          impactAnalysis: null,
          loading: false,
          error: null,
        });
        refresh();
      })
      .catch((error) => {
        if (!mountedRef.current || error.name === "AbortError") return;
        setError(errorMessage(error));
      });
  }, [setLoading, setError, refresh, dateParams]);

  const updateStatus = useCallback(
    async (id: string, status: string): Promise<boolean> => {
      try {
        const data = await updateRecommendationStatus(id, status);
        if (!mountedRef.current) return true;
        const recommendation = (data as any).recommendation as RecommendationDetail;
        setState((s) => {
          const updatedData = s.data?.recommendations.map((r) =>
            r.id === id ? { ...r, status: recommendation.status } : r
          );
          return {
            ...s,
            data: updatedData ? { recommendations: updatedData, summary: s.summary! } : s.data,
            loading: false,
            error: null,
          };
        });
        refresh();
        return true;
      } catch (error) {
        if (mountedRef.current) setError(errorMessage(error));
        return false;
      }
    },
    [setError, refresh],
  );

  const assign = useCallback(
    async (id: string, owner: string, targetDate?: string): Promise<boolean> => {
      try {
        const data = await assignRecommendation(id, owner, targetDate);
        if (!mountedRef.current) return true;
        const recommendation = (data as any).recommendation as RecommendationDetail;
        setState((s) => {
          const updatedData = s.data?.recommendations.map((r) =>
            r.id === id ? { ...r, owner: recommendation.owner, target_completion_date: recommendation.target_completion_date } : r
          );
          return {
            ...s,
            data: updatedData ? { recommendations: updatedData, summary: s.summary! } : s.data,
            loading: false,
            error: null,
          };
        });
        refresh();
        return true;
      } catch (error) {
        if (mountedRef.current) setError(errorMessage(error));
        return false;
      }
    },
    [setError, refresh],
  );

  const addNote = useCallback(
    async (id: string, author: string, note: string): Promise<boolean> => {
      try {
        const d = await apiAddNote(id, author, note);
        if (!mountedRef.current) return true;
        const noteData = (d as any).note as { id: number; author: string; note: string; created_at: string };
        setState((s) => {
          const currentNotes = (s.data as any)?.recommendations?.find((r: any) => r.id === id)?.notes ?? [];
          const updatedData = s.data?.recommendations.map((r) =>
            r.id === id
              ? { ...r, notes: [...currentNotes, noteData] }
              : r
          );
          return {
            ...s,
            data: updatedData ? { recommendations: updatedData, summary: s.summary! } : s.data,
            loading: false,
            error: null,
          };
        });
        return true;
      } catch (error) {
        if (mountedRef.current) setError(errorMessage(error));
        return false;
      }
    },
    [setError],
  );

  const getRecommendation = useCallback(
    async (id: string): Promise<RecommendationDetail | null> => {
      try {
        return await apiGetRecommendation(id);
      } catch (error) {
        setError(errorMessage(error));
        return null;
      }
    },
    [setError],
  );

  useEffect(() => {
    mountedRef.current = true;
    refresh();
    return () => {
      mountedRef.current = false;
      if (abortRef.current) abortRef.current.abort();
    };
  }, [refresh]);

  return {
    data: state.data,
    summary: state.summary,
    insights: state.insights?.insights ?? null,
    priorityAnalysis: state.priorityAnalysis?.priority_analysis ?? null,
    impactAnalysis: state.impactAnalysis?.impact_analysis ?? null,
    loading: state.loading,
    error: state.error,
    refresh,
    refreshSummary,
    refreshInsights,
    refreshPriorityAnalysis,
    refreshImpactAnalysis,
    generate,
    updateStatus,
    assign,
    addNote,
    getRecommendation,
  };
}
