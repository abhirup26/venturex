import { useState } from "react";
import { RefreshCw, Users } from "lucide-react";

import { CustomerFilterBar } from "@/components/customers/CustomerFilterBar";
import { CustomerKpis } from "@/components/customers/CustomerKpis";
import { CustomerProfilePanel } from "@/components/customers/CustomerProfilePanel";
import { CustomerTable } from "@/components/customers/CustomerTable";
import { CohortHeatmap } from "@/components/customers/CohortHeatmap";
import { ClvSection } from "@/components/customers/ClvSection";
import { RecommendationCards } from "@/components/customers/RecommendationCards";
import { RfmScoreMatrix, RfmScoreDistribution, SegmentDonut, SegmentRevenueBars } from "@/components/customers/SegmentAnalytics";
import { ChurnRiskSection } from "@/components/customers/ChurnRiskSection";
import { SegmentTable } from "@/components/customers/SegmentTable";
import { useCustomerDirFilters } from "@/context/customer-dir-context";
import { useFilters } from "@/context/filter-context";
import { useCustomerIntel, useCustomerDirectory, useCustomerProfile } from "@/hooks/useCustomerIntel";
import { formatDateRange } from "@/utils/format";
import type { CustomerProfile } from "@/types/customers";

export function CustomersPage() {
  const { filters } = useFilters();
  const dirFilters = useCustomerDirFilters();
  const {
    loading,
    errors,
    summary,
    rfm,
    cohorts,
    clv,
    risk,
    recommendations,
    refresh,
  } = useCustomerIntel(filters);
  const { search, segment, sort, page, limit, onChange: dirOnChange } = dirFilters;
  const directory = useCustomerDirectory(filters, { search, segment, sort, page, limit });
  const [activeProfileId, setActiveProfile] = useState<string | null>(null);
  const profileId = activeProfileId;

  const { profile, profileLoading, profileError, refreshProfile } = useCustomerProfile(profileId, filters);

  const errorCount = Object.values(errors).filter(Boolean).length;

  const period = summary?.period ?? rfm?.period ?? null;

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-xl font-semibold tracking-tight text-ink-900">Customer Intelligence</h2>
            <span
              className={[
                "badge",
                errorCount > 0
                  ? "bg-amber-50 text-amber-700"
                  : loading
                    ? "bg-slate-100 text-slate-500"
                    : "bg-emerald-50 text-emerald-700",
              ].join(" ")}
            >
              <span className="h-1.5 w-1.5 rounded-full bg-current" />
              {errorCount > 0 ? "Partial data" : loading ? "Refreshing" : "Live API"}
            </span>
          </div>
          <p className="mt-1 max-w-3xl text-sm leading-relaxed text-slate-500">
            Who is ordering, how often, when they last ordered, which segment they belong to, how
            the cohort retains over time, and what the inactivity-risk rule flags. Every figure is
            computed from the VentureX database for the selected window.
          </p>
          <p className="mt-1 text-xs text-slate-400">
            {period ? `Reporting period: ${formatDateRange(period.start, period.end)}` : "Loading reporting period…"}
            {" · "}
            Amounts in INR
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="chip">
            <Users size={12} className="text-slate-400" />
            Source: SQLite customers &amp; orders
          </span>
          <button
            type="button"
            onClick={refresh}
            disabled={loading}
            className="btn-ghost disabled:opacity-60"
          >
            <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
            {loading ? "Refreshing" : "Refresh"}
          </button>
        </div>
      </div>

      <CustomerFilterBar />

      {errorCount > 0 && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
          {errorCount} customer section{errorCount === 1 ? "" : "s"} could not be loaded. Sections
          that succeeded are still shown.{" "}
          <button
            type="button"
            onClick={refresh}
            className="font-medium underline decoration-amber-400 underline-offset-2"
          >
            Retry
          </button>
        </div>
      )}

      <section aria-label="Customer key performance indicators">
        <CustomerKpis
          summary={summary}
          clv={clv}
          error={errors.summary}
          onRetry={refresh}
        />
      </section>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="min-w-0 lg:col-span-2">
          <SegmentDonut
            data={rfm}
            loading={loading}
            error={errors.rfm}
            onRetry={refresh}
          />
        </div>
        <SegmentRevenueBars
          data={rfm}
          loading={loading}
          error={errors.rfm}
          onRetry={refresh}
        />
        <RfmScoreDistribution
          data={rfm}
          loading={loading}
          error={errors.rfm}
          onRetry={refresh}
        />
        <RfmScoreMatrix
          data={rfm}
          loading={loading}
          error={errors.rfm}
          onRetry={refresh}
        />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <SegmentTable
          data={rfm}
          loading={loading}
          error={errors.rfm}
          onRetry={refresh}
        />
        <ChurnRiskSection
          data={risk}
          loading={loading}
          error={errors.risk}
          onRetry={refresh}
          onSelectCustomer={setActiveProfile}
        />
      </div>

      <CohortHeatmap
        data={cohorts}
        loading={loading}
        error={errors.cohorts}
        onRetry={refresh}
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <ClvSection
          data={clv}
          loading={loading}
          error={errors.clv}
          onRetry={refresh}
        />
        <RecommendationCards
          data={recommendations}
          loading={loading}
          error={errors.recommendations}
          onRetry={refresh}
        />
      </div>

      <CustomerTable
        data={directory.data}
        loading={directory.loading}
        error={directory.error}
        controls={{ page, limit, search, segment, sort }}
        onChange={dirOnChange}
        onSelect={setActiveProfile}
      />

      <CustomerProfilePanel
        customerId={profileId}
        profile={profile as CustomerProfile | null}
        loading={profileLoading}
        error={profileError}
        onClose={() => setActiveProfile(null)}
        onProfileUpdated={refreshProfile}
      />
    </div>
  );
}
