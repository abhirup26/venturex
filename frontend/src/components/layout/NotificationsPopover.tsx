import { AlertTriangle, Info, Loader2 } from "lucide-react";

import { useFilters } from "@/context/filter-context";
import { useNotifications } from "@/hooks/useNotifications";

export function NotificationsPopover() {
  const { filters } = useFilters();
  const { loading, items } = useNotifications(filters, true);

  return (
    <div className="absolute right-0 top-full z-50 mt-2 w-80 max-w-[calc(100vw-2rem)] rounded-xl border border-line bg-surface shadow-pop dark:border-white/10 dark:bg-[#111a2b] max-sm:left-4 max-sm:right-4 max-sm:mt-1 max-sm:w-auto max-sm:max-w-none">
      <div className="flex items-center justify-between border-b border-line px-4 py-3">
        <p className="text-sm font-semibold text-ink-900 dark:text-ink-100">Data notices</p>
        <span className="badge bg-slate-100 text-slate-500">
          {items.length} {items.length === 1 ? "notice" : "notices"}
        </span>
      </div>

      <div className="max-h-80 overflow-y-auto">
        {loading ? (
          <div className="flex items-center gap-2 px-4 py-6 text-sm text-slate-500">
            <Loader2 size={14} className="animate-spin" />
            Checking the latest API responses…
          </div>
        ) : items.length === 0 ? (
          <div className="px-4 py-6 text-sm text-slate-500">
            No data notices for this period.
          </div>
        ) : (
          <ul className="divide-y divide-line">
            {items.map((notice) => (
              <li key={notice.id} className="flex gap-2.5 px-4 py-3">
                {notice.tone === "warning" ? (
                  <AlertTriangle size={15} className="mt-0.5 shrink-0 text-amber-500" />
                ) : (
                  <Info size={15} className="mt-0.5 shrink-0 text-blue-500" />
                )}
                <div>
                  <p className="text-xs font-semibold text-ink-900">{notice.title}</p>
                  <p className="mt-0.5 text-xs leading-relaxed text-slate-500">
                    {notice.body}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      <p className="border-t border-line px-4 py-2.5 text-2xs text-slate-400">
        Generated from the current API response. All data is synthetic demo data.
      </p>
    </div>
  );
}
