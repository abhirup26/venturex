import { useCallback, useEffect, useRef, useState } from "react";

import { errorMessage } from "@/services/api";
import { useErrorRecovery } from "@/hooks/useErrorRecovery";
import {
  fetchCustomerSegments,
  fetchMarketingRoi,
  fetchMarketingSummary,
} from "@/services/marketing";
import { toFilterParams } from "@/services/filters";
import type { FilterState } from "@/types/api";
import type {
  CustomerSegmentsData,
  MarketingSummaryData,
  RoiData,
} from "@/types/marketing";

export type MarketingSection = "summary" | "roi" | "segments";

interface MarketingIntelState {
  loading: boolean;
  errors: Partial<Record<MarketingSection, string>>;
  summary: MarketingSummaryData | null;
  roi: RoiData | null;
  segments: CustomerSegmentsData | null;
}

const INITIAL: MarketingIntelState = {
  loading: true,
  errors: {},
  summary: null,
  roi: null,
  segments: null,
};

export function useMarketingIntel(filters: FilterState) {
  const [state, setState] = useState<MarketingIntelState>(INITIAL);
  const [refreshIndex, setRefreshIndex] = useState(0);
  const requestId = useRef(0);

  useEffect(() => {
    const controller = new AbortController();
    const current = ++requestId.current;
    const params = toFilterParams(filters);

    setState({ ...INITIAL, loading: true, errors: {} });

    const run = async () => {
      const results = await Promise.allSettled([
        fetchMarketingSummary(params, controller.signal),
        fetchMarketingRoi(params, controller.signal),
        fetchCustomerSegments(params, controller.signal),
      ]);

      if (current !== requestId.current || controller.signal.aborted) return;

      const keys: MarketingSection[] = ["summary", "roi", "segments"];
      const errors: Partial<Record<MarketingSection, string>> = {};
      results.forEach((result, index) => {
        if (result.status === "rejected") {
          errors[keys[index]] = errorMessage(result.reason);
        }
      });

      const value = <T,>(index: number): T | null => {
        const result = results[index];
        return result.status === "fulfilled" ? (result.value as T) : null;
      };

      setState({
        loading: false,
        errors,
        summary: value<MarketingSummaryData>(0),
        roi: value<RoiData>(1),
        segments: value<CustomerSegmentsData>(2),
      });
    };

    void run();
    return () => controller.abort();
  }, [filters, refreshIndex]);

  const refresh = useCallback(() => setRefreshIndex((index) => index + 1), []);

  // A page left on errors heals itself once the API is reachable again.
  useErrorRecovery(Object.keys(state.errors).length > 0, refresh);

  return { ...state, refresh };
}
