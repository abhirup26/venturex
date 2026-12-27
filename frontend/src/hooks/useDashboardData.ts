import { useCallback, useEffect, useRef, useState } from "react";

import { errorMessage } from "@/services/api";
import { useErrorRecovery } from "@/hooks/useErrorRecovery";
import {
  fetchCategoryPerformance,
  fetchCityPerformance,
  fetchCustomerSummary,
  fetchKpis,
  fetchProfitability,
  fetchRevenueTrend,
} from "@/services/dashboard";
import { toFilterParams } from "@/services/filters";
import type {
  CategoriesData,
  CitiesData,
  CustomerSummary,
  FilterState,
  KpisData,
  ProfitabilityData,
  TrendData,
} from "@/types/api";

export type SectionKey =
  | "kpis"
  | "trend"
  | "cities"
  | "categories"
  | "customers"
  | "profitability";

interface DashboardState {
  loading: boolean;
  errors: Partial<Record<SectionKey, string>>;
  kpis: KpisData | null;
  trend: TrendData | null;
  cities: CitiesData | null;
  categories: CategoriesData | null;
  customers: CustomerSummary | null;
  profitability: ProfitabilityData | null;
}

const INITIAL_STATE: DashboardState = {
  loading: true,
  errors: {},
  kpis: null,
  trend: null,
  cities: null,
  categories: null,
  customers: null,
  profitability: null,
};

export function useDashboardData(filters: FilterState) {
  const [state, setState] = useState<DashboardState>(INITIAL_STATE);
  const [refreshIndex, setRefreshIndex] = useState(0);
  const requestId = useRef(0);
  const retried = useRef(false);
  const hasErrors = Object.keys(state.errors).length > 0;

  useEffect(() => {
    const controller = new AbortController();
    const currentRequest = ++requestId.current;
    const params = toFilterParams(filters);

    setState({ ...INITIAL_STATE, loading: true, errors: {} });

    const run = async () => {
      const results = await Promise.allSettled([
        fetchKpis(params, controller.signal),
        fetchRevenueTrend(params, controller.signal),
        fetchCityPerformance(params, controller.signal),
        fetchCategoryPerformance(params, controller.signal),
        fetchCustomerSummary(params, controller.signal),
        fetchProfitability(params, controller.signal),
      ]);

      if (currentRequest !== requestId.current || controller.signal.aborted) {
        return;
      }

      const errors: Partial<Record<SectionKey, string>> = {};
      const [kpis, trend, cities, categories, customers, profitability] = results;

      if (kpis.status === "rejected") errors.kpis = errorMessage(kpis.reason);
      if (trend.status === "rejected") errors.trend = errorMessage(trend.reason);
      if (cities.status === "rejected") errors.cities = errorMessage(cities.reason);
      if (categories.status === "rejected") {
        errors.categories = errorMessage(categories.reason);
      }
      if (customers.status === "rejected") {
        errors.customers = errorMessage(customers.reason);
      }
      if (profitability.status === "rejected") {
        errors.profitability = errorMessage(profitability.reason);
      }

      setState({
        loading: false,
        errors,
        kpis: kpis.status === "fulfilled" ? kpis.value : null,
        trend: trend.status === "fulfilled" ? trend.value : null,
        cities: cities.status === "fulfilled" ? cities.value : null,
        categories: categories.status === "fulfilled" ? categories.value : null,
        customers: customers.status === "fulfilled" ? customers.value : null,
        profitability:
          profitability.status === "fulfilled" ? profitability.value : null,
      });
    };

    void run();
    return () => controller.abort();
  }, [filters, refreshIndex]);

  const refresh = useCallback(() => setRefreshIndex((index) => index + 1), []);

  // One delayed retry, so a backend that was still starting up when the page
  // opened heals it without the user doing anything. After that, returning to
  // the tab retries again (useErrorRecovery). `state.loading` is checked so the
  // retry itself cannot reset the flag and poll a dead backend.
  useEffect(() => {
    if (!hasErrors && !state.loading) {
      retried.current = false;
      return;
    }
    if (state.loading || !hasErrors || retried.current) return;
    retried.current = true;
    const timer = setTimeout(refresh, 4000);
    return () => clearTimeout(timer);
  }, [state, hasErrors, refresh]);

  // Coming back to a tab that is showing errors should not require a reload.
  useErrorRecovery(hasErrors, refresh);

  return { ...state, refresh };
}
