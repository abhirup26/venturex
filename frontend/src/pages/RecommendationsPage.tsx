import { useState, useMemo, useEffect } from "react";
import { useAuth } from "@/context/auth-context";

import { EmptyPanel } from "@/components/common/States";
import { SearchField } from "@/components/common/DataTable";
import { KpiMiniCard } from "./KpiMiniCard";

import type { RecommendationRow, PriorityAnalysisRow, ImpactAnalysisRow, InsightRow } from "@/types/recommendations";
import { useRecommendations } from "@/hooks/useRecommendations";
import { formatINR } from "@/utils/format";

type Status = "Not Started" | "In Progress" | "Completed" | "Rejected";

const STATUS_ENUM: Status[] = ["Not Started", "In Progress", "Completed", "Rejected"];

function RecommendationCard({
  rec,
  onStatusChange,
  onAssign,
  onAddNote,
  disabled = false,
}: {
  rec: RecommendationRow;
  onStatusChange: (id: string, status: Status) => Promise<boolean>;
  onAssign: (id: string, owner: string, targetDate?: string) => Promise<boolean>;
  onAddNote: (id: string, author: string, note: string) => Promise<boolean>;
  disabled?: boolean;
}) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [owner, setOwner] = useState("");
  const [targetDate, setTargetDate] = useState("");
  const [pending, setPending] = useState<null | "status" | "assign" | "note">(null);
  const [noteAuthor, setNoteAuthor] = useState("Analyst");
  const [noteText, setNoteText] = useState("");

  useEffect(() => {
    setOwner(rec.owner ?? "");
    setTargetDate(rec.target_completion_date ?? "");
  }, [rec.owner, rec.target_completion_date]);

  const statusClass = rec.status === "Completed"
    ? "bg-emerald-50 text-emerald-700"
    : rec.status === "In Progress"
      ? "bg-amber-50 text-amber-700"
      : rec.status === "Rejected"
        ? "bg-red-50 text-red-700"
        : "bg-slate-100 text-slate-600";

  const priorityClass = rec.priority === "Critical"
    ? "text-red-600 font-semibold"
    : rec.priority === "High"
      ? "text-orange-600 font-semibold"
      : rec.priority === "Medium"
        ? "text-yellow-700 font-semibold"
        : "text-slate-500 font-semibold";

  return (
    <div className="card p-4 shadow-sm border-line" data-recommendation-id={rec.id}>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start">
        <div className="flex-1 min-w-0">
          <div className="flex flex-wrap items-center gap-2 mb-1">
            <span className="badge bg-slate-100 text-slate-600">{rec.category}</span>
            <span className={`badge ${statusClass}`}>{rec.status}</span>
            <span className="text-2xs text-slate-400 font-mono">{rec.id}</span>
          </div>
          <h3 className="text-sm font-semibold text-slate-800 leading-snug mb-1">{rec.title}</h3>
          <p className="text-xs text-slate-500 leading-relaxed mb-2">{rec.description}</p>
          <div className="flex flex-wrap gap-4 text-xs text-slate-500 mb-3">
            <span className="font-medium text-slate-600">Priority:</span>
            <span className={`font-medium ${priorityClass}`}>{rec.priority}</span>
            <span className="font-medium text-slate-600">Overall:</span>
            <span className="font-semibold tabular-nums">{rec.overall_score?.toFixed(1) ?? "—"} / 10</span>
            {rec.rule_count != null && (
              <>
                <span className="font-medium text-slate-600">Rules: </span>
                <span className="tabular-nums">{rec.rule_count}</span>
              </>
            )}
            <span className="font-medium text-slate-600">Confidence: </span>
            <span className="tabular-nums">{rec.confidence_label ?? "—"}</span>
          </div>
          <div className="flex flex-wrap gap-4 text-xs text-slate-500">
            {rec.currency_code && (
              <><span className="font-medium text-slate-600">Currency: </span><span className="tabular-nums">{rec.currency_code}</span></>
            )}
            {rec.impact_label && (
              <><span className="font-medium text-slate-600">Impact: </span><span className="tabular-nums">{rec.impact_label}</span></>
            )}
            {rec.urgency_label && (
              <><span className="font-medium text-slate-600">Urgency: </span><span className="tabular-nums">{rec.urgency_label}</span></>
            )}
            {rec.estimated_revenue_improvement != null && (
              <><span className="font-medium text-slate-600">Est. Revenue: </span><span className="tabular-nums text-green-600">{formatINR(rec.estimated_revenue_improvement)}</span></>
            )}
            {rec.estimated_cost_reduction != null && (
              <><span className="font-medium text-slate-600">Est. Cost: </span><span className="tabular-nums text-green-600">{formatINR(rec.estimated_cost_reduction)}</span></>
            )}
            {rec.data_completeness_score != null && (
              <><span className="font-medium text-slate-600">Data completeness: </span><span className="tabular-nums">{rec.data_completeness_score?.toFixed(0) ?? "—"}%</span></>
            )}
          </div>
        </div>
        <div className="flex w-full flex-col gap-2 sm:w-[300px] sm:shrink-0 sm:items-end">
          <div className="relative">
            <button
              type="button"
              className="btn-ghost w-full"
              aria-label={`Status for ${rec.id}`}
              aria-haspopup="menu"
              aria-expanded={menuOpen}
              disabled={disabled || pending === "status"}
              onClick={() => setMenuOpen((v) => !v)}
            >
              {pending === "status" ? "Saving…" : rec.status}
            </button>
            {menuOpen && (
              <div className="absolute right-0 top-full mt-1 z-50 min-w-[180px]">
                <div className="rounded-lg border border-line bg-white shadow-lg overflow-hidden">
                  {STATUS_ENUM.map((s) => (
                    <button
                      key={s}
                      className={`w-full text-left px-3 py-2 text-xs font-medium hover:bg-slate-50 transition ${rec.status === s ? "bg-slate-100 text-slate-900" : ""}`}
                      onClick={() => {
                        setPending("status");
                        setMenuOpen(false);
                        void Promise.resolve(onStatusChange(rec.id, s)).finally(() =>
                          setPending(null)
                        );
                      }}
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="w-full space-y-2">
            <div className="flex gap-2">
              <input
                type="text"
                placeholder="Owner"
                aria-label={`Owner for ${rec.id}`}
                disabled={disabled}
                value={owner}
                onChange={(e: React.ChangeEvent<HTMLInputElement>) => setOwner(e.target.value)}
                className="input-field min-w-0 flex-1 text-xs"
              />
              <input
                type="date"
                aria-label={`Target date for ${rec.id}`}
                disabled={disabled}
                value={targetDate}
                onChange={(e: React.ChangeEvent<HTMLInputElement>) => setTargetDate(e.target.value)}
                className="input-field w-[148px] shrink-0 text-xs"
              />
            </div>
            <button
              type="button"
              className="btn-ghost w-full"
              aria-label={`Assign ${rec.id}`}
              disabled={disabled || pending === "assign" || (!owner && !targetDate)}
              onClick={() => {
                setPending("assign");
                void Promise.resolve(
                  onAssign(rec.id, owner.trim(), targetDate || undefined)
                ).finally(() => setPending(null));
              }}
            >
              {pending === "assign" ? "Saving…" : "Assign"}
            </button>
          </div>
        </div>
      </div>

      {rec.notes && rec.notes.length > 0 && (
        <div className="mt-3 pt-3 border-t border-slate-100">
          <p className="text-2xs font-medium text-slate-400 mb-2">Notes</p>
          {rec.notes.map((n) => (
            <div key={n.id} className="text-xs text-slate-600 mb-1">
              <span className="font-medium text-slate-500">{n.author}</span>
              {" "}({new Date(n.created_at).toLocaleDateString()})
              <p className="text-slate-600">{n.note}</p>
            </div>
          ))}
        </div>
      )}

      <div className="mt-3 space-y-2 border-t border-slate-100 pt-3">
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="text"
            aria-label={`Note author for ${rec.id}`}
            placeholder="Author"
            disabled={disabled}
            value={noteAuthor}
            onChange={(event) => setNoteAuthor(event.target.value)}
            className="input-field h-8 w-32 text-xs"
          />
          <input
            type="text"
            aria-label={`Note for ${rec.id}`}
            placeholder="Add a note"
            disabled={disabled}
            value={noteText}
            onChange={(event) => setNoteText(event.target.value)}
            className="input-field h-8 min-w-0 flex-1 text-xs"
          />
          <button
            type="button"
            aria-label={`Add note for ${rec.id}`}
            disabled={disabled || pending === "note" || !noteText.trim()}
            onClick={() => {
              const text = noteText.trim();
              const author = noteAuthor.trim() || "Analyst";
              setPending("note");
              void Promise.resolve(onAddNote(rec.id, author, text))
                .then((ok) => {
                  if (ok) setNoteText("");
                })
                .finally(() => setPending(null));
            }}
            className="btn-secondary h-8"
          >
            {pending === "note" ? "Saving…" : "Add note"}
          </button>
        </div>
      </div>
    </div>
  );
}

function RecommendationsPage() {
  const {
    data,
    summary,
    insights,
    priorityAnalysis,
    impactAnalysis,
    loading,
    error,
    refresh,
    generate,
    updateStatus,
    assign,
    addNote,
  } = useRecommendations();

  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [priority, setPriority] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [showFilters, setShowFilters] = useState(false);
  const [announcement, setAnnouncement] = useState("");
  const { user, canWrite: canWriteFlag } = useAuth();
  const canWrite = canWriteFlag ?? user?.role !== "viewer";

  const rows = useMemo(() => {
    const items = data?.recommendations ?? [];
    return items
      .filter((r) => {
        if (search) {
          const q = search.toLowerCase();
          if (
            !r.title.toLowerCase().includes(q) &&
            !r.id.toLowerCase().includes(q) &&
            !r.description.toLowerCase().includes(q) &&
            !r.category.toLowerCase().includes(q)
          )
            return false;
        }
        if (category && r.category !== category) return false;
        if (priority && r.priority !== priority) return false;
        if (statusFilter && r.status !== statusFilter) return false;
        return true;
      })
      .sort((a, b) => (b.overall_score ?? 0) - (a.overall_score ?? 0));
  }, [data, search, category, priority, statusFilter]);

  const categories = useMemo(() => {
    const set = new Set(data?.recommendations.map((r) => r.category) ?? []);
    return Array.from(set).sort();
  }, [data]);

  const priorities = useMemo(() => {
    const set = new Set(data?.recommendations.map((r) => r.priority) ?? []);
    return Array.from(set).sort();
  }, [data]);

  const statuses = useMemo(() => {
    const set = new Set(data?.recommendations.map((r) => r.status) ?? []);
    return Array.from(set).sort();
  }, [data]);

  const summaryCards = useMemo(() => {
    const s = summary;
    if (!s) return [];
    return [
      { label: "Total Recommendations", value: s.total_recommendations, color: "text-slate-700" },
      { label: "High & Critical Priority", value: s.high_and_critical_priority, color: "text-orange-600" },
      {
        label: "Estimated Revenue Impact",
        value: formatINR(Math.round(s.estimated_revenue_impact ?? 0), { compact: true }),
        color: "text-green-600",
      },
      {
        label: "Estimated Cost Reduction",
        value: formatINR(Math.round(s.estimated_cost_reduction ?? 0), { compact: true }),
        color: "text-green-600",
      },
      { label: "Average Priority Score", value: +(s.average_priority_score?.toFixed(2) ?? "—"), color: "text-slate-700" },
      { label: "Avg Data Completeness", value: +(s.average_data_completeness?.toFixed(1) ?? "—") + "%", color: "text-slate-700" },
    ];
  }, [summary]);

  const renderInsightCard = (insight: InsightRow, index: number) => (
    <div key={index} className="rounded-lg border border-line bg-white p-4 mb-4">
      <div className="flex items-start gap-2 mb-2">
        <span className={`inline-flex items-center justify-center rounded-full text-xs font-bold px-2 py-0.5 ${insight.impact === "High" ? "bg-green-100 text-green-700" : insight.impact === "Medium" ? "bg-yellow-100 text-yellow-700" : "bg-slate-100 text-slate-600"}`}>
          {insight.impact}
        </span>
        <span className="text-xs font-medium text-slate-400 uppercase tracking-wide">Insight</span>
      </div>
      <h4 className="text-sm font-semibold text-slate-800 mb-1">{insight.title}</h4>
      <p className="text-xs text-slate-600 leading-relaxed">{insight.description}</p>
    </div>
  );

  const renderPriorityRow = (row: PriorityAnalysisRow, index: number) => (
    <div key={index} className="rounded-lg border border-line bg-white p-3 mb-2">
      <div className="flex items-center justify-between mb-1">
        <span className="text-xs font-medium text-slate-600">{row.priority}</span>
        <span className="text-xs tabular-nums font-semibold">{row.count}</span>
      </div>
      <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
        <div className={`h-full rounded-full ${row.priority === "Critical" ? "bg-red-500" : row.priority === "High" ? "bg-orange-500" : row.priority === "Medium" ? "bg-yellow-500" : "bg-slate-400"}`}
          style={{ width: `${row.percentage}%` }}
        />
      </div>
    </div>
  );

  const renderImpactRow = (row: ImpactAnalysisRow, index: number) => (
    <div key={index} className="rounded-lg border border-line bg-white p-3 mb-2">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-slate-600">{row.impact_category}</span>
        <span className="text-xs tabular-nums font-semibold text-green-600">{row.count}</span>
      </div>
      <p className="text-xs text-slate-500 mt-1">{row.description}</p>
    </div>
  );

  const clearFilters = () => { setSearch(""); setCategory(""); setPriority(""); setStatusFilter(""); };

  return (
    <div className="min-h-screen bg-slate-50">
      <title>Recommendations | VentureX</title>

      <header className="bg-white border-b border-slate-200 z-10 max-sm:static sm:sticky sm:top-0">
        <div className="max-w-7xl mx-auto px-4 py-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-3">
            <div className="w-7 h-7 rounded bg-violet-600 flex items-center justify-center">
              <svg className="w-4 h-4 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            </div>
            <h1 className="truncate text-base font-semibold text-slate-800">Recommendations</h1>
          </div>
          <div className="flex items-center gap-2">
            <button type="button" className="btn-ghost" onClick={refresh} disabled={loading}>
              Refresh
            </button>
            <button type="button" className="btn-primary" onClick={generate} disabled={loading}>
              Generate
            </button>
          </div>
        </div>
      </header>

      <div className="max-w-7xl mx-auto px-4 py-6 space-y-6">
        {error && (
          <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            {error}
          </div>
        )}

        {loading && data == null && (
          <div className="flex items-center justify-center py-24">
            <div className="animate-spin rounded-full h-8 w-8 border-2 border-violet-600 border-t-transparent" />
          </div>
        )}

        {!loading && data == null && !error && summaryCards.length === 0 && (
          <EmptyPanel message="No recommendations yet — generate recommendations to see business recommendations data." />
        )}

        {!canWrite && (
          <div className="rounded-lg border border-line bg-[var(--vx-surface)] px-4 py-3 text-sm text-slate-500 dark:text-slate-400">
            You can view recommendations but cannot change them. Ask a workspace
            administrator to update recommendations.
          </div>
        )}

        {summaryCards.length > 0 && (
          <section className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
            {summaryCards.map((card) => (
              <KpiMiniCard key={card.label} {...card} />
            ))}
          </section>
        )}

        {categories.length > 0 && (
          <section className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-700">Categories</h2>
              <select
                value={category}
                onChange={(e: React.ChangeEvent<HTMLSelectElement>) => setCategory(e.target.value)}
                className="select-field w-[176px]"
              >
                <option value="">All categories</option>
                {categories.map((cat) => (
                  <option key={cat} value={cat}>{cat}</option>
                ))}
              </select>
            </div>
            <div className="flex flex-wrap gap-2">
              {categories.map((cat) => (
                <button
                  key={cat}
                  type="button"
                  className={`badge cursor-pointer ${category === cat ? "bg-blue-600 text-white border-blue-600" : "bg-white text-slate-600 border-line"}`}
                  onClick={() => setCategory(category === cat ? "" : cat)}
                >
                  {cat}
                  {" "}({data?.recommendations.filter((r) => r.category === cat).length})
                </button>
              ))}
            </div>
          </section>
        )}

        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-700">Recommendation List</h2>
            <div className="flex items-center gap-2">
              <button type="button" className="btn-quiet" onClick={() => setShowFilters((v) => !v)}>
                Filters
              </button>
              <span className="text-2xs text-slate-400 font-mono">{rows.length}</span>
              {(search || category || priority || statusFilter) && (
                <button type="button" className="btn-quiet" onClick={clearFilters}>
                  Clear
                </button>
              )}
            </div>
          </div>

          {showFilters && (
            <div className="flex flex-wrap gap-3">
              <SearchField
                id="rec-search"
                label="Search"
                value={search}
                onChange={setSearch}
                placeholder="Search title, ID, description…"
              />
              <select
                value={priority}
                onChange={(e: React.ChangeEvent<HTMLSelectElement>) => setPriority(e.target.value)}
                className="select-field w-[144px]"
              >
                <option value="">Priority</option>
                {priorities.map((p) => (
                  <option key={p} value={p}>{p}</option>
                ))}
              </select>
              <select
                value={statusFilter}
                onChange={(e: React.ChangeEvent<HTMLSelectElement>) => setStatusFilter(e.target.value)}
                className="select-field w-[160px]"
              >
                <option value="">Status</option>
                {statuses.map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
              {(search || category || priority || statusFilter) && (
                <button type="button" className="btn-quiet" onClick={clearFilters}>
                  Clear
                </button>
              )}
            </div>
          )}

          {rows.length === 0 && !loading && (
            <EmptyPanel message="No matching recommendations" />
          )}

          <div className="space-y-2">
            {rows.map((rec) => (
              <RecommendationCard
                key={rec.id}
                rec={rec}
                onStatusChange={(id, status) =>
                  updateStatus(id, status).then((ok) => {
                    setAnnouncement(
                      ok ? `Status updated for ${id}.` : `Could not update status for ${id}.`
                    );
                    return ok;
                  })
                }
                onAssign={(id, owner, targetDate) =>
                  assign(id, owner, targetDate).then((ok) => {
                    setAnnouncement(
                      ok ? `Assignment saved for ${id}.` : `Could not save assignment for ${id}.`
                    );
                    return ok;
                  })
                }
                onAddNote={(id, author, note) =>
                  addNote(id, author, note).then((ok) => {
                    setAnnouncement(
                      ok ? `Note added for ${id}.` : `Could not add note for ${id}.`
                    );
                    return ok;
                  })
                }
                disabled={!canWrite}
              />
            ))}
          </div>
        </section>

        <div role="status" aria-live="polite" className="sr-only">
          {announcement}
        </div>

        {impactAnalysis && impactAnalysis.length > 0 && (
          <section className="space-y-3">
            <h2 className="text-sm font-semibold text-slate-700">Impact Analysis</h2>
            <div className="space-y-2">{impactAnalysis.map(renderImpactRow)}</div>
          </section>
        )}

        {priorityAnalysis && priorityAnalysis.length > 0 && (
          <section className="space-y-3">
            <h2 className="text-sm font-semibold text-slate-700">Priority Distribution</h2>
            <div className="space-y-2">{priorityAnalysis.map(renderPriorityRow)}</div>
          </section>
        )}

        {insights && insights.length > 0 && (
          <section className="space-y-3">
            <h2 className="text-sm font-semibold text-slate-700">Insights</h2>
            <div className="space-y-2">{insights.map(renderInsightCard)}</div>
          </section>
        )}
      </div>
    </div>
  );
}

export { RecommendationsPage };
