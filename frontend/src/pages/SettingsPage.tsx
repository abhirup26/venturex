import { useEffect, useState } from "react";
import { Database, Loader2, Save, ServerCog, ShieldCheck } from "lucide-react";

import { getSettings, saveSettings } from "@/services/settings";
import type { SettingsData } from "@/types/settings";
import { PageHeader } from "@/components/common/PageHeader";
import { ErrorPanel } from "@/components/common/States";
import { useToast } from "@/context/toast-context";
import { useAuth } from "@/context/auth-context";
import { canManageSettings } from "@/lib/permissions";

function field(
  label: string,
  id: string,
  value: string,
  onChange: (value: string) => void,
  hint?: string
) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-xs font-medium text-slate-600 dark:text-slate-400">
        {label}
      </span>
      <input id={id} value={value} onChange={(event) => onChange(event.target.value)} className="input-field w-full" />
      {hint ? <span className="mt-1 block text-xs text-slate-500 dark:text-slate-500">{hint}</span> : null}
    </label>
  );
}

export function SettingsPage() {
  const { user } = useAuth();
  const editable = canManageSettings(user);
  const [data, setData] = useState<SettingsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const { toast } = useToast();

  function load() {
    setLoading(true);
    setError(null);
    getSettings()
      .then((result) => setData(result))
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Could not load settings."))
      .finally(() => setLoading(false));
  }

  useEffect(load, []);

  function patch(mutator: (settings: SettingsData["settings"]) => SettingsData["settings"]) {
    setData((prev) => (prev ? { ...prev, settings: mutator(prev.settings) } : prev));
  }

  async function handleSave() {
    if (!data) return;
    setSaving(true);
    setStatus(null);
    try {
      const updated = await saveSettings(data.settings);
      setData(updated);
      setStatus("Settings saved");
      toast("success", "Settings saved");
    } catch (err) {
      setStatus(null);
      toast("error", "Could not save settings", err instanceof Error ? err.message : "Unexpected error.");
    } finally {
      setSaving(false);
    }
  }

  const settings = data?.settings;
  const dm = data?.data_management;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Workspace settings"
        description="Profile, regional defaults, dashboard preferences and the backend configuration this workspace talks to."
        period={null}
        loading={loading}
        errorCount={error ? 1 : 0}
        onRetry={load}
      />

      {loading ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="card h-64 skeleton" />
          <div className="card h-64 skeleton" />
        </div>
      ) : error ? (
        <ErrorPanel message={error} onRetry={load} />
      ) : settings ? (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
          <section className="card space-y-4 p-5 sm:p-6">
            <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">Business profile</h2>
            <div className="grid gap-4 sm:grid-cols-2">
              {field("Business name", "business-name", settings.business_profile.business_name, (value) =>
                patch((s) => ({
                  ...s,
                  business_profile: { ...s.business_profile, business_name: value },
                })),
                "Shown on reports and the workspace header."
              )}
              {field("Legal name", "legal-name", settings.business_profile.legal_name, (value) =>
                patch((s) => ({ ...s, business_profile: { ...s.business_profile, legal_name: value } }))
              )}
              {field("Contact email", "contact-email", settings.business_profile.contact_email, (value) =>
                patch((s) => ({ ...s, business_profile: { ...s.business_profile, contact_email: value } }))
              )}
              {field("Support phone", "support-phone", settings.business_profile.support_phone, (value) =>
                patch((s) => ({ ...s, business_profile: { ...s.business_profile, support_phone: value } }))
              )}
              {field("Currency", "currency", settings.regional.currency, (value) =>
                patch((s) => ({ ...s, regional: { ...s.regional, currency: value } }))
              )}
              {field("Locale", "locale", settings.regional.locale, (value) =>
                patch((s) => ({ ...s, regional: { ...s.regional, locale: value } }))
              )}
              {field("Timezone", "timezone", settings.regional.timezone, (value) =>
                patch((s) => ({ ...s, regional: { ...s.regional, timezone: value } }))
              )}
              {field("Date format", "date-format", settings.regional.date_format, (value) =>
                patch((s) => ({ ...s, regional: { ...s.regional, date_format: value } }))
              )}
            </div>
            <div className="flex items-center justify-between gap-3 border-t border-line pt-4 dark:border-white/10">
              <span aria-live="polite" className="text-xs text-slate-500 dark:text-slate-400">
                {editable ? status ?? " " : "You can view settings but cannot change them. Ask a workspace administrator to update this workspace."}
              </span>
              <button type="button" onClick={handleSave} disabled={saving || !editable} className="btn">
                {saving ? <Loader2 size={15} className="animate-spin" /> : <Save size={15} />}
                Save settings
              </button>
            </div>
          </section>

          <div className="space-y-4">
            <section className="card space-y-4 p-5 sm:p-6">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-ink-900 dark:text-ink-100">
                <Database size={16} className="text-blue-600 dark:text-blue-400" />
                PostgreSQL database and import formats
              </h2>
              <div className="grid gap-3 text-sm sm:grid-cols-2">
                <div className="rounded-lg border border-line bg-canvas/60 p-3 dark:border-white/10 dark:bg-white/[0.03]">
                  <p className="text-xs uppercase tracking-wider text-slate-500">Database</p>
                  <p className="mt-1 font-mono text-xs text-ink-700 dark:text-slate-300">{dm?.database ?? "—"}</p>
                </div>
                <div className="rounded-lg border border-line bg-canvas/60 p-3 dark:border-white/10 dark:bg-white/[0.03]">
                  <p className="text-xs uppercase tracking-wider text-slate-500">Backup method</p>
                  <p className="mt-1 font-mono text-xs text-ink-700 dark:text-slate-300">
                    {dm?.backup_method ?? "PostgreSQL pg_dump custom archive"}
                  </p>
                </div>
                <div className="rounded-lg border border-line bg-canvas/60 p-3 sm:col-span-2 dark:border-white/10 dark:bg-white/[0.03]">
                  <p className="text-xs uppercase tracking-wider text-slate-500">Supported import formats</p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {(dm?.supported_import_formats ?? []).map((format) => (
                      <span
                        key={format}
                        className="rounded-full border border-line bg-surface px-2 py-0.5 text-xs text-slate-600 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-300"
                      >
                        {format}
                      </span>
                    ))}
                  </div>
                </div>
                <div className="rounded-lg border border-line bg-canvas/60 p-3 sm:col-span-2 dark:border-white/10 dark:bg-white/[0.03]">
                  <p className="text-xs uppercase tracking-wider text-slate-500">Session cookie</p>
                  <p className="mt-1 font-mono text-xs text-ink-700 dark:text-slate-300">
                    Session cookie: {data?.account_security?.session_cookie ?? "venturex_session"}
                  </p>
                </div>
              </div>
            </section>

            <section className="card p-5 sm:p-6">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-ink-900 dark:text-ink-100">
                <ShieldCheck size={16} className="text-blue-600 dark:text-blue-400" />
                Record counts and storage
              </h2>
              <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3">
                {Object.entries(dm?.record_counts ?? {}).map(([table, count]) => (
                  <div
                    key={table}
                    className="rounded-lg border border-line bg-canvas/60 p-3 dark:border-white/10 dark:bg-white/[0.03]"
                  >
                    <p className="truncate text-xs text-slate-500">{table}</p>
                    <p className="mt-1 text-sm font-semibold tabular-nums text-ink-900 dark:text-ink-100">
                      {count.toLocaleString()}
                    </p>
                  </div>
                ))}
              </div>
            </section>

            <section className="card flex items-start gap-3 p-5 dark:border-white/10">
              <ServerCog size={18} className="mt-0.5 shrink-0 text-blue-600 dark:text-blue-400" />
              <div className="text-xs leading-relaxed text-slate-600 dark:text-slate-400">
                All configuration above is stored by the FastAPI backend and reads the live
                database. The connection details shown are the ones this workspace actually uses;
                nothing is simulated.
              </div>
            </section>
          </div>
        </div>
      ) : null}
    </div>
  );
}