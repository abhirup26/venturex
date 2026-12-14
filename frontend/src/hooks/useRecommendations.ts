import { useCallback, useEffect, useRef, useState } from "react";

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
  updateStatus: (id: string, status: string) => void;
  assign: (id: string, owner: string, targetDate?: string) => void;
  addNote: (id: string, author: string, note: string) => void;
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

export function useRecommendations(): UseRecommendationsReturn {
  const [state, setState] = useState<RecommendationsState>(DEFAULT_STATE);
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
    setLoading(true);

    Promise.all([
      getRecommendations(undefined, controller.signal),
      getRecommendationsSummary(undefined, controller.signal),
      getPriorityAnalysis(undefined, controller.signal),
      getImpactAnalysis(undefined, controller.signal),
      getRecommendationsInsights(undefined, controller.signal),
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
  }, [setLoading, setError]);

  const refreshSummary = useCallback(() => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setLoading(true);

    getRecommendationsSummary(undefined, controller.signal)
      .then((summary) => {
        if (!mountedRef.current) return;
        setState((s) => ({ ...s, summary, loading: false, error: null }));
      })
      .catch((error) => {
        if (!mountedRef.current || error.name === "AbortError") return;
        setError(errorMessage(error));
      });
  }, [setLoading, setError]);

  const refreshInsights = useCallback(() => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    getRecommendationsInsights(undefined, controller.signal)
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
  }, []);

  const refreshPriorityAnalysis = useCallback(() => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    getPriorityAnalysis(undefined, controller.signal)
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
  }, []);

  const refreshImpactAnalysis = useCallback(() => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    getImpactAnalysis(undefined, controller.signal)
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
  }, []);

  const generate = useCallback(() => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setLoading(true);

    generateRecommendations(undefined, controller.signal)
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
  }, [setLoading, setError, refresh]);

  const updateStatus = useCallback(
    (id: string, status: string) => {
      if (abortRef.current) abortRef.current.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      updateRecommendationStatus(id, status, controller.signal)
        .then((data) => {
          if (!mountedRef.current) return;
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
        })
        .catch((error) => {
          if (!mountedRef.current || error.name === "AbortError") return;
          setError(errorMessage(error));
        });
    },
    [setError, refresh],
  );

  const assign = useCallback(
    (id: string, owner: string, targetDate?: string) => {
      if (abortRef.current) abortRef.current.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      assignRecommendation(id, owner, targetDate, controller.signal)
        .then((data) => {
          if (!mountedRef.current) return;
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
        })
        .catch((error) => {
          if (!mountedRef.current || error.name === "AbortError") return;
          setError(errorMessage(error));
        });
    },
    [setError, refresh],
  );

  const addNote = useCallback(
    (id: string, author: string, note: string) => {
      if (abortRef.current) abortRef.current.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      apiAddNote(id, author, note, controller.signal)
        .then((d) => {
          if (!mountedRef.current) return;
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
        })
        .catch((error) => {
          if (!mountedRef.current || error.name === "AbortError") return;
          setError(errorMessage(error));
        });
    },
    [setError],
  );

  const getRecommendation = useCallback(
    async (id: string): Promise<RecommendationDetail | null> => {
      try {
        return await getRecommendation(id);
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
