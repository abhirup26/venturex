import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ChartCard } from "@/components/charts/ChartCard";
import { ChartTooltip } from "@/components/charts/ChartTooltip";
import {
  ChartSkeleton,
  EmptyPanel,
  ErrorPanel,
} from "@/components/common/States";
import type { RoiData } from "@/types/marketing";
import { formatINR, formatPercent } from "@/utils/format";

export function RoiSection({
  data,
  loading,
  error,
  onRetry,
  selectedCampaign,
}: {
  data: RoiData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
  selectedCampaign?: string;
}) {
  const campaigns = data?.per_campaign ?? [];
  const chartRows = (selectedCampaign
    ? campaigns.filter((campaign) => campaign.campaign_id === selectedCampaign)
    : campaigns
  )
    .slice()
    .sort((a, b) => (b.roi_pct ?? -999) - (a.roi_pct ?? -999))
    .slice(0, 12)
    .map((campaign) => ({
      name: campaign.name.length > 18 ? `${campaign.name.slice(0, 17)}…` : campaign.name,
      roi: campaign.roi_pct ?? 0,
    }));

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
      <ChartCard
        title="Attributed ROI by campaign"
        subtitle="(attributed revenue − campaign cost) / campaign cost"
        footer={
          data
            ? `Programme cost ${formatINR(
                data.programme.campaign_cost
              )} · attributed revenue ${formatINR(data.programme.attributed_revenue)}`
            : undefined
        }
        className="xl:col-span-2"
      >
        {loading && !data ? (
          <ChartSkeleton />
        ) : error ? (
          <ErrorPanel message={error} onRetry={onRetry} />
        ) : chartRows.length === 0 ? (
          <EmptyPanel message="No campaign attribution in the selected window." />
        ) : (
          <div className="h-[280px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={chartRows}
                margin={{ top: 8, right: 8, left: 0, bottom: 0 }}
              >
                <CartesianGrid
                  strokeDasharray="3 3"
                  vertical={false}
                  stroke="#eef2f7"
                />
                <XAxis
                  dataKey="name"
                  tickLine={false}
                  axisLine={false}
                  tick={{ fontSize: 10, fill: "#64748b" }}
                  interval={0}
                  height={50}
                  angle={-18}
                  textAnchor="end"
                />
                <YAxis
                  tickLine={false}
                  axisLine={false}
                  width={52}
                  tick={{ fontSize: 11, fill: "#64748b" }}
                  tickFormatter={(value: number) => `${value.toFixed(0)}%`}
                />
                <Tooltip
                  cursor={{ fill: "#f1f5f9" }}
                  content={
                    <ChartTooltip
                      formatter={(value) => formatPercent(value, 2)}
                    />
                  }
                />
                <Bar dataKey="roi" name="Attributed ROI" radius={[3, 3, 0, 0]} maxBarSize={38}>
                  {chartRows.map((row) => (
                    <Cell
                      key={row.name}
                      fill={row.roi >= 0 ? "#10b981" : "#ef4444"}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </ChartCard>

      <section className="card min-w-0 p-5">
        <h3 className="section-title">ROI programme</h3>
        <p className="section-subtitle">What is measured, and what cannot be</p>

        {error && !data ? (
          <div className="mt-3">
            <ErrorPanel message={error} onRetry={onRetry} compact />
          </div>
        ) : !data ? (
          <ChartSkeleton height={200} />
        ) : (
          <>
            <dl className="mt-3 space-y-2">
              {[
                {
                  label: "Campaign cost",
                  value: formatINR(data.programme.campaign_cost),
                },
                {
                  label: "Attributed revenue",
                  value: formatINR(data.programme.attributed_revenue),
                },
                {
                  label: "Attributed ROI",
                  value: formatPercent(data.programme.roi_pct),
                },
                {
                  label: "Return on spend (revenue)",
                  value: formatPercent(data.programme.return_on_spend_pct),
                },
                {
                  label: "Incremental profit",
                  value: "Unavailable",
                },
              ].map((row) => (
                <div
                  key={row.label}
                  className="flex items-center justify-between gap-3 text-xs"
                >
                  <dt className="text-slate-500">{row.label}</dt>
                  <dd className="font-semibold tabular-nums text-ink-900">
                    {row.value}
                  </dd>
                </div>
              ))}
            </dl>

            <p className="mt-3 rounded-lg bg-slate-50 p-2.5 text-2xs leading-relaxed text-slate-500">
              <span className="font-semibold text-ink-800">Formula:</span>{" "}
              {data.formula}. {data.formula_note}
            </p>

            <ul className="mt-2 space-y-1.5 text-2xs leading-relaxed text-slate-500">
              {Object.entries(data.unavailable).map(([key, reason]) => (
                <li key={key} className="flex gap-1.5">
                  <span className="mt-1 h-1 w-1 shrink-0 rounded-full bg-amber-400" />
                  <span>
                    <span className="font-medium text-ink-700">
                      {key.replace(/_/g, " ")}:
                    </span>{" "}
                    {reason}
                  </span>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
    </div>
  );
}
