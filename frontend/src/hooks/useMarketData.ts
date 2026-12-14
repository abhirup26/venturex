import { useCallback, useEffect, useRef, useState } from "react";

import {
  calculateScores,
  getMarketOverview,
  getCityOpportunity,
  getCompetitors,
  getCompetitorAnalysis,
  getImportedData,
  getExpansionReport,
  importMarketData,
  type ScoreWeights,
} from "@/services/market";
import type {
  CityOpportunityData,
  CompetitorsData,
  CompetitorAnalysisData,
  ExpansionReportData,
  ImportedDataData,
  MarketOverviewData,
} from "@/types/market";
import { errorMessage } from "@/services/api";

const DEFAULT_WEIGHTS: ScoreWeights = {
  demand_potential: 20,
  order_growth: 18,
  revenue_potential: 15,
  average_order_value: 12,
  contribution_margin: 15,
  competition_intensity: 10,
  delivery_cost: 10,
};

interface MarketDataState {
  overview: MarketOverviewData | null;
  opportunity: CityOpportunityData | null;
  competitors: CompetitorsData | null;
  competitorAnalysis: CompetitorAnalysisData | null;
  importedData: ImportedDataData | null;
  expansionReport: ExpansionReportData | null;
  loading: boolean;
  error: string | null;
}

interface UseMarketDataReturn {
  data: MarketDataState;
  refresh: () => void;
  refreshReport: (cityId: number) => void;
  setWeights: (weights: ScoreWeights) => void;
  weights: ScoreWeights;
  recalc: () => void;
  recalcLoading: boolean;
  importResult: { imported: number; skipped: number; duplicates: number; error: string | null } | null;
  importData: (file: File, sourceName: string) => void;
}

export function useMarketData(): UseMarketDataReturn {
  const [data, setData] = useState<MarketDataState>({
    overview: null,
    opportunity: null,
    competitors: null,
    competitorAnalysis: null,
    importedData: null,
    expansionReport: null,
    loading: false,
    error: null,
  });
  const [weights, setWeights] = useState<ScoreWeights>(DEFAULT_WEIGHTS);
  const [recalcLoading, setRecalcLoading] = useState(false);
  const [importResult, setImportResult] = useState<{
    imported: number;
    skipped: number;
    duplicates: number;
    error: string | null;
  } | null>(null);

  const mountedRef = useRef(true);
  const abortRef = useRef<AbortController | null>(null);

  const refresh = useCallback(() => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setData((d) => ({ ...d, loading: true, error: null }));

    Promise.all([
      getMarketOverview(undefined, controller.signal),
      getCityOpportunity(undefined, controller.signal),
      getCompetitors(undefined, controller.signal),
      getCompetitorAnalysis(undefined, controller.signal),
      getImportedData(undefined, controller.signal),
    ])
      .then(
        ([
          overview,
          opportunity,
          competitors,
          competitorAnalysis,
          importedData,
        ]) => {
          if (!mountedRef.current) return;
          setData({
            overview,
            opportunity,
            competitors,
            competitorAnalysis,
            importedData,
            expansionReport: null,
            loading: false,
            error: null,
          });
        },
      )
      .catch((error) => {
        if (!mountedRef.current || error.name === "AbortError") return;
        setData((d) => ({
          ...d,
          loading: false,
          error: errorMessage(error),
        }));
      });
  }, []);

  const refreshReport = useCallback(
    (cityId: number) => {
      if (abortRef.current) abortRef.current.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      setData((d) => ({ ...d, expansionReport: null }));
      getExpansionReport(cityId, controller.signal)
        .then((report) => {
          if (!mountedRef.current) return;
          setData((d) => ({ ...d, expansionReport: report }));
        })
        .catch((error) => {
          if (!mountedRef.current || error.name === "AbortError") return;
          setData((d) => ({ ...d, error: errorMessage(error) }));
        });
    },
    [],
  );

  const recalc = useCallback(async () => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setRecalcLoading(true);
    setData((d) => ({ ...d, error: null }));
    calculateScores(weights, undefined, controller.signal)
      .then((opportunity) => {
        if (!mountedRef.current) return;
        setData((d) => ({
          ...d,
          opportunity,
          recalcLoading: false,
        }));
      })
      .catch((error) => {
        if (!mountedRef.current || error.name === "AbortError") return;
        setData((d) => ({
          ...d,
          error: errorMessage(error),
          recalcLoading: false,
        }));
      });
  }, [weights]);

  useEffect(() => {
    mountedRef.current = true;
    refresh();
    return () => {
      mountedRef.current = false;
      if (abortRef.current) abortRef.current.abort();
    };
  }, [refresh]);

  const importData = useCallback(
    async (file: File, sourceName: string) => {
      try {
        await importMarketData(file, sourceName);
        setImportResult({ imported: 1, skipped: 0, duplicates: 0, error: null });
        refresh();
      } catch (error) {
        setImportResult({
          imported: 0,
          skipped: 0,
          duplicates: 0,
          error: errorMessage(error),
        });
      }
    },
    [refresh],
  );

  return {
    data,
    refresh,
    refreshReport,
    setWeights,
    weights,
    recalc,
    recalcLoading,
    importResult,
    importData,
  };
}
