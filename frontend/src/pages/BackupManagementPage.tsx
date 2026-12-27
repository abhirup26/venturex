import { useCallback, useEffect, useRef, useState } from "react";
import { DatabaseBackup, Loader2, RefreshCw, RotateCcw, Upload } from "lucide-react";

import { EmptyPanel, ErrorPanel } from "@/components/common/States";
import { errorMessage, getJson, http, postJson } from "@/services/api";
import { useAuth } from "@/context/auth-context";
import { roleLabel } from "@/lib/permissions";

interface BackupItem {
  name: string;
  path: string;
  size_bytes: number;
  format?: string | null;
  created_at?: string | null;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function formatDate(value?: string | null): string {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}

export default function BackupManagementPage() {
  const { user, canManageBackups } = useAuth();
  const [items, setItems] = useState<BackupItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [restoring, setRestoring] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [restoreFile, setRestoreFile] = useState<File | null>(null);
  const [restoreConfirmed, setRestoreConfirmed] = useState(false);
  const fileInput = useRef<HTMLInputElement | null>(null);

  const load = useCallback((signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    getJson<{ items: BackupItem[] }>("/admin/backups", undefined, signal)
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

  async function createBackup() {
    setCreating(true);
    setError(null);
    setNotice(null);
    try {
      const data = await postJson<{ backup_file: string; name?: string; format?: string }>("/admin/backup");
      setNotice(`Backup created: ${data.name ?? data.backup_file.split("/").pop() ?? data.backup_file}`);
      load();
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setCreating(false);
    }
  }

  async function restoreBackup() {
    if (!restoreFile || !restoreConfirmed) return;
    setRestoring(true);
    setError(null);
    setNotice(null);
    try {
      const body = new FormData();
      body.append("file", restoreFile);
      const response = await http.post("/admin/restore", body, { params: { confirm: true } });
      const safety = (response.data?.data?.safety_backup as string | undefined) ?? "";
      setNotice(
        `Database restored${safety ? ` (safety copy: ${safety.split("/").pop()})` : ""}. Reload the page. If your session ended, sign in again.`
      );
      setRestoreFile(null);
      setRestoreConfirmed(false);
      if (fileInput.current) fileInput.current.value = "";
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setRestoring(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-ink-900">Backup Management</h2>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Create, list and restore database backups. Admin access only.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => load()} disabled={loading} className="btn-ghost disabled:opacity-60">
            {loading ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />}
            Refresh
          </button>
          {canManageBackups && (
            <button type="button" onClick={createBackup} disabled={creating} className="btn-primary disabled:opacity-60">
              {creating ? <Loader2 size={14} className="animate-spin" /> : <DatabaseBackup size={14} />}
              {creating ? "Creating…" : "Create backup"}
            </button>
          )}
        </div>
      </div>

      {!canManageBackups && (
        <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
          Your role ({roleLabel(user?.role)}) cannot manage database backups. Admins and above can create and restore backups.
        </p>
      )}

      {notice && (
        <p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
          {notice}
        </p>
      )}

      <section className="card overflow-hidden">
        {loading && items.length === 0 ? (
          <div className="flex items-center gap-2 p-5 text-sm text-slate-500 dark:text-slate-400">
            <Loader2 size={16} className="animate-spin" /> Loading backups…
          </div>
        ) : error && items.length === 0 ? (
          <div className="p-5">
            <ErrorPanel message={error} onRetry={() => load()} />
          </div>
        ) : items.length === 0 ? (
          <EmptyPanel message="No backups exist yet. Select Create backup to make the first one." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[560px] text-left text-xs">
              <thead className="bg-slate-50 text-2xs uppercase tracking-wider text-slate-500 dark:text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">Backup file</th>
                  <th className="px-4 py-2.5">Format</th>
                  <th className="px-4 py-2.5">Created</th>
                  <th className="px-4 py-2.5">Size</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line/70">
                {items.map((item) => (
                  <tr key={item.name}>
                    <td className="px-4 py-2.5 font-medium text-ink-900">{item.name}</td>
                    <td className="px-4 py-2.5 text-slate-600 dark:text-slate-300">{item.format ?? "—"}</td>
                    <td className="px-4 py-2.5 text-slate-600 dark:text-slate-300">{formatDate(item.created_at)}</td>
                    <td className="px-4 py-2.5 tabular-nums text-slate-600 dark:text-slate-300">
                      {formatBytes(item.size_bytes)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {error && items.length > 0 && (
        <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {error}
        </p>
      )}

      {canManageBackups && (
        <section className="card p-5">
          <div className="flex items-start gap-3">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-600">
              <RotateCcw size={17} />
            </span>
            <div className="min-w-0">
              <h3 className="section-title">Restore database</h3>
              <p className="section-subtitle">
                Upload a SQLite (.db), PostgreSQL archive (.dump) or legacy JSON backup. The file is
                validated and a safety copy is stored before the active database changes. The restore
                runs inside a transaction and signs sessions out.
              </p>
            </div>
          </div>
          <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="restore-file" className="text-xs font-medium text-slate-600 dark:text-slate-300">
                Backup file
              </label>
              <input
                id="restore-file"
                ref={fileInput}
                type="file"
                accept=".db,.dump,.json,application/octet-stream,application/json"
                onChange={(event) => setRestoreFile(event.target.files?.[0] ?? null)}
                className="mt-1 block w-full text-xs text-slate-600 dark:text-slate-300"
              />
            </div>
            <label className="flex items-start gap-2 self-end text-xs text-slate-600 dark:text-slate-300">
              <input
                type="checkbox"
                checked={restoreConfirmed}
                onChange={(event) => setRestoreConfirmed(event.target.checked)}
                className="mt-0.5 h-4 w-4 accent-blue-600"
              />
              <span>I understand this replaces all live records with the uploaded backup.</span>
            </label>
          </div>
          <button
            type="button"
            onClick={restoreBackup}
            disabled={!restoreFile || !restoreConfirmed || restoring}
            className="btn-primary mt-4 disabled:opacity-60"
          >
            {restoring ? <Loader2 size={14} className="animate-spin" /> : <Upload size={14} />}
            {restoring ? "Restoring…" : "Restore database"}
          </button>
        </section>
      )}
    </div>
  );
}
