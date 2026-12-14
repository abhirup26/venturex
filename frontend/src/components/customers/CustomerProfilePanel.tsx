import { useEffect } from "react";
import { Loader2, ShieldAlert, X } from "lucide-react";

import { ErrorPanel, InsightSkeleton } from "@/components/common/States";
import { riskStyle, segmentColor } from "@/components/customers/customerUi";
import type { CustomerProfile } from "@/types/customers";
import { formatDate, formatINR, formatNumber } from "@/utils/format";

interface CustomerProfilePanelProps {
  customerId: string | null;
  profile: CustomerProfile | null;
  loading: boolean;
  error: string | null;
  onClose: () => void;
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-line bg-slate-50/60 px-2.5 py-2">
      <p className="text-2xs font-semibold uppercase tracking-wider text-slate-400">{label}</p>
      <p className="mt-0.5 truncate text-sm font-medium tabular-nums text-ink-900" title={value}>
        {value}
      </p>
    </div>
  );
}

export function CustomerProfilePanel({
  customerId,
  profile,
  loading,
  error,
  onClose,
}: CustomerProfilePanelProps) {
  useEffect(() => {
    if (!customerId) return;
    const handler = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [customerId, onClose]);

  if (!customerId) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-label="Customer profile">
      <button
        type="button"
        className="absolute inset-0 bg-slate-900/40"
        onClick={onClose}
        aria-label="Close profile"
      />
      <aside className="relative h-full w-full max-w-[560px] overflow-y-auto bg-white shadow-xl">
        <header className="sticky top-0 z-10 flex items-start justify-between gap-3 border-b border-line bg-white px-5 py-4">
          <div className="min-w-0">
            <p className="text-2xs font-medium uppercase tracking-[0.1em] text-slate-400">
              Customer profile
            </p>
            <h2 className="truncate text-[17px] font-semibold tracking-tight text-ink-900">
              {profile?.name ?? customerId}
            </h2>
            <p className="mt-0.5 text-2xs text-slate-500">
              {profile ? `${profile.customer_id} · ${profile.city}` : customerId}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="btn-quiet -mr-1 px-2"
            aria-label="Close profile"
          >
            <X size={18} />
          </button>
        </header>

        <div className="space-y-4 px-5 py-4">
          {loading && !profile && (
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <Loader2 size={14} className="animate-spin" /> Loading profile…
            </div>
          )}
          {loading && !profile && <InsightSkeleton />}
          {error && !profile && <ErrorPanel message={error} compact />}

          {profile && (
            <>
              <section className="flex flex-wrap items-center gap-1.5">
                {profile.window.rfm_segment ? (
                  <span
                    className="inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 text-2xs font-semibold text-white"
                    style={{ backgroundColor: segmentColor(profile.window.rfm_segment) }}
                  >
                    {profile.window.rfm_segment}
                  </span>
                ) : (
                  <span className="badge border border-line bg-slate-50 text-slate-500">
                    Not scored in this window
                  </span>
                )}
                {profile.risk.level && (
                  <span className={`badge border ${riskStyle(profile.risk.level)}`}>
                    {profile.risk.level} inactivity risk
                  </span>
                )}
                {profile.window.rfm_code && (
                  <span className="chip">RFM {profile.window.rfm_code}</span>
                )}
              </section>

              <section>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Identity
                </h3>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  <Stat label="Customer ID" value={profile.customer_id} />
                  <Stat label="City" value={profile.city} />
                  <Stat label="Registered" value={formatDate(profile.signup_date)} />
                  <Stat label="Email (synthetic)" value={profile.email} />
                </div>
              </section>

              <section>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Selected window
                </h3>
                <p className="mt-0.5 text-2xs text-slate-400">
                  {formatDate(profile.window.start)} – {formatDate(profile.window.end)}
                </p>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  <Stat label="Orders" value={formatNumber(profile.window.orders)} />
                  <Stat label="Spend" value={formatINR(profile.window.revenue)} />
                  <Stat
                    label="Days since last order"
                    value={
                      profile.window.recency_days === null
                        ? "—"
                        : formatNumber(profile.window.recency_days)
                    }
                  />
                  <Stat
                    label="RFM scores (R/F/M)"
                    value={
                      profile.window.r_score === null
                        ? "—"
                        : `${profile.window.r_score} / ${profile.window.f_score} / ${profile.window.m_score}`
                    }
                  />
                </div>
              </section>

              <section>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Lifetime (all recorded orders)
                </h3>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  <Stat label="Total orders" value={formatNumber(profile.lifetime.orders)} />
                  <Stat label="Total spending" value={formatINR(profile.lifetime.revenue)} />
                  <Stat label="Average order value" value={formatINR(profile.lifetime.avg_order_value)} />
                  <Stat label="Last order" value={formatDate(profile.lifetime.last_order_date)} />
                </div>
              </section>

              <section>
                <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  <ShieldAlert size={12} /> Why this risk level
                </h3>
                <ul className="mt-2 space-y-1">
                  {profile.risk.reasons.length === 0 && (
                    <li className="text-2xs text-slate-500">
                      This customer has no completed order in the window, so no risk rule was
                      applied.
                    </li>
                  )}
                  {profile.risk.reasons.map((reason, index) => (
                    <li
                      key={index}
                      className="flex items-start gap-1.5 text-2xs leading-relaxed text-slate-600"
                    >
                      <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-slate-400" />
                      {reason}
                    </li>
                  ))}
                </ul>
                <p className="mt-1.5 text-2xs text-slate-400">
                  Inactivity-based rule, not confirmed churn and not a machine-learning prediction.
                </p>
              </section>

              <section>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Purchase history
                </h3>
                <div className="mt-2 overflow-x-auto">
                  <table className="w-full min-w-[300px] border-collapse">
                    <thead>
                      <tr>
                        <th className="table-header pr-2">Order</th>
                        <th className="table-header px-2">Date</th>
                        <th className="table-header px-2 text-right">Value</th>
                      </tr>
                    </thead>
                    <tbody>
                      {profile.purchase_history.length === 0 && (
                        <tr>
                          <td colSpan={3} className="table-cell px-2 text-2xs text-slate-500">
                            No completed orders on record for this customer.
                          </td>
                        </tr>
                      )}
                      {profile.purchase_history.map((order) => (
                        <tr key={order.order_id} className="hover:bg-slate-50/70">
                          <td className="table-cell px-2 text-xs">{order.order_id}</td>
                          <td className="table-cell px-2 text-xs">{formatDate(order.order_date)}</td>
                          <td className="table-cell px-2 text-right text-xs tabular-nums">
                            {formatINR(order.order_value)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {profile.purchase_history_truncated && (
                  <p className="mt-1 text-2xs text-slate-400">
                    Showing the 50 most recent completed orders.
                  </p>
                )}
              </section>

              <p className="border-t border-line/70 pt-2.5 text-2xs leading-relaxed text-slate-400">
                {profile.note}
              </p>
            </>
          )}
        </div>
      </aside>
    </div>
  );
}
