import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ChartCard } from "@/components/charts/ChartCard";
import { ChartTooltip } from "@/components/charts/ChartTooltip";
import { DataTable } from "@/components/common/DataTable";
import type { Column } from "@/components/common/DataTable";
import {
  ChartSkeleton,
  EmptyPanel,
  ErrorPanel,
} from "@/components/common/States";
import type {
  CustomerSegmentsData,
  DiscountUser,
  SegmentCampaignRow,
} from "@/types/marketing";
import { formatINR, formatINRShort, formatNumber, formatPercent } from "@/utils/format";

const ENGAGEMENT_COLUMNS: Column<SegmentCampaignRow>[] = [
  { key: "segment", header: "Segment", cellClassName: "text-xs", render: (row) => row.segment },
  {
    key: "customers",
    header: "Customers",
    align: "right",
    render: (row) => formatNumber(row.customers),
  },
  {
    key: "orders",
    header: "Orders",
    align: "right",
    render: (row) => formatNumber(row.attributed_orders),
  },
  {
    key: "revenue",
    header: "Revenue",
    align: "right",
    render: (row) => formatINR(row.attributed_revenue),
  },
];

function DiscountUserList({
  title,
  users,
  metric,
}: {
  title: string;
  users: DiscountUser[];
  metric: (user: DiscountUser) => string;
}) {
  return (
    <div>
      <h4 className="mb-2 text-2xs font-semibold uppercase tracking-wide text-slate-400">
        {title}
      </h4>
      <ul className="divide-y divide-line/70">
        {users.map((user) => (
          <li
            key={user.customer_id}
            className="flex items-center justify-between gap-3 py-1.5 text-xs"
          >
            <span className="min-w-0">
              <span className="block truncate text-ink-800">
                {user.name ?? user.customer_id}
              </span>
              <span className="text-2xs text-slate-400">{user.customer_id}</span>
            </span>
            <span className="shrink-0 text-right tabular-nums text-slate-600">
              {metric(user)}
            </span>
          </li>
        ))}
        {users.length === 0 && (
          <li className="py-2 text-2xs text-slate-400">No discounted orders in this window.</li>
        )}
      </ul>
    </div>
  );
}

export function SegmentSection({
  data,
  loading,
  error,
  onRetry,
}: {
  data: CustomerSegmentsData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}) {
  const discountRows = data?.discount_by_segment ?? [];
  const engagement = data?.campaign_engagement_by_segment ?? [];

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
      <ChartCard
        title="Discount spend by customer segment"
        subtitle="Stored customer segment, joined through the order"
        footer={data?.unavailable.discount_by_rfm_segment}
        className="xl:col-span-2"
      >
        {loading && !data ? (
          <ChartSkeleton />
        ) : error ? (
          <ErrorPanel message={error} onRetry={onRetry} />
        ) : discountRows.length === 0 ? (
          <EmptyPanel message="No discounted orders by segment in this window." />
        ) : (
          <div className="h-[280px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={discountRows.map((row) => ({
                  segment:
                    row.segment.length > 16 ? `${row.segment.slice(0, 15)}…` : row.segment,
                  discount: row.discount_taken,
                }))}
                margin={{ top: 8, right: 8, left: 0, bottom: 0 }}
              >
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#eef2f7" />
                <XAxis
                  dataKey="segment"
                  tickLine={false}
                  axisLine={false}
                  tick={{ fontSize: 10, fill: "#64748b" }}
                  interval={0}
                  height={44}
                  angle={-15}
                  textAnchor="end"
                />
                <YAxis
                  tickLine={false}
                  axisLine={false}
                  width={56}
                  tick={{ fontSize: 11, fill: "#64748b" }}
                  tickFormatter={(value: number) => formatINRShort(value)}
                />
                <Tooltip
                  cursor={{ fill: "#f1f5f9" }}
                  content={<ChartTooltip formatter={(value) => formatINR(value)} />}
                />
                <Bar
                  dataKey="discount"
                  name="Discount taken"
                  fill="#6366f1"
                  radius={[3, 3, 0, 0]}
                  maxBarSize={44}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </ChartCard>

      <section className="card min-w-0 p-5">
        <h3 className="section-title">Campaign engagement by segment</h3>
        <p className="section-subtitle">Attributed orders and revenue through campaign_usage</p>

        {error && !data ? (
          <div className="mt-3">
            <ErrorPanel message={error} onRetry={onRetry} compact />
          </div>
        ) : !data ? (
          <ChartSkeleton height={180} />
        ) : engagement.length === 0 ? (
          <EmptyPanel message="No campaign attribution by segment in this window." />
        ) : (
          <div className="mt-3">
            <DataTable
              columns={ENGAGEMENT_COLUMNS}
              rows={engagement}
              rowKey={(row) => row.segment}
              minWidth={0}
            />
          </div>
        )}

        {data && (
          <p className="mt-3 border-t border-line/70 pt-2.5 text-2xs leading-relaxed text-slate-400">
            Repeat purchase rate among campaign customers:{" "}
            <span className="font-semibold text-ink-800">
              {formatPercent(data.repeat_purchase_rate_for_campaign_customers)}
            </span>
            . {data.segment_basis}
          </p>
        )}
      </section>

      <section className="card min-w-0 p-5 xl:col-span-3">
        <header className="mb-3 flex flex-wrap items-end justify-between gap-3">
          <div>
            <h3 className="section-title">Customers driving discount usage</h3>
            <p className="section-subtitle">
              Most frequent discount users and the largest discount recipients
            </p>
          </div>
          {data && (
            <span className="chip">
              Discount spend in window{" "}
              {formatINR(discountRows.reduce((sum, row) => sum + row.discount_taken, 0))}
            </span>
          )}
        </header>

        {error && !data && <ErrorPanel message={error} onRetry={onRetry} compact />}
        {loading && !data && <ChartSkeleton height={160} />}

        {data && (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <DiscountUserList
              title="Most frequent discount users"
              users={data.frequent_discount_users}
              metric={(user) => `${formatNumber(user.discount_orders)} orders`}
            />
            <DiscountUserList
              title="Largest discount recipients"
              users={data.high_value_customers_receiving_discounts}
              metric={(user) => formatINR(user.discount_taken)}
            />
          </div>
        )}

        <p className="mt-3 text-2xs leading-relaxed text-slate-400">{data?.note}</p>
      </section>
    </div>
  );
}
