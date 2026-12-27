import { useCallback, useEffect, useState } from "react";
import { Loader2, RefreshCw, Search } from "lucide-react";

import { EmptyPanel, ErrorPanel } from "@/components/common/States";
import { errorMessage, getJson } from "@/services/api";

interface AuditItem {
  id: number;
  user_id: number | null;
  action: string;
  entity_type: string | null;
  entity_id: string | null;
  details?: string | null;
  status?: string | null;
  ip_address?: string | null;
  created_at: string;
}

export default function AuditLogsPage() {
  const [items, setItems] = useState<AuditItem[]>([]);
  const [search, setSearch] = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(
    (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      getJson<{ items: AuditItem[] }>(
        "/admin/audit-logs",
        { search: appliedSearch.trim() || undefined, limit: 200 },
        signal
      )
        .then((data) => {
          if (!signal?.aborted) setItems(data.items ?? []);
        })
        .catch((reason: unknown) => {
          if (signal?.aborted) return;
          setError(errorMessage(reason));
        })
        .finally(() => {
          if (!signal?.aborted) setLoading(false);
        });
    },
    [appliedSearch]
  );

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal);
    return () => controller.abort();
  }, [load]);

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-ink-900">Audit Logs</h2>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Login, backup, settings and data changes recorded by the API. Admin access only.
          </p>
        </div>
        <button type="button" onClick={() => load()} disabled={loading} className="btn-ghost disabled:opacity-60">
          {loading ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />}
          Refresh
        </button>
      </div>

      <form
        className="card flex flex-wrap items-center gap-2 p-3"
        onSubmit={(event) => {
          event.preventDefault();
          setAppliedSearch(search);
        }}
      >
        <div className="relative min-w-[220px] flex-1">
          <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search action, entity or details"
            aria-label="Search audit logs"
            className="input-field pl-9"
          />
        </div>
        <button type="submit" className="btn-primary">
          Search
        </button>
        {appliedSearch && (
          <button
            type="button"
            className="btn-ghost"
            onClick={() => {
              setSearch("");
              setAppliedSearch("");
            }}
          >
            Clear
          </button>
        )}
      </form>

      <section className="card overflow-hidden">
        {loading && items.length === 0 ? (
          <div className="flex items-center gap-2 p-5 text-sm text-slate-500 dark:text-slate-400">
            <Loader2 size={16} className="animate-spin" /> Loading audit logs…
          </div>
        ) : error ? (
          <div className="p-5">
            <ErrorPanel message={error} onRetry={() => load()} />
          </div>
        ) : items.length === 0 ? (
          <EmptyPanel message="No audit log entries match this search." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-xs">
              <thead className="bg-slate-50 text-2xs uppercase tracking-wider text-slate-500 dark:text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">Time</th>
                  <th className="px-4 py-2.5">User</th>
                  <th className="px-4 py-2.5">Action</th>
                  <th className="px-4 py-2.5">Entity</th>
                  <th className="px-4 py-2.5">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line/70">
                {items.map((item) => (
                  <tr key={item.id} className="align-top">
                    <td className="whitespace-nowrap px-4 py-2.5 text-slate-500 dark:text-slate-400">
                      {new Date(item.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-2.5 text-slate-600 dark:text-slate-300">{item.user_id ?? "—"}</td>
                    <td className="px-4 py-2.5 font-medium text-ink-900">
                      {item.action}
                      {item.status && item.status !== "success" && (
                        <span className="ml-1 text-red-600">({item.status})</span>
                      )}
                    </td>
                    <td className="px-4 py-2.5 text-slate-600 dark:text-slate-300">
                      {item.entity_type ? `${item.entity_type}:${item.entity_id ?? "—"}` : "—"}
                    </td>
                    <td className="break-words px-4 py-2.5 text-slate-500 dark:text-slate-400">{item.details ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
