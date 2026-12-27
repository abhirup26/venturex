import { createElement, lazy, Suspense, type ComponentType } from "react";

import { ChartSkeleton } from "@/components/common/States";

/**
 * Wrap a Recharts-based chart in React.lazy so its code and the shared
 * Recharts chunk are fetched after the page shell has painted. The fallback
 * keeps the chart card's footprint so the layout does not jump.
 */
export function lazyChart<P extends object>(
  loader: () => Promise<ComponentType<P>>,
  skeletonHeight = 280
) {
  const Loaded = lazy(async () => ({ default: await loader() }));

  return function LazyChart(props: P) {
    return createElement(
      Suspense,
      {
        fallback: createElement(
          "div",
          { className: "card p-5", "aria-busy": "true" },
          createElement(ChartSkeleton, { height: skeletonHeight })
        ),
      },
      createElement(Loaded as ComponentType<any>, props)
    );
  };
}
