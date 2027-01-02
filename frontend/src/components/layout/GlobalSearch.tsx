import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Loader2, Search, X } from "lucide-react";

import { useClickOutside } from "@/hooks/useClickOutside";
import { errorMessage } from "@/services/api";
import { globalSearch } from "@/services/search";
import type { SearchData } from "@/types/search";

const cache = new Map<string, SearchData>();

const KIND_ICONS: Record<string, string> = {
  customers: "bg-blue-50 text-blue-700 dark:bg-blue-500/15 dark:text-blue-300",
  products: "bg-teal-50 text-teal-700 dark:bg-teal-500/15 dark:text-teal-300",
  orders: "bg-amber-50 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300",
  recommendations: "bg-violet-50 text-violet-700 dark:bg-violet-500/15 dark:text-violet-300",
  reports: "bg-slate-100 text-slate-600 dark:bg-white/5 dark:text-slate-300",
  cities: "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300",
  metrics: "bg-indigo-50 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300",
  insights: "bg-amber-50 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300",
};

const KIND_GLYPH: Record<string, string> = {
  customers: "C",
  products: "P",
  orders: "O",
  recommendations: "R",
  reports: "F",
  cities: "M",
  metrics: "#",
  insights: "I",
};

export function GlobalSearch() {
  const navigate = useNavigate();
  const containerRef = useRef<HTMLDivElement>(null);
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<SearchData | null>(null);

  useClickOutside(containerRef, () => setOpen(false), open);

  // Escape closes the results panel even after focus leaves the input.
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open]);

  const trimmed = query.trim();

  useEffect(() => {
    setError(null);
    if (trimmed.length < 2) {
      setData(null);
      setLoading(false);
      return;
    }
    const key = trimmed.toLowerCase();
    const cached = cache.get(key);
    if (cached) {
      setData(cached);
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    const timer = window.setTimeout(() => {
      globalSearch(trimmed, controller.signal)
        .then((result) => {
          if (controller.signal.aborted) return;
          cache.set(key, result);
          setData(result);
          setLoading(false);
          setError(null);
        })
        .catch((reason: unknown) => {
          if (controller.signal.aborted) return;
          setError(errorMessage(reason));
          setLoading(false);
        });
    }, 300);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [trimmed]);

  const goTo = (route: string) => {
    navigate(route);
    setOpen(false);
    setQuery("");
    setData(null);
  };

  return (
    <div
      ref={containerRef}
      className="relative order-last w-full transition-[width] duration-[220ms] ease-out sm:order-none sm:w-56 sm:focus-within:w-80 lg:w-64 lg:focus-within:w-96"
    >
      <Search
        size={15}
        className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
      />
      <input
        type="search"
        value={query}
        onChange={(event) => {
          setQuery(event.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={(event) => {
          if (event.key === "Escape") setOpen(false);
        }}
        placeholder="Search metrics, customers, products, insights…"
        aria-label="Global search"
        className="input-field pl-9 pr-8"
      />
      {query && (
        <button
          type="button"
          onClick={() => {
            setQuery("");
            setData(null);
            setOpen(false);
          }}
          className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-ink-700 dark:hover:bg-white/5 dark:hover:text-slate-200"
          aria-label="Clear global search"
        >
          <X size={13} />
        </button>
      )}

      {open && trimmed.length >= 2 && (
        <div className="vx-popover absolute left-0 top-full z-50 mt-2 w-full overflow-hidden rounded-xl border border-line bg-surface shadow-pop sm:left-auto sm:right-0 sm:w-[420px]">
          <div className="max-h-[65vh] overflow-y-auto">
            {loading && (
              <div className="flex items-center gap-2 px-4 py-5 text-xs text-slate-500 dark:text-slate-400">
                <Loader2 size={14} className="animate-spin" /> Searching…
              </div>
            )}
            {!loading && error && (
              <div className="px-4 py-4">
                <p className="text-xs font-medium text-red-700 dark:text-red-400">Search failed</p>
                <p className="mt-0.5 text-xs text-red-600 dark:text-red-400">{error}</p>
              </div>
            )}
            {!loading && !error && data && data.total === 0 && (
              <div className="px-4 py-5">
                <p className="text-xs font-medium text-ink-900 dark:text-ink-100">No results for “{trimmed}”</p>
                <p className="mt-1 text-2xs leading-relaxed text-slate-500 dark:text-slate-400">
                  Try a customer name, customer or order ID, product, city, metric, recommendation,
                  insight or report name.
                </p>
              </div>
            )}
            {!loading && !error && data && data.total > 0 && (
              <div>
                {data.groups.map((group) => (
                  <div key={group.kind} className="border-b border-line/70 last:border-b-0 dark:border-white/5">
                    <p className="px-4 pb-1 pt-2.5 text-2xs font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
                      {group.label}
                    </p>
                    <ul>
                      {group.results.map((result) => (
                        <li key={`${group.kind}-${result.id}`}>
                          <button
                            type="button"
                            onClick={() => goTo(result.route)}
                            className="flex w-full items-start gap-2.5 px-4 py-2 text-left transition-colors duration-150 hover:bg-slate-50 dark:hover:bg-white/5"
                          >
                            <span
                              className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-2xs font-semibold ${KIND_ICONS[group.kind] ?? "bg-slate-100 text-slate-600 dark:bg-white/5 dark:text-slate-300"}`}
                            >
                              {KIND_GLYPH[group.kind] ?? "•"}
                            </span>
                            <span className="min-w-0 flex-1">
                              <span className="block truncate text-xs font-medium text-ink-900 dark:text-ink-100">
                                {result.title}
                              </span>
                              <span className="block truncate text-2xs text-slate-500 dark:text-slate-400">
                                {result.subtitle}
                              </span>
                            </span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            )}
          </div>
          <p className="border-t border-line bg-slate-50/60 px-4 py-2 text-2xs text-slate-400 dark:border-white/10 dark:bg-white/[0.02] dark:text-slate-500">
            {data && !loading && !error
              ? `${data.total} result${data.total === 1 ? "" : "s"} across customers, products, orders, recommendations, reports, cities, metrics and insights`
              : "Searches metrics, customers, products, orders, recommendations, insights, reports and cities"}
          </p>
        </div>
      )}
    </div>
  );
}
