import { useEffect, useState } from "react";

import { fetchKpis, fetchProfitability } from "@/services/dashboard";
import { toFilterParams } from "@/services/filters";
import type { FilterState } from "@/types/api";

export interface Notice {
  id: string;
  title: string;
  body: string;
  tone: "info" | "warning";
}

interface NotificationsState {
  loading: boolean;
  items: Notice[];
  period: string | null;
}

export function useNotifications(
  filters: FilterState,
  enabled: boolean
): NotificationsState {
  const [state, setState] = useState<NotificationsState>({
    loading: false,
    items: [],
    period: null,
  });

  useEffect(() => {
    if (!enabled) return;

    const controller = new AbortController();
    let active = true;
    setState((current) => ({ ...current, loading: true }));

    const params = toFilterParams(filters);
    Promise.allSettled([
      fetchKpis(params, controller.signal),
      fetchProfitability(params, controller.signal),
    ])
      .then(([kpisResult, profitResult]) => {
        if (!active) return;
        const items: Notice[] = [];

        if (kpisResult.status === "fulfilled") {
          const kpis = kpisResult.value;
          const byId = new Map(kpis.kpis.map((kpi) => [kpi.id, kpi]));
          const retention = byId.get("retention_rate");
          const growth = byId.get("revenue_growth");

          if (retention && !retention.available) {
            items.push({
              id: "retention",
              title: "Retention rate unavailable",
              body:
                retention.note ??
                "The backend has no previous comparison window for this period.",
              tone: "info",
            });
          }
          if (growth && !growth.available) {
            items.push({
              id: "growth",
              title: "Revenue growth unavailable",
              body:
                growth.note ??
                "The previous equal-length period has no revenue to compare against.",
              tone: "info",
            });
          }
        }

        if (profitResult.status === "fulfilled") {
          profitResult.value.warnings.forEach((warning, index) => {
            items.push({
              id: `finance-${index}`,
              title: "Expense coverage",
              body: warning,
              tone: "warning",
            });
          });
        }

        setState({
          loading: false,
          items,
          period: kpisResult.status === "fulfilled" ? kpisResult.value.period.start : null,
        });
      })
      .catch(() => {
        if (active) setState({ loading: false, items: [], period: null });
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [filters, enabled]);

  return state;
}
