import { Download } from "lucide-react";

import {
  DataTable,
  Pagination,
  SearchField,
  SelectField,
  TableCard,
} from "@/components/common/DataTable";
import type { Column } from "@/components/common/DataTable";
import { useTableControls } from "@/hooks/useTableControls";
import type { RoiCampaign, RoiData } from "@/types/marketing";
import { downloadCsv } from "@/utils/csv";
import { formatDate, formatINR, formatPercent } from "@/utils/format";

const PAGE_SIZES = [10, 25, 50].map((size) => ({ value: size, label: `${size} rows` }));

const SORTERS = {
  roi: (a: RoiCampaign, b: RoiCampaign) =>
    (b.roi_pct ?? -Infinity) - (a.roi_pct ?? -Infinity),
  cost: (a: RoiCampaign, b: RoiCampaign) => b.spend - a.spend,
  revenue: (a: RoiCampaign, b: RoiCampaign) => b.attributed_revenue - a.attributed_revenue,
};

function matchesCampaign(row: RoiCampaign, query: string): boolean {
  return (
    row.name.toLowerCase().includes(query) ||
    row.campaign_id.toLowerCase().includes(query) ||
    (row.channel ?? "").toLowerCase().includes(query)
  );
}

const COLUMNS: Column<RoiCampaign>[] = [
  {
    key: "campaign",
    header: "Campaign",
    render: (row) => (
      <>
        <p className="max-w-[200px] truncate font-medium text-ink-900">{row.name}</p>
        <p className="text-2xs text-slate-400">{row.campaign_id}</p>
      </>
    ),
  },
  {
    key: "channel",
    header: "Channel",
    cellClassName: "text-xs",
    render: (row) => row.channel ?? "—",
  },
  {
    key: "window",
    header: "Window",
    cellClassName: "text-2xs text-slate-500",
    render: (row) =>
      `${formatDate(row.start_date)}${row.end_date ? ` – ${formatDate(row.end_date)}` : ""}`,
  },
  {
    key: "cost",
    header: "Cost",
    align: "right",
    render: (row) => formatINR(row.spend),
  },
  {
    key: "attributed",
    header: "Attributed",
    align: "right",
    render: (row) => formatINR(row.attributed_revenue),
  },
  {
    key: "orders",
    header: "Orders",
    align: "right",
    render: (row) => row.attributed_orders,
  },
  {
    key: "roi",
    header: "ROI",
    align: "right",
    cellClassName: "font-medium",
    render: (row) => (
      <span className={row.roi_pct !== null && row.roi_pct >= 0 ? "text-emerald-600" : "text-red-600"}>
        {formatPercent(row.roi_pct)}
      </span>
    ),
  },
  {
    key: "ros",
    header: "Return on spend",
    align: "right",
    cellClassName: "text-xs text-slate-600",
    render: (row) => formatPercent(row.return_on_spend_pct),
  },
];

export function CampaignTable({
  data,
  loading,
  error,
  onRetry,
  selected,
  onSelect,
}: {
  data: RoiData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
  selected: string;
  onSelect: (campaignId: string) => void;
}) {
  const campaigns = data?.per_campaign ?? [];
  const channels = Array.from(
    new Set(campaigns.map((campaign) => campaign.channel).filter(Boolean))
  ).sort() as string[];

  const controls = useTableControls<RoiCampaign>({
    rows: campaigns,
    matches: matchesCampaign,
    sorters: SORTERS,
    initialSort: "roi",
    initialPageSize: 10,
  });

  const exportCsv = () => {
    downloadCsv(
      "venturex-campaign-roi.csv",
      [
        "Campaign ID",
        "Campaign",
        "Channel",
        "Start",
        "End",
        "Campaign cost",
        "Attributed revenue",
        "Attributed orders",
        "ROI %",
        "Return on spend %",
      ],
      controls.filtered.map((campaign) => [
        campaign.campaign_id,
        campaign.name,
        campaign.channel,
        campaign.start_date,
        campaign.end_date,
        campaign.spend,
        campaign.attributed_revenue,
        campaign.attributed_orders,
        campaign.roi_pct,
        campaign.return_on_spend_pct,
      ])
    );
  };

  return (
    <TableCard
      title="Campaign attribution"
      subtitle="Attributed revenue and ROI per campaign; select a row to focus the chart"
      count={`${controls.total} campaigns`}
      loading={loading}
      error={error}
      onRetry={onRetry}
      isEmpty={Boolean(data) && controls.total === 0}
      emptyMessage={
        controls.query
          ? "No campaign matches this search in the selected window."
          : "No campaigns in the selected window."
      }
      actions={
        <button
          type="button"
          onClick={exportCsv}
          disabled={controls.total === 0}
          className="btn-ghost disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Download size={14} />
          Export CSV
        </button>
      }
      toolbar={
        <>
          <SearchField
            id="campaign-search"
            label="Search campaigns"
            value={controls.query}
            onChange={controls.setQuery}
            placeholder="Search by campaign name, ID or channel…"
          />
          <SelectField
            id="campaign-sort"
            label="Sort campaigns"
            value={controls.sort}
            onChange={controls.setSort}
            options={[
              { value: "roi", label: "ROI (high to low)" },
              { value: "cost", label: "Cost (high to low)" },
              { value: "revenue", label: "Attributed revenue" },
            ]}
            width="w-[190px]"
          />
          <SelectField
            id="campaign-page-size"
            label="Rows per page"
            value={controls.pageSize}
            onChange={(value) => controls.setPageSize(Number(value))}
            options={PAGE_SIZES}
            width="w-[110px]"
          />
          <SelectField
            id="campaign-focus"
            label="Focus campaign"
            value={selected}
            onChange={onSelect}
            options={[
              { value: "", label: "All campaigns in chart" },
              ...campaigns.map((campaign) => ({
                value: campaign.campaign_id,
                label: campaign.name,
              })),
            ]}
            width="w-[220px]"
          />
          {channels.length > 0 && (
            <span className="chip">{channels.length} channels</span>
          )}
        </>
      }
      footnote="ROI uses attributed revenue from campaign_usage. Incremental profit needs a control group, so it is reported as unavailable rather than estimated."
    >
      <DataTable
        columns={COLUMNS}
        rows={controls.visible}
        rowKey={(row) => row.campaign_id}
        activeKey={selected || null}
        onRowClick={(row) => onSelect(selected === row.campaign_id ? "" : row.campaign_id)}
        minWidth={900}
      />
      <Pagination
        page={controls.page}
        pageCount={controls.pageCount}
        pageSize={controls.pageSize}
        total={controls.total}
        onPage={controls.setPage}
        loading={loading}
      />
    </TableCard>
  );
}
