import type { ExpansionReportData } from "@/types/market";
import { ChartCard } from "@/components/charts/ChartCard";
import { TableCard } from "@/components/common/DataTable";
import { ErrorPanel } from "@/components/common/States";
import { formatINR, formatNumber } from "@/utils/format";
import {
  Trophy,
  AlertTriangle,
  MapPin,
  Search,
  Building,
  BarChart3,
  RefreshCw,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";


interface ExpansionReportProps {
  report: ExpansionReportData | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  onRefresh: () => void;
}

function Section({
  Icon,
  title,
  items,
  color,
}: {
  Icon: LucideIcon;
  title: string;
  items: string[];
  color: string;
}) {
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2">
        <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs ${color}`}>
          <Icon size={12} strokeWidth={2} />
        </span>
        <h4 className="text-sm font-semibold text-ink-900">{title}</h4>
      </div>
      <ul className="space-y-1.5 pl-7">
        {items.map((item) => (
          <li key={item} className="text-xs leading-relaxed text-slate-600 dark:text-slate-300">
            {item}
          </li>
        ))}
      </ul>
    </div>
  );
}

interface KpiGridProps {
  items: { label: string; value: string; note: string }[];
}

function KpiGrid({ items }: KpiGridProps) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
      {items.map((item) => (
        <div key={item.label} className="rounded-lg border border-slate-200 bg-slate-50/40 p-3 dark:border-white/10 dark:bg-white/[0.03]">
          <p className="text-2xs font-medium text-slate-500 dark:text-slate-400">{item.label}</p>
          <p className="mt-1 text-base font-semibold text-ink-900">{item.value}</p>
          <p className="mt-0.5 text-2xs text-slate-400">{item.note}</p>
        </div>
      ))}
    </div>
  );
}

export function ExpansionReport({
  report,
  loading,
  error,
  onRetry,
  onRefresh,
}: ExpansionReportProps) {
  if (loading && !report) {
    return (
      <ChartCard
        title="Expansion report"
        subtitle="Structured analysis for the selected city."
      >
        <div className="flex items-center justify-center h-40 text-sm text-slate-400">
          Loading report…
        </div>
      </ChartCard>
    );
  }

  if (error && !report) {
    return (
      <ChartCard
        title="Expansion report"
        subtitle="Structured analysis for the selected city."
      >
        <ErrorPanel message={error} onRetry={onRetry} />
      </ChartCard>
    );
  }

  if (!report) {
    return (
      <ChartCard
        title="Expansion report"
        subtitle="Structured analysis for the selected city."
      >
        <div className="flex items-center justify-center h-40 text-sm text-slate-400">
          Select a city to view its expansion report.
        </div>
      </ChartCard>
    );
  }

  const perf = report.existing_performance;

  return (
    <ChartCard
      title={`Expansion report: ${report.city}`}
      subtitle={`City code ${report.city_code} · ${report.data_confidence}`}
      footer={report.note}
    >
      <div className="space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <span
              className={[
                "flex h-12 w-12 shrink-0 items-center justify-center rounded-lg",
                report.opportunity_score !== null && report.opportunity_score >= 60
                  ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300"
                  : report.opportunity_score !== null && report.opportunity_score >= 40
                  ? "bg-amber-50 text-amber-700 dark:bg-amber-500/10 dark:text-amber-300"
                  : "bg-slate-100 text-slate-500 dark:bg-white/[0.07] dark:text-slate-400",
              ].join(" ")}
            >
              <Trophy size={24} />
            </span>
            <div>
              <h3 className="text-lg font-semibold text-ink-900">{report.city}</h3>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Rank #{report.rank} · Score{" "}
                {report.opportunity_score !== null
                  ? `${report.opportunity_score.toFixed(1)} / 100`
                  : "—"}
                {" · "}
                {report.data_confidence}
              </p>
            </div>
          </div>
          {report.rank !== null && (
            <span className="chip">#{report.rank} of 10</span>
          )}
        </div>

        <KpiGrid
          items={[
            {
              label: "Net revenue",
              value: perf.revenue !== null ? formatINR(perf.revenue, { compact: true }) : "—",
              note: perf.orders !== null ? `${perf.orders} orders` : "",
            },
            {
              label: "Gross margin",
              value: perf.gross_margin_pct !== null ? `${perf.gross_margin_pct.toFixed(1)}%` : "—",
              note: perf.gross_profit !== null ? `Gross profit ${formatINR(perf.gross_profit, { compact: true })}` : "",
            },
            {
              label: "Delivery cost/order",
              value: perf.delivery_cost !== null ? `₹${perf.delivery_cost.toFixed(0)}` : "—",
              note: "Real delivery cost from orders data",
            },
            {
              label: "Repeat rate",
              value: perf.repeat_purchase_rate_pct !== null ? `${perf.repeat_purchase_rate_pct.toFixed(1)}%` : "—",
              note: perf.active_customers !== null ? `Active customers ${formatNumber(perf.active_customers)}` : "",
            },
          ]}
        />

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Section
            Icon={Trophy}
            title="Strengths"
            items={report.strengths}
            color="bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300"
          />
          <Section
            Icon={AlertTriangle}
            title="Weaknesses"
            items={report.weaknesses}
            color="bg-rose-50 text-rose-700 dark:bg-rose-500/10 dark:text-rose-300"
          />
          <Section
            Icon={BarChart3}
            title="Existing QuickBite performance"
            items={Object.entries(perf)
              .filter(([, v]) => v !== null)
              .map(([k, v]) => {
                const label =
                  k === "revenue"
                    ? "Net revenue"
                    : k === "orders"
                    ? "Orders"
                    : k === "avg_order_value"
                    ? "Average order value"
                    : k === "gross_profit"
                    ? "Gross profit"
                    : k === "gross_margin_pct"
                    ? "Gross margin"
                    : k === "delivery_cost"
                    ? "Delivery cost per order"
                    : k === "active_customers"
                    ? "Active customers"
                    : k === "repeat_purchase_rate_pct"
                    ? "Repeat purchase rate"
                    : k;
                const moneyKeys = new Set(["revenue", "gross_profit", "avg_order_value", "delivery_cost"]);
                const displayValue =
                  moneyKeys.has(k) ? formatINR(v as number, { compact: true })
                  : k === "gross_margin_pct" || k === "repeat_purchase_rate_pct" ? `${v}%`
                  : formatNumber(v as number);
                return `${label}: ${displayValue}`;
              })}
            color="bg-blue-50 text-blue-700 dark:bg-blue-500/15 dark:text-blue-300"
          />
          <Section
            Icon={Building}
            title="Competitive challenges"
            items={report.competitive_challenges}
            color="bg-slate-100 text-slate-600 dark:bg-white/[0.07] dark:text-slate-300"
          />
          <Section
            Icon={Search}
            title="Missing market information"
            items={report.missing_market_info}
            color="bg-amber-50 text-amber-700 dark:bg-amber-500/10 dark:text-amber-300"
          />
          <Section
            Icon={MapPin}
            title="Operational risks"
            items={report.operational_risks}
            color="bg-rose-50 text-rose-700 dark:bg-rose-500/10 dark:text-rose-300"
          />
        </div>

        <TableCard
          title="Research activities"
          subtitle="Actionable next steps based on actual available data."
          loading={loading}
          isEmpty={!report.next_research.length}
          emptyMessage="No research activities identified."
          actions={
            <button
              type="button"
              onClick={onRefresh}
              disabled={loading}
              className="btn-ghost text-xs"
            >
              <RefreshCw size={12} className={loading ? "animate-spin" : ""} />
              Refresh report
            </button>
          }
        >
          <div className="space-y-2">
            {report.next_research.map((item, i) => (
              <div key={i} className="flex items-start gap-2 text-xs leading-relaxed text-slate-600 dark:text-slate-300">
                <span className="mt-0.5 h-1.5 w-1.5 shrink-0 rounded-full bg-amber-400" />
                {item}
              </div>
            ))}
          </div>
        </TableCard>

        <div className="rounded-lg border border-slate-200 bg-slate-50/40 p-3 text-xs text-slate-500 dark:border-white/10 dark:bg-white/[0.03] dark:text-slate-400">
          <p className="font-medium">Data confidence</p>
          <p className="mt-1 leading-relaxed">{report.data_confidence}</p>
        </div>
      </div>
    </ChartCard>
  );
}
