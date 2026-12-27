import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { errorMessage } from "@/services/api";
import { useErrorRecovery } from "@/hooks/useErrorRecovery";
import {
  fetchChurnRisk,
  fetchClv,
  fetchCohorts,
  fetchCustomerDirectory,
  fetchCustomerProfile,
  fetchCustomerSummary,
  fetchRecommendations,
  fetchRfm,
} from "@/services/customers";
import { toFilterParams } from "@/services/filters";
import type { DirectoryQuery } from "@/services/customers";
import type { FilterState } from "@/types/api";
import type {
  ChurnRiskData,
  ClvData,
  CohortData,
  CustomerProfile,
  CustomerSummaryData,
  DirectoryData,
  RecommendationsData,
  RfmData,
} from "@/types/customers";

export type IntelSection =
  | "summary"
  | "rfm"
  | "cohorts"
  | "clv"
  | "risk"
  | "recommendations";

interface IntelState {
  loading: boolean;
  errors: Partial<Record<IntelSection, string>>;
  summary: CustomerSummaryData | null;
  rfm: RfmData | null;
  cohorts: CohortData | null;
  clv: ClvData | null;
  risk: ChurnRiskData | null;
  recommendations: RecommendationsData | null;
}

const INITIAL: IntelState = {
  loading: true,
  errors: {},
  summary: null,
  rfm: null,
  cohorts: null,
  clv: null,
  risk: null,
  recommendations: null,
};

export function useCustomerIntel(filters: FilterState) {
  const [state, setState] = useState<IntelState>(INITIAL);
  const [refreshIndex, setRefreshIndex] = useState(0);
  const requestId = useRef(0);

  useEffect(() => {
    const controller = new AbortController();
    const current = ++requestId.current;
    const params = toFilterParams(filters);

    setState({ ...INITIAL, loading: true, errors: {} });

    const run = async () => {
      const results = await Promise.allSettled([
        fetchCustomerSummary(params, controller.signal),
        fetchRfm(params, controller.signal),
        fetchCohorts(params, controller.signal),
        fetchClv(params, controller.signal),
        fetchChurnRisk(params, controller.signal),
        fetchRecommendations(params, controller.signal),
      ]);

      if (current !== requestId.current || controller.signal.aborted) return;

      const keys: IntelSection[] = [
        "summary",
        "rfm",
        "cohorts",
        "clv",
        "risk",
        "recommendations",
      ];
      const errors: Partial<Record<IntelSection, string>> = {};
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
        summary: value<CustomerSummaryData>(0),
        rfm: value<RfmData>(1),
        cohorts: value<CohortData>(2),
        clv: value<ClvData>(3),
        risk: value<ChurnRiskData>(4),
        recommendations: value<RecommendationsData>(5),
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

export function useCustomerDirectory(filters: FilterState, query: DirectoryQuery) {
  const [data, setData] = useState<DirectoryData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [debouncedSearch, setDebouncedSearch] = useState(query.search);
  const [recoveryTick, setRecoveryTick] = useState(0);
  const requestId = useRef(0);
  const directoryQuery = useMemo<DirectoryQuery>(
    () => ({
      page: query.page,
      limit: query.limit,
      search: debouncedSearch,
      segment: query.segment,
      sort: query.sort,
    }),
    [query.page, query.limit, query.segment, query.sort, debouncedSearch]
  );

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(query.search), 300);
    return () => clearTimeout(timer);
  }, [query.search]);

  useEffect(() => {
    const controller = new AbortController();
    const current = ++requestId.current;
    setLoading(true);
    setError(null);
    setData(null);

    fetchCustomerDirectory(
      toFilterParams(filters),
      directoryQuery,
      controller.signal
    )
      .then((result) => {
        if (current !== requestId.current) return;
        setData(result);
        setError(null);
      })
      .catch((reason) => {
        if (current !== requestId.current || controller.signal.aborted) return;
        setError(errorMessage(reason));
      })
      .finally(() => {
        if (current === requestId.current) setLoading(false);
      });

    return () => controller.abort();
  }, [filters, directoryQuery, recoveryTick]);

  const recoverDirectory = useCallback(() => setRecoveryTick((tick) => tick + 1), []);
  useErrorRecovery(error !== null, recoverDirectory);

  return { data, loading, error, refresh: recoverDirectory };
}

export function useCustomerProfile(
  customerId: string | null,
  filters: FilterState
) {
  const [profile, setProfile] = useState<CustomerProfile | null>(null);
  const [profileLoading, setProfileLoading] = useState(false);
  const [profileError, setProfileError] = useState<string | null>(null);
  const [refreshIndex, setRefreshIndex] = useState(0);

  useEffect(() => {
    if (!customerId) {
      setProfile(null);
      setProfileError(null);
      return;
    }
    const controller = new AbortController();
    setProfileLoading(true);
    setProfileError(null);
    setProfile(null);

    fetchCustomerProfile(customerId, toFilterParams(filters), controller.signal)
      .then((result) => setProfile(result))
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return;
        setProfileError(errorMessage(reason));
      })
      .finally(() => {
        if (!controller.signal.aborted) setProfileLoading(false);
      });

    return () => controller.abort();
  }, [customerId, filters, refreshIndex]);

  const refreshProfile = useCallback(() => setRefreshIndex((index) => index + 1), []);

  return { profile, profileLoading, profileError, setProfile, refreshProfile };
}
