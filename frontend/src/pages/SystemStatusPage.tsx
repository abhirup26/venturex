import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Loader2, RefreshCw, XCircle } from "lucide-react";

import { ErrorPanel } from "@/components/common/States";
import { useAuth } from "@/context/auth-context";
import { errorMessage, getJson, http } from "@/services/api";

interface HealthData {
  success?: boolean;
  status?: string;
  service?: string;
  version?: string;
  database?: string;
  maintenance?: boolean;
  checked_at?: string;
}

interface ReadyData {
  success?: boolean;
  status?: string;
  database?: string;
}

interface MetricsData {
  app?: {
    environment?: string;
    python?: string;
    uptime_seconds?: number;
    memory_rss_mb?: number | null;
    cpu_seconds_total?: number | null;
  };
  database?: {
    connected?: boolean;
    dialect?: string;
    version?: string;
    latency_ms?: number;
    migration?: string | null;
    pool_checkedout?: number;
    pool_size?: number;
  };
  maintenance?: { active?: boolean; reason?: string | null };
  requests?: { requests_total?: number; responses_5xx?: number; unhandled_errors?: number };
  auth?: { failed_logins_last_hour?: number; failed_logins_last_24h?: number };
  backups?: {
    backup_count?: number;
    latest_backup?: { name?: string; created_at?: string } | null;
    last_restore?: { status?: string; at?: string; backup?: string } | null;
  };
  scheduler?: { enabled?: boolean; schedules_total?: number; schedules_failed?: number };
  disk?: { free_percent?: number | null };
}

function formatUptime(seconds: number | undefined): string {
  if (seconds === undefined) return "—";
  const total = Math.floor(seconds);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  if (hours > 0) return `${hours}h ${minutes}m`;
  if (minutes > 0) return `${minutes}m ${secs}s`;
  return `${secs}s`;
}

export default function SystemStatusPage() {
  const { isAdmin } = useAuth();
  const [health, setHealth] = useState<HealthData | null>(null);
  const [ready, setReady] = useState<ReadyData | null>(null);
  const [metrics, setMetrics] = useState<MetricsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback((signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    const requests: Promise<unknown>[] = [
      http.get<HealthData>("/health", { signal }),
      http.get<ReadyData>("/ready", { signal }),
    ];
    if (isAdmin) {
      requests.push(getJson<MetricsData>("/admin/system/metrics", undefined, signal));
    }
    Promise.all(requests)
      .then(([healthResponse, readyResponse, metricsData]) => {
        if (signal?.aborted) return;
        const h = healthResponse as { data: HealthData };
        const r = readyResponse as { data: ReadyData };
        setHealth(h.data);
        setReady(r.data);
        setMetrics((metricsData as MetricsData | undefined) ?? null);
      })
      .catch((reason: unknown) => {
        if (signal?.aborted) return;
        setError(errorMessage(reason));
      })
      .finally(() => {
        if (!signal?.aborted) setLoading(false);
      });
  }, [isAdmin]);

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal);
    return () => controller.abort();
  }, [load]);

  const healthy =
    (health?.status === "ok" || health?.status === "maintenance") && health?.database === "connected";
  const readyOk = ready?.status === "ready";
  const maintenance = health?.maintenance === true || metrics?.maintenance?.active === true;

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-ink-900">System Status</h2>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Live health, readiness and runtime checks for the API and database.
          </p>
        </div>
        <button type="button" onClick={() => load()} disabled={loading} className="btn-ghost disabled:opacity-60">
          {loading ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />}
          Refresh
        </button>
      </div>

      {maintenance && (
        <p
          role="status"
          className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800"
        >
          Maintenance mode is active{metrics?.maintenance?.reason ? `: ${metrics.maintenance.reason}` : ""}.
          API writes are paused until the database restore finishes.
        </p>
      )}

      {error ? (
        <div className="card p-5">
          <ErrorPanel message={error} onRetry={() => load()} />
        </div>
      ) : loading && !health ? (
        <div className="card flex items-center gap-2 p-5 text-sm text-slate-500 dark:text-slate-400">
          <Loader2 size={16} className="animate-spin" /> Checking system status…
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <section className="card p-5">
              <div className="flex items-center gap-2">
                {healthy ? (
                  <CheckCircle2 size={18} className="text-emerald-600" />
                ) : (
                  <XCircle size={18} className="text-red-600" />
                )}
                <h3 className="section-title">API health</h3>
              </div>
              <dl className="mt-4 space-y-2 text-sm">
                <div className="flex justify-between gap-3">
                  <dt className="text-slate-500 dark:text-slate-400">Status</dt>
                  <dd className="font-medium text-ink-900">{health?.status ?? "Unknown"}</dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-slate-500 dark:text-slate-400">Database</dt>
                  <dd className="font-medium text-ink-900">{health?.database ?? "Unknown"}</dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-slate-500 dark:text-slate-400">Service</dt>
                  <dd className="font-medium text-ink-900">{health?.service ?? "—"}</dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-slate-500 dark:text-slate-400">Version</dt>
                  <dd className="font-medium text-ink-900">{health?.version ?? "—"}</dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-slate-500 dark:text-slate-400">Checked at</dt>
                  <dd className="text-xs text-slate-600 dark:text-slate-300">
                    {health?.checked_at ? new Date(health.checked_at).toLocaleString() : "—"}
                  </dd>
                </div>
              </dl>
            </section>

            <section className="card p-5">
              <div className="flex items-center gap-2">
                {readyOk ? (
                  <CheckCircle2 size={18} className="text-emerald-600" />
                ) : (
                  <XCircle size={18} className="text-red-600" />
                )}
                <h3 className="section-title">Readiness</h3>
              </div>
              <dl className="mt-4 space-y-2 text-sm">
                <div className="flex justify-between gap-3">
                  <dt className="text-slate-500 dark:text-slate-400">Status</dt>
                  <dd className="font-medium text-ink-900">{ready?.status ?? "Unknown"}</dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-slate-500 dark:text-slate-400">Ready</dt>
                  <dd className="font-medium text-ink-900">{readyOk ? "Yes" : "No"}</dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-slate-500 dark:text-slate-400">Maintenance</dt>
                  <dd className="font-medium text-ink-900">{maintenance ? "Yes" : "No"}</dd>
                </div>
              </dl>
            </section>
          </div>

          {metrics && (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <section className="card p-5">
                <h3 className="section-title">Runtime and database</h3>
                <dl className="mt-4 space-y-2 text-sm">
                  <div className="flex justify-between gap-3">
                    <dt className="text-slate-500 dark:text-slate-400">Environment</dt>
                    <dd className="font-medium text-ink-900">{metrics.app?.environment ?? "—"}</dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-slate-500 dark:text-slate-400">Uptime</dt>
                    <dd className="font-medium text-ink-900">{formatUptime(metrics.app?.uptime_seconds)}</dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-slate-500 dark:text-slate-400">Memory (RSS)</dt>
                    <dd className="font-medium text-ink-900">
                      {metrics.app?.memory_rss_mb != null ? `${metrics.app.memory_rss_mb} MB` : "—"}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-slate-500 dark:text-slate-400">CPU time</dt>
                    <dd className="font-medium text-ink-900">
                      {metrics.app?.cpu_seconds_total != null ? `${metrics.app.cpu_seconds_total} s` : "—"}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-slate-500 dark:text-slate-400">Database</dt>
                    <dd className="font-medium text-ink-900">
                      {metrics.database?.connected
                        ? `${metrics.database?.dialect ?? "db"} · ${metrics.database?.latency_ms ?? "—"} ms`
                        : "unavailable"}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-slate-500 dark:text-slate-400">Schema revision</dt>
                    <dd className="text-xs text-slate-600 dark:text-slate-300">{metrics.database?.migration ?? "—"}</dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-slate-500 dark:text-slate-400">Requests served</dt>
                    <dd className="font-medium text-ink-900">{metrics.requests?.requests_total ?? 0}</dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-slate-500 dark:text-slate-400">Server errors</dt>
                    <dd className="font-medium text-ink-900">{metrics.requests?.responses_5xx ?? 0}</dd>
                  </div>
                </dl>
              </section>

              <section className="card p-5">
                <h3 className="section-title">Security, backups and jobs</h3>
                <dl className="mt-4 space-y-2 text-sm">
                  <div className="flex justify-between gap-3">
                    <dt className="text-slate-500 dark:text-slate-400">Failed logins (1h / 24h)</dt>
                    <dd className="font-medium text-ink-900">
                      {metrics.auth?.failed_logins_last_hour ?? 0} / {metrics.auth?.failed_logins_last_24h ?? 0}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-slate-500 dark:text-slate-400">Backups stored</dt>
                    <dd className="font-medium text-ink-900">{metrics.backups?.backup_count ?? 0}</dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-slate-500 dark:text-slate-400">Latest backup</dt>
                    <dd className="max-w-[60%] truncate text-xs text-slate-600 dark:text-slate-300">
                      {metrics.backups?.latest_backup?.name ?? "—"}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-slate-500 dark:text-slate-400">Last restore</dt>
                    <dd className="font-medium text-ink-900">
                      {metrics.backups?.last_restore?.status ?? "none"}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-slate-500 dark:text-slate-400">Scheduled reports</dt>
                    <dd className="font-medium text-ink-900">
                      {metrics.scheduler?.schedules_total ?? 0}
                      {metrics.scheduler?.schedules_failed ? ` (${metrics.scheduler.schedules_failed} failed)` : ""}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-slate-500 dark:text-slate-400">Scheduler worker</dt>
                    <dd className="font-medium text-ink-900">
                      {metrics.scheduler?.enabled ? "Running" : "Disabled"}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-slate-500 dark:text-slate-400">Disk free</dt>
                    <dd className="font-medium text-ink-900">
                      {metrics.disk?.free_percent != null ? `${metrics.disk.free_percent}%` : "—"}
                    </dd>
                  </div>
                </dl>
              </section>
            </div>
          )}
        </>
      )}
    </div>
  );
}
