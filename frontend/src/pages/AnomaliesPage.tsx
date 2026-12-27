import { useCallback, useEffect, useState } from "react";
import { Loader2, RefreshCw } from "lucide-react";

import { ErrorPanel } from "@/components/common/States";
import { errorMessage, getJson } from "@/services/api";

export default function AnomaliesPage() {
  const [data, setData] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    getJson<unknown>("/ai/anomalies", undefined, controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setData(result);
      })
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return;
        setError(errorMessage(reason));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const cleanup = load();
    return cleanup;
  }, [load]);

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-ink-900">Business Anomalies</h2>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Anomalies detected from the current database records by the backend rules.
          </p>
        </div>
        <button type="button" onClick={() => load()} disabled={loading} className="btn-ghost disabled:opacity-60">
          {loading ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />}
          Refresh
        </button>
      </div>

      {loading && data == null ? (
        <div className="card flex items-center gap-2 p-5 text-sm text-slate-500 dark:text-slate-400">
          <Loader2 size={16} className="animate-spin" /> Loading anomalies…
        </div>
      ) : error ? (
        <div className="card p-5">
          <ErrorPanel message={error} onRetry={() => load()} />
        </div>
      ) : data == null ? (
        <div className="card p-5 text-sm text-slate-500 dark:text-slate-400">No anomaly data is available.</div>
      ) : (
        <section className="card p-4">
          <pre className="max-h-[65vh] overflow-auto rounded-lg bg-slate-50 p-3 text-xs text-slate-700 dark:text-slate-300">
            {JSON.stringify(data, null, 2)}
          </pre>
        </section>
      )}
    </div>
  );
}
