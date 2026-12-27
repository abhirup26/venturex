import { useCallback, useEffect, useRef, useState } from "react";

import { errorMessage } from "@/services/api";
import { useErrorRecovery } from "@/hooks/useErrorRecovery";
import {
  fetchClassification,
  fetchProductSummary,
  fetchProductTop,
  fetchProductTrends,
  fetchProfitability,
} from "@/services/products";
import { toFilterParams } from "@/services/filters";
import type { FilterState } from "@/types/api";
import type {
  ClassificationData,
  ProductSummaryData,
  ProductTopData,
  ProfitabilityData,
  TrendsData,
} from "@/types/products";

export type ProductSection =
  | "summary"
  | "top"
  | "profitability"
  | "classification"
  | "trends";

interface ProductIntelState {
  loading: boolean;
  errors: Partial<Record<ProductSection, string>>;
  summary: ProductSummaryData | null;
  top: ProductTopData | null;
  profitability: ProfitabilityData | null;
  classification: ClassificationData | null;
  trends: TrendsData | null;
}

const INITIAL: ProductIntelState = {
  loading: true,
  errors: {},
  summary: null,
  top: null,
  profitability: null,
  classification: null,
  trends: null,
};

export function useProductIntel(filters: FilterState) {
  const [state, setState] = useState<ProductIntelState>(INITIAL);
  const [refreshIndex, setRefreshIndex] = useState(0);
  const requestId = useRef(0);

  useEffect(() => {
    const controller = new AbortController();
    const current = ++requestId.current;
    const params = toFilterParams(filters);

    setState({ ...INITIAL, loading: true, errors: {} });

    const run = async () => {
      const results = await Promise.allSettled([
        fetchProductSummary(params, controller.signal),
        fetchProductTop(params, "revenue", 200, controller.signal),
        fetchProfitability(params, "margin", 200, controller.signal),
        fetchClassification(params, controller.signal),
        fetchProductTrends(params, controller.signal),
      ]);

      if (current !== requestId.current || controller.signal.aborted) return;

      const keys: ProductSection[] = [
        "summary",
        "top",
        "profitability",
        "classification",
        "trends",
      ];
      const errors: Partial<Record<ProductSection, string>> = {};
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
        summary: value<ProductSummaryData>(0),
        top: value<ProductTopData>(1),
        profitability: value<ProfitabilityData>(2),
        classification: value<ClassificationData>(3),
        trends: value<TrendsData>(4),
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
