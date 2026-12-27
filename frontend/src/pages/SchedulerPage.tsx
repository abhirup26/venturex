import { Fragment, useCallback, useEffect, useState } from "react";
import { Loader2, Play, Plus, Power, RefreshCw } from "lucide-react";

import { EmptyPanel, ErrorPanel } from "@/components/common/States";
import { errorMessage, getJson, http, postJson } from "@/services/api";
import { useAuth } from "@/context/auth-context";
import { roleLabel } from "@/lib/permissions";

interface ScheduleItem {
  id: number;
  name: string;
  frequency: string;
  report_type: string;
  enabled: boolean;
  last_run_at: string | null;
  next_run_at: string | null;
  last_status: string | null;
  failure_count?: number;
  created_at: string;
}

interface ScheduleRun {
  id: number;
  schedule_id: number;
  trigger: string;
  status: string;
  attempt: number;
  report_id: string | null;
  error: string | null;
  started_at: string;
  finished_at: string | null;
}

export default function SchedulerPage() {
  const { user, canManageScheduler } = useAuth();
  const [items, setItems] = useState<ScheduleItem[]>([]);
  const [name, setName] = useState("Daily executive report");
  const [frequency, setFrequency] = useState("daily");
  const [reportType, setReportType] = useState("executive");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [runs, setRuns] = useState<Record<number, ScheduleRun[]>>({});
  const [openHistory, setOpenHistory] = useState<number | null>(null);
  const [historyLoading, setHistoryLoading] = useState(false);

  const load = useCallback((signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    getJson<{ items: ScheduleItem[] }>("/scheduler/schedules", undefined, signal)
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
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal);
    return () => controller.abort();
  }, [load]);

  async function create(event: React.FormEvent) {
    event.preventDefault();
    if (name.trim().length < 3) {
      setError("Schedule name must have at least 3 characters.");
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await postJson("/scheduler/schedules", {
        name: name.trim(),
        frequency,
        report_type: reportType,
      });
      setNotice("Schedule created.");
      load();
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function runSchedule(item: ScheduleItem) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const result = await http.post<{ data: { executed: boolean; message?: string } }>(
        `/scheduler/schedules/${item.id}/run`
      );
      setNotice(
        result.data.data?.executed
          ? `Schedule "${item.name}" ran successfully.`
          : result.data.data?.message ?? `Schedule "${item.name}" did not run.`
      );
      load();
      if (openHistory === item.id) {
        const data = await getJson<{ items: ScheduleRun[] }>(`/scheduler/schedules/${item.id}/runs?limit=20`);
        setRuns((current) => ({ ...current, [item.id]: data.items ?? [] }));
      }
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function loadHistory(item: ScheduleItem) {
    if (openHistory === item.id) {
      setOpenHistory(null);
      return;
    }
    setOpenHistory(item.id);
    setHistoryLoading(true);
    setError(null);
    try {
      const data = await getJson<{ items: ScheduleRun[] }>(`/scheduler/schedules/${item.id}/runs?limit=20`);
      setRuns((current) => ({ ...current, [item.id]: data.items ?? [] }));
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setHistoryLoading(false);
    }
  }

  async function toggleSchedule(item: ScheduleItem) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await http.patch(`/scheduler/schedules/${item.id}`, null, {
        params: { enabled: !item.enabled },
      });
      setNotice(`Schedule "${item.name}" ${item.enabled ? "disabled" : "enabled"}.`);
      load();
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-ink-900">Report Scheduler</h2>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Create saved report schedules and run them on demand. Admin access only.
          </p>
        </div>
        <button type="button" onClick={() => load()} disabled={loading} className="btn-ghost disabled:opacity-60">
          {loading ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />}
          Refresh
        </button>
      </div>

      {!canManageScheduler && (
        <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
          Your role ({roleLabel(user?.role)}) is read-only for schedules. Only
          admins and above can create, run or change a schedule.
        </p>
      )}

      <form
        onSubmit={create}
        className="card grid grid-cols-1 gap-3 p-4 md:grid-cols-4"
        aria-hidden={!canManageScheduler ? true : undefined}
        style={{ display: canManageScheduler ? undefined : "none" }}
      >
        <div className="md:col-span-2">
          <label htmlFor="schedule-name" className="text-xs font-medium text-slate-600 dark:text-slate-300">
            Schedule name
          </label>
          <input
            id="schedule-name"
            className="input-field mt-1"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="Daily executive report"
          />
        </div>
        <div>
          <label htmlFor="schedule-frequency" className="text-xs font-medium text-slate-600 dark:text-slate-300">
            Frequency
          </label>
          <select
            id="schedule-frequency"
            className="select-field mt-1"
            value={frequency}
            onChange={(event) => setFrequency(event.target.value)}
          >
            <option value="daily">Daily</option>
            <option value="weekly">Weekly</option>
            <option value="monthly">Monthly</option>
          </select>
        </div>
        <div>
          <label htmlFor="schedule-report-type" className="text-xs font-medium text-slate-600 dark:text-slate-300">
            Report type
          </label>
          <select
            id="schedule-report-type"
            className="select-field mt-1"
            value={reportType}
            onChange={(event) => setReportType(event.target.value)}
          >
            <option value="executive">Executive</option>
            <option value="revenue">Revenue</option>
            <option value="customer">Customer</option>
            <option value="product">Product</option>
            <option value="marketing">Marketing</option>
            <option value="financial">Financial</option>
          </select>
        </div>
        <div className="md:col-span-4">
          {canManageScheduler && (
            <button type="submit" className="btn-primary disabled:opacity-60" disabled={busy}>
              {busy ? <Loader2 size={14} className="animate-spin" /> : <Plus size={14} />}
              Create schedule
            </button>
          )}
        </div>
      </form>

      {notice && (
        <p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
          {notice}
        </p>
      )}

      <section className="card overflow-hidden">
        {loading && items.length === 0 ? (
          <div className="flex items-center gap-2 p-5 text-sm text-slate-500 dark:text-slate-400">
            <Loader2 size={16} className="animate-spin" /> Loading schedules…
          </div>
        ) : error ? (
          <div className="p-5">
            <ErrorPanel message={error} onRetry={() => load()} />
          </div>
        ) : items.length === 0 ? (
          <EmptyPanel message="No schedules exist yet. Create one with the form above." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] text-left text-xs">
              <thead className="bg-slate-50 text-2xs uppercase tracking-wider text-slate-500 dark:text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">Name</th>
                  <th className="px-4 py-2.5">Frequency</th>
                  <th className="px-4 py-2.5">Report</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5">Last run</th>
                  <th className="px-4 py-2.5">Next run</th>
                  <th className="px-4 py-2.5">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line/70">
                {items.map((item) => (
                  <Fragment key={item.id}>
                    <tr>
                      <td className="px-4 py-2.5 font-medium text-ink-900">{item.name}</td>
                      <td className="px-4 py-2.5 capitalize text-slate-600 dark:text-slate-300">{item.frequency}</td>
                      <td className="px-4 py-2.5 capitalize text-slate-600 dark:text-slate-300">{item.report_type}</td>
                      <td className="px-4 py-2.5">
                        <span
                          className={[
                            "badge",
                            item.enabled ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-600 dark:text-slate-300",
                          ].join(" ")}
                        >
                          {item.enabled ? "Enabled" : "Disabled"}
                        </span>
                        {item.last_status && (
                          <span className="ml-2 text-2xs text-slate-500 dark:text-slate-400">{item.last_status}</span>
                        )}
                      </td>
                      <td className="whitespace-nowrap px-4 py-2.5 text-slate-500 dark:text-slate-400">
                        {item.last_run_at ? new Date(item.last_run_at).toLocaleString() : "Never"}
                      </td>
                      <td className="whitespace-nowrap px-4 py-2.5 text-slate-500 dark:text-slate-400">
                        {item.next_run_at ? new Date(item.next_run_at).toLocaleString() : "—"}
                      </td>
                      <td className="px-4 py-2.5">
                        <div className="flex flex-wrap gap-1.5">
                          <button
                            type="button"
                            onClick={() => runSchedule(item)}
                            disabled={busy || !item.enabled || !canManageScheduler}
                            aria-label={`Run ${item.name}`}
                            className="btn-ghost h-7 px-2 text-2xs disabled:opacity-50"
                          >
                            <Play size={12} /> Run
                          </button>
                          <button
                            type="button"
                            onClick={() => toggleSchedule(item)}
                            disabled={busy || !canManageScheduler}
                            aria-label={`${item.enabled ? "Disable" : "Enable"} ${item.name}`}
                            className="btn-ghost h-7 px-2 text-2xs disabled:opacity-50"
                          >
                            <Power size={12} /> {item.enabled ? "Disable" : "Enable"}
                          </button>
                          <button
                            type="button"
                            onClick={() => loadHistory(item)}
                            disabled={historyLoading}
                            aria-label={`History for ${item.name}`}
                            className="btn-ghost h-7 px-2 text-2xs disabled:opacity-50"
                          >
                            {openHistory === item.id ? "Hide history" : "History"}
                          </button>
                        </div>
                      </td>
                    </tr>
                    {openHistory === item.id && (
                      <tr>
                        <td colSpan={7} className="bg-slate-50/60 px-4 py-3">
                          {historyLoading ? (
                            <p className="text-xs text-slate-500 dark:text-slate-400">Loading run history…</p>
                          ) : (runs[item.id]?.length ?? 0) === 0 ? (
                            <p className="text-xs text-slate-500 dark:text-slate-400">No runs recorded for this schedule yet.</p>
                          ) : (
                            <div className="overflow-x-auto">
                              <table className="w-full min-w-[620px] text-left text-2xs">
                                <thead className="text-slate-500 dark:text-slate-400">
                                  <tr>
                                    <th className="py-1">Started</th>
                                    <th className="py-1">Trigger</th>
                                    <th className="py-1">Attempt</th>
                                    <th className="py-1">Status</th>
                                    <th className="py-1">Report</th>
                                    <th className="py-1">Error</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {runs[item.id].map((run) => (
                                    <tr key={run.id} className="border-t border-line dark:border-white/10">
                                      <td className="py-1">{new Date(run.started_at).toLocaleString()}</td>
                                      <td className="py-1 capitalize">{run.trigger}</td>
                                      <td className="py-1">{run.attempt}</td>
                                      <td className="py-1">{run.status}</td>
                                      <td className="py-1 font-mono">{run.report_id ?? "—"}</td>
                                      <td className="py-1 text-red-700">{run.error ?? ""}</td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          )}
                        </td>
                      </tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
