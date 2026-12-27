import { useCallback, useEffect, useMemo, useRef, useState } from "react";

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
import type { FilterState } from "@/types/api";
import { toFilterParams } from "@/services/filters";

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
  recalcSuccess: boolean;
  importResult: {
    imported: number;
    skipped: number;
    duplicates: number;
    errors: string[];
    error: string | null;
  } | null;
  importData: (file: File, sourceName: string) => void;
}

const EMPTY_FILTERS: FilterState = {
  startDate: "",
  endDate: "",
  cityId: "",
  category: "",
  orderStatus: "completed",
};

export function useMarketData(filters: FilterState = EMPTY_FILTERS): UseMarketDataReturn {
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
  const [recalcSuccess, setRecalcSuccess] = useState(false);
  const [importResult, setImportResult] = useState<{
    imported: number;
    skipped: number;
    duplicates: number;
    errors: string[];
    error: string | null;
  } | null>(null);

  const mountedRef = useRef(true);
  const abortRef = useRef<AbortController | null>(null);

  const params = useMemo(() => toFilterParams(filters), [filters]);

  const refresh = useCallback(() => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setData({
      overview: null,
      opportunity: null,
      competitors: null,
      competitorAnalysis: null,
      importedData: null,
      expansionReport: null,
      loading: true,
      error: null,
    });

    Promise.all([
      getMarketOverview(params, controller.signal),
      getCityOpportunity(params, controller.signal),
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
  }, [params]);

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
    [params],
  );

  const recalc = useCallback(async () => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setRecalcLoading(true);
    setRecalcSuccess(false);
    setData((d) => ({ ...d, error: null }));
    try {
      const opportunity = await calculateScores(weights, params, controller.signal);
      if (!mountedRef.current) return;
      setData((d) => ({ ...d, opportunity, error: null }));
      setRecalcSuccess(true);
    } catch (error: any) {
      if (error?.name === "AbortError" || error?.name === "CanceledError" || error?.code === "ERR_CANCELED") return;
      if (!mountedRef.current) return;
      setRecalcSuccess(false);
      setData((d) => ({ ...d, error: errorMessage(error) }));
    } finally {
      if (mountedRef.current) setRecalcLoading(false);
    }
  }, [weights, params]);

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
        const result = await importMarketData(file, sourceName);
        setImportResult({
          imported: result.imported,
          skipped: result.skipped,
          duplicates: result.duplicates,
          errors: result.errors ?? [],
          error: null,
        });
        refresh();
      } catch (error) {
        setImportResult({
          imported: 0,
          skipped: 0,
          duplicates: 0,
          errors: [],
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
    recalcSuccess,
    importResult,
    importData,
  };
}
