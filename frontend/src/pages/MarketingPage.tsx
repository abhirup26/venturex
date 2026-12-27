import { useState } from "react";

import { PageHeader } from "@/components/common/PageHeader";
import { CampaignTable } from "@/components/marketing/CampaignTable";
import { MarketingKpis } from "@/components/marketing/MarketingKpis";
import { RoiSection } from "@/components/marketing/RoiSection";
import { SegmentSection } from "@/components/marketing/SegmentSection";
import { useFilters } from "@/context/filter-context";
import { useMarketingIntel } from "@/hooks/useMarketingIntel";
import { formatINR, formatPercent } from "@/utils/format";

export function MarketingPage() {
  const { filters } = useFilters();
  const { loading, errors, summary, roi, segments, refresh } = useMarketingIntel(filters);
  const [campaign, setCampaign] = useState("");

  const errorCount = Object.values(errors).filter(Boolean).length;

  const context = summary
    ? [
        {
          label: "Company revenue (order basis)",
          value: formatINR(summary.totals.total_revenue),
        },
        {
          label: "Attributed campaign revenue",
          value: formatINR(summary.kpis.campaign_revenue),
        },
        {
          label: "Discount share of revenue",
          value: formatPercent(
            summary.totals.total_revenue > 0
              ? (summary.totals.discount_spend / summary.totals.total_revenue) * 100
              : null
          ),
        },
        {
          label: "Orders without a discount",
          value: String(summary.totals.undiscounted_orders),
        },
      ]
    : [];

  return (
    <div className="space-y-4">
      <PageHeader
        title="Marketing & Discounts"
        description="Discount spend and take-up, campaign attribution, ROI where the data supports it, and how discounts land across customer segments."
        period={summary?.period ?? roi?.period ?? null}
        loading={loading}
        errorCount={errorCount}
        onRetry={refresh}
      />

      <section aria-label="Marketing key performance indicators">
        <MarketingKpis
          data={summary?.kpis ?? null}
          error={errors.summary}
          onRetry={refresh}
        />
      </section>

      {summary && (
        <div className="card grid grid-cols-2 gap-3 p-4 sm:grid-cols-4">
          {context.map((item) => (
            <div key={item.label}>
              <p className="text-2xs font-medium uppercase tracking-wide text-slate-400">
                {item.label}
              </p>
              <p className="mt-0.5 text-sm font-semibold tabular-nums text-ink-900">
                {item.value}
              </p>
            </div>
          ))}
          <p className="col-span-2 text-2xs leading-relaxed text-slate-400 sm:col-span-4">
            Attributed campaign revenue comes from campaign_usage and must not be added to
            company revenue.
          </p>
        </div>
      )}

      <RoiSection
        data={roi}
        loading={loading}
        error={errors.roi}
        onRetry={refresh}
        selectedCampaign={campaign}
      />

      <CampaignTable
        data={roi}
        loading={loading}
        error={errors.roi}
        onRetry={refresh}
        selected={campaign}
        onSelect={setCampaign}
      />

      <SegmentSection
        data={segments}
        loading={loading}
        error={errors.segments}
        onRetry={refresh}
      />
    </div>
  );
}
