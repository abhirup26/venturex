import type { LucideIcon } from "lucide-react";
import {
  AlertTriangle,
  BadgeCheck,
  Coins,
  Repeat2,
  UserPlus,
  UserRoundCheck,
  Users,
  UserX,
} from "lucide-react";

import { ErrorPanel, KpiSkeletonGrid } from "@/components/common/States";
import type { ClvData, CustomerSummaryData } from "@/types/customers";
import {
  formatINR,
  formatINRShort,
  formatNumber,
  formatPercent,
} from "@/utils/format";

interface CardProps {
  label: string;
  value: string;
  hint: string;
  icon: LucideIcon;
  footer?: string;
  tone?: "default" | "warning";
}

function KpiCard({ label, value, hint, icon: Icon, footer, tone = "default" }: CardProps) {
  return (
    <article className="kpi-card hover:border-slate-300">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-xs font-medium text-slate-500">{label}</p>
          <p
            className={[
              "mt-1.5 truncate text-[24px] font-semibold leading-none tracking-tight tabular-nums",
              tone === "warning" ? "text-amber-600" : "text-ink-900",
            ].join(" ")}
            title={value}
          >
            {value}
          </p>
          <p className="mt-2 line-clamp-2 text-2xs leading-relaxed text-slate-400">{hint}</p>
        </div>
        <span
          className={[
            "flex h-9 w-9 shrink-0 items-center justify-center rounded-lg",
            tone === "warning"
              ? "bg-amber-50 text-amber-600"
              : "bg-blue-50 text-blue-600",
          ].join(" ")}
        >
          <Icon size={17} strokeWidth={1.9} />
        </span>
      </div>
      <div className="mt-3 flex min-h-[18px] items-center justify-between gap-2 border-t border-line/70 pt-2.5">
        <span className="text-2xs text-slate-400">{footer ?? "INR · synthetic demo data"}</span>
      </div>
    </article>
  );
}

interface CustomerKpisProps {
  summary: CustomerSummaryData | null;
  clv: ClvData | null;
  error?: string | null;
  onRetry: () => void;
}

export function CustomerKpis({ summary, clv, error, onRetry }: CustomerKpisProps) {
  if (error && !summary) return <ErrorPanel message={error} onRetry={onRetry} compact />;
  if (!summary) return <KpiSkeletonGrid />;

  const activeShare =
    summary.total_registered_customers > 0
      ? (summary.active_customers / summary.total_registered_customers) * 100
      : null;

  const cards: CardProps[] = [
    {
      label: "Total registered customers",
      value: formatNumber(summary.total_registered_customers),
      hint: `${formatNumber(summary.customers_without_orders)} have no completed order in this period.`,
      icon: Users,
      footer: "Every customer row in the demo database",
    },
    {
      label: "Active customers",
      value: formatNumber(summary.active_customers),
      hint: `${formatPercent(activeShare, 1)} of registered customers ordered in the period.`,
      icon: UserRoundCheck,
      footer: "≥1 completed, non-returned order",
    },
    {
      label: "New customers",
      value: formatNumber(summary.new_customers_first_order),
      hint: "Exactly one completed order in the period — first purchase, not yet repeat.",
      icon: UserPlus,
      footer: "New + returning = active customers",
    },
    {
      label: "Returning customers",
      value: formatNumber(summary.returning_customers),
      hint: `${formatPercent(summary.returning_customer_pct, 1)} of active customers bought more than once.`,
      icon: Repeat2,
      footer: "2+ completed orders in the period",
    },
    {
      label: "Repeat purchase rate",
      value: formatPercent(summary.repeat_purchase_rate_pct, 1),
      hint: "Share of active customers with two or more completed orders.",
      icon: BadgeCheck,
      footer: "Repeat customers ÷ active customers",
    },
    {
      label: "Customer retention rate",
      value:
        summary.retention_rate_pct === null
          ? "Unavailable"
          : formatPercent(summary.retention_rate_pct, 1),
      hint:
        summary.retention_rate_pct === null
          ? "No comparable period has active customers, so retention is not estimated."
          : summary.retention_note ??
            "Active in both this window and the previous equal-length window.",
      icon: UserRoundCheck,
      tone: summary.retention_rate_pct === null ? "warning" : "default",
      footer:
        summary.retention_rate_pct === null
          ? "Needs a comparable period"
          : summary.retention_basis === "window_halves"
            ? "Retained ÷ first-half active"
            : "Retained ÷ previous-window active",
    },
    {
      label: "Average CLV estimate",
      value: formatINRShort(summary.average_clv_estimate),
      hint: `Observed revenue per customer across all recorded orders.${
        clv?.predictive.average_12_month_estimate
          ? ` Arithmetic 12-month projection: ${formatINR(clv.predictive.average_12_month_estimate, { compact: true })}.`
          : ""
      }`,
      icon: Coins,
      footer: "Historical value, not a validated forecast",
    },
    {
      label: "At-risk customers",
      value: formatNumber(summary.at_risk_customers),
      hint: `${formatPercent(summary.at_risk_share_pct, 1)} of active customers meet the high inactivity rule.`,
      icon: summary.at_risk_customers > 0 ? AlertTriangle : UserX,
      tone: summary.at_risk_customers > 0 ? "warning" : "default",
      footer: "Rule-based baseline, not confirmed churn",
    },
  ];

  return (
    <>
      {error && (
        <div className="mb-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
          Some customer data could not be refreshed: {error}
        </div>
      )}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map((card) => (
          <KpiCard key={card.label} {...card} />
        ))}
      </div>
    </>
  );
}
