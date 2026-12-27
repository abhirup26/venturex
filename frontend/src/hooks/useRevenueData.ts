import { useCallback, useEffect, useRef, useState } from "react";

import { errorMessage } from "@/services/api";
import { useErrorRecovery } from "@/hooks/useErrorRecovery";
import {
  fetchCategoryTrend,
  fetchDailyRevenue,
  fetchMonthlyRevenue,
  fetchRevenueByCategory,
  fetchRevenueByCity,
  fetchRevenueByHour,
  fetchRevenueByWeekday,
  fetchRevenueGrowth,
  fetchRevenueInsights,
  fetchRevenueSummary,
  fetchWeeklyRevenue,
} from "@/services/revenue";
import { toFilterParams } from "@/services/filters";
import type { FilterState } from "@/types/api";
import type {
  CategoryRevenueData,
  CategoryTrendData,
  CityRevenueData,
  DailyData,
  GrowthData,
  HourData,
  InsightsData,
  MonthlyData,
  RevenueSummary,
  WeekdayData,
  WeeklyData,
} from "@/types/revenue";

export type RevenueSection =
  | "summary"
  | "daily"
  | "weekly"
  | "monthly"
  | "growth"
  | "cities"
  | "categories"
  | "categoryTrend"
  | "weekday"
  | "hour"
  | "insights";

interface RevenueState {
  loading: boolean;
  errors: Partial<Record<RevenueSection, string>>;
  summary: RevenueSummary | null;
  daily: DailyData | null;
  weekly: WeeklyData | null;
  monthly: MonthlyData | null;
  growth: GrowthData | null;
  cities: CityRevenueData | null;
  categories: CategoryRevenueData | null;
  categoryTrend: CategoryTrendData | null;
  weekday: WeekdayData | null;
  hour: HourData | null;
  insights: InsightsData | null;
}

const INITIAL_STATE: RevenueState = {
  loading: true,
  errors: {},
  summary: null,
  daily: null,
  weekly: null,
  monthly: null,
  growth: null,
  cities: null,
  categories: null,
  categoryTrend: null,
  weekday: null,
  hour: null,
  insights: null,
};

export function useRevenueData(filters: FilterState) {
  const [state, setState] = useState<RevenueState>(INITIAL_STATE);
  const [refreshIndex, setRefreshIndex] = useState(0);
  const requestId = useRef(0);

  useEffect(() => {
    const controller = new AbortController();
    const currentRequest = ++requestId.current;
    const params = toFilterParams(filters);

    setState({
      loading: true,
      errors: {},
      summary: null,
      daily: null,
      weekly: null,
      monthly: null,
      growth: null,
      cities: null,
      categories: null,
      categoryTrend: null,
      weekday: null,
      hour: null,
      insights: null,
    });

    const run = async () => {
      const results = await Promise.allSettled([
        fetchRevenueSummary(params, controller.signal),
        fetchDailyRevenue(params, controller.signal),
        fetchWeeklyRevenue(params, controller.signal),
        fetchMonthlyRevenue(params, controller.signal),
        fetchRevenueGrowth(params, controller.signal),
        fetchRevenueByCity(params, controller.signal),
        fetchRevenueByCategory(params, controller.signal),
        fetchCategoryTrend(params, controller.signal),
        fetchRevenueByWeekday(params, controller.signal),
        fetchRevenueByHour(params, controller.signal),
        fetchRevenueInsights(params, controller.signal),
      ]);

      if (currentRequest !== requestId.current || controller.signal.aborted) {
        return;
      }

      const errors: Partial<Record<RevenueSection, string>> = {};
      const keys: RevenueSection[] = [
        "summary",
        "daily",
        "weekly",
        "monthly",
        "growth",
        "cities",
        "categories",
        "categoryTrend",
        "weekday",
        "hour",
        "insights",
      ];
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
        summary: value<RevenueSummary>(0),
        daily: value<DailyData>(1),
        weekly: value<WeeklyData>(2),
        monthly: value<MonthlyData>(3),
        growth: value<GrowthData>(4),
        cities: value<CityRevenueData>(5),
        categories: value<CategoryRevenueData>(6),
        categoryTrend: value<CategoryTrendData>(7),
        weekday: value<WeekdayData>(8),
        hour: value<HourData>(9),
        insights: value<InsightsData>(10),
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
