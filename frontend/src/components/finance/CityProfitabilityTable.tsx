import { DataTable, TableCard } from "@/components/common/DataTable";
import type { CityProfitabilityData } from "@/types/finance";
import { formatINR, formatPercent } from "@/utils/format";
import { CheckCircle2, XCircle } from "lucide-react";

interface CityProfitabilityTableProps {
  data: CityProfitabilityData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

export function CityProfitabilityTable({
  data,
  loading,
  error,
  onRetry,
}: CityProfitabilityTableProps) {
  const highlights = data?.highlights;
  const rows: {
    rank: number;
    city: string;
    isTopContributor: boolean;
    isLowestContributor: boolean;
    isTopMargin: boolean;
    revenue: number | null;
    cogs: number | null;
    deliveryCost: number | null;
    otherVariable: number | null;
    contributionProfit: number | null;
    contributionMargin: number | null;
  }[] = data?.cities.map((c, i) => {
    const rank = i + 1;
    return {
      rank,
      city: c.city,
      isTopContributor: highlights?.highest_contribution_profit_city?.city === c.city,
      isLowestContributor: highlights?.lowest_contribution_profit_city?.city === c.city,
      isTopMargin: highlights?.highest_contribution_margin_city?.city === c.city,
      revenue: c.revenue,
      cogs: c.cogs,
      deliveryCost: c.delivery_cost,
      otherVariable: c.other_variable_costs,
      contributionProfit: c.contribution_profit,
      contributionMargin: c.contribution_margin_pct,
    };
  }) ?? [];

  const columns = [
    { key: "rank", header: "#", align: "left" as const, render: (row: typeof rows[0]) => row.rank },
    {
      key: "city",
      header: "City",
      align: "left" as const,
      render: (row: (typeof rows)[0]) =>
        row.isTopContributor || row.isLowestContributor || row.isTopMargin ? (
          <span className="inline-flex items-center gap-1">
            {row.isTopContributor && <CheckCircle2 size={13} className="text-emerald-600 dark:text-emerald-400" />}
            {row.isLowestContributor && <XCircle size={13} className="text-red-500 dark:text-red-400" />}
            {row.isTopMargin && <CheckCircle2 size={13} className="text-blue-600 dark:text-blue-400" />}
            {row.city}
          </span>
        ) : (
          row.city
        ),
    },
    { key: "revenue", header: "Revenue", align: "right" as const, render: (row: typeof rows[0]) => formatINR(row.revenue) },
    { key: "cogs", header: "COGS", align: "right" as const, render: (row: typeof rows[0]) => formatINR(row.cogs) },
    { key: "delivery", header: "Delivery cost", align: "right" as const, render: (row: typeof rows[0]) => formatINR(row.deliveryCost) },
    { key: "other", header: "Other variable", align: "right" as const, render: (row: typeof rows[0]) => formatINR(row.otherVariable) },
    {
      key: "contribution",
      header: "Contribution profit",
      align: "right" as const,
      render: (row: typeof rows[0]) => (
        <span className={row.isTopContributor ? "font-semibold text-emerald-700 dark:text-emerald-300" : row.isLowestContributor ? "font-semibold text-red-700 dark:text-red-300" : ""}>
          {formatINR(row.contributionProfit)}
        </span>
      ),
    },
    {
      key: "margin",
      header: "Contribution margin",
      align: "right" as const,
      render: (row: typeof rows[0]) =>
        row.isTopMargin ? (
          <span className="font-semibold text-blue-700 dark:text-blue-300">{formatPercent(row.contributionMargin)}</span>
        ) : (
          formatPercent(row.contributionMargin)
        ),
    },
  ];

  return (
    <TableCard
      title="City profitability"
      subtitle="Ranked by contribution profit (revenue - COGS - delivery cost)"
      count={data ? `${data.cities.length} cities` : undefined}
      loading={loading}
      error={error}
      onRetry={onRetry}
      isEmpty={!data && !error}
      emptyMessage="No city profitability data for the selected filters."
      footnote={
        <span className="text-2xs leading-relaxed text-slate-400">
          {data?.expense_data_status === "unavailable"
            ? "Operating expenses are not allocated to cities (expense records have no city link), so operating result is not shown. "
            : ""}
          Highest contribution-profit city and highest contribution-margin city are highlighted. Other variable costs = delivery cost only.
        </span>
      }
    >
      <DataTable columns={columns} rows={rows} rowKey={(row) => row.city} minWidth={720} />
    </TableCard>
  );
}
